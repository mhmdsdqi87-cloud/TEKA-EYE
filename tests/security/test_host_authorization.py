"""Authorization and security lifecycle tests for the TEKA EYE host API.

These tests exercise the REAL FastAPI app (host.server) against isolated
in-memory/temp stores, covering the P0 security fixes:

* capability enforcement on every privileged endpoint (no authn-only gaps)
* no client-side session-profile escalation (``profile`` field removed)
* no client-side protected-process override (``allow_protected`` removed)
* approval state machine (revoked devices cannot be resurrected)
* revocation kills the device's live sessions immediately
* emergency stop burns pairing codes and engages the reconnect lockout
* CSRF Origin guard and DNS-rebinding Host guard
* pairing claim works unauthenticated (the bootstrap path)
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

import host.server as srv
from security.audit_log import AuditLog
from security.authentication import PairingCodeStore
from security.device_registry import DeviceRegistry


IPC_SECRET = "test-local-ipc-secret"


class HostSecurityTestCase(unittest.TestCase):
    """Base harness: isolated stores + a loopback TestClient."""

    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp(prefix="teka-auth-test-"))
        self._vault = self._tmp / "vault"
        self._vault.mkdir()
        self._saved = (
            srv.AUDIT, srv.PAIRING, srv.DEVICES, srv.SESSIONS, srv.FILES,
            srv._lockout_until, srv.LOCAL_IPC_SECRET,
        )
        srv.AUDIT = AuditLog(self._tmp)
        srv.PAIRING = PairingCodeStore()
        srv.DEVICES = DeviceRegistry(self._tmp, srv.PAIRING)
        srv.SESSIONS = srv.SessionStore(3600)
        srv.FILES = srv.FileManager([str(self._vault)])
        srv._lockout_until = 0.0
        srv.LOCAL_IPC_SECRET = IPC_SECRET
        for engine in (srv.CAPTURE, srv.INPUT):
            engine.set_session_validator(srv.SESSIONS.validate_token)
        self.client = TestClient(srv.app, base_url="http://127.0.0.1", client=("127.0.0.1", 51000))

    def tearDown(self) -> None:
        (
            srv.AUDIT, srv.PAIRING, srv.DEVICES, srv.SESSIONS, srv.FILES,
            srv._lockout_until, srv.LOCAL_IPC_SECRET,
        ) = self._saved
        for engine in (srv.CAPTURE, srv.INPUT):
            engine.set_session_validator(srv.SESSIONS.validate_token)

    # -- helpers ---------------------------------------------------------

    def _pair_device(self, profile: str, name: str = "test-device"):
        code = srv.PAIRING.create_code()
        record, token = srv.DEVICES.pair_request(name, "phone", code)
        srv.DEVICES.approve(record.device_id, profile)
        return record, token

    def _operator_headers(self) -> dict:
        """Headers the co-located operator console presents (local IPC secret)."""
        return {"Authorization": f"Bearer {IPC_SECRET}"}

    def _remote_client(self) -> TestClient:
        """A client that presents as a LAN device behind a port-forward.

        The Host header is 127.0.0.1 (as when the host is reached through
        its published address) while the socket peer is a remote IP, so
        resolve_auth sees a non-loopback caller.
        """
        return TestClient(
            srv.app,
            base_url="http://198.51.100.7",
            client=("198.51.100.7", 51001),
            headers={"Host": "127.0.0.1"},
        )


class AuthorizationMatrixTests(HostSecurityTestCase):
    """Every privileged endpoint must enforce its capability."""

    def test_viewer_device_cannot_kill_processes(self) -> None:
        _, token = self._pair_device("VIEWER")
        response = self.client.post(
            "/api/system/processes/kill", json={"pid": 424242},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 403)

    def test_viewer_device_cannot_write_files(self) -> None:
        _, token = self._pair_device("VIEWER")
        response = self.client.post(
            "/api/files/ops", json={"action": "mkdir", "path": "newdir"},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse((self._vault / "newdir").exists())

    def test_viewer_device_cannot_list_devices(self) -> None:
        _, token = self._pair_device("VIEWER")
        response = self.client.get("/api/devices", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 403)

    def test_viewer_device_cannot_read_audit(self) -> None:
        _, token = self._pair_device("VIEWER")
        response = self.client.get("/api/audit", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 403)

    def test_viewer_device_cannot_issue_pairing_codes(self) -> None:
        _, token = self._pair_device("VIEWER")
        response = self.client.post("/api/devices/pair/code", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 403)

    def test_viewer_device_cannot_trigger_emergency_stop(self) -> None:
        _, token = self._pair_device("VIEWER")
        response = self.client.post(
            "/api/security/emergency-stop", json={},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 403)

    def test_operator_device_can_write_files(self) -> None:
        _, token = self._pair_device("OPERATOR")
        response = self.client.post(
            "/api/files/ops", json={"action": "mkdir", "path": "opdir"},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue((self._vault / "opdir").is_dir())

    def test_admin_device_can_approve_pending_devices(self) -> None:
        _, admin_token = self._pair_device("ADMIN", name="admin-device")
        code = srv.PAIRING.create_code()
        pending, _ = srv.DEVICES.pair_request("new-guy", "phone", code)
        response = self.client.post(
            f"/api/devices/{pending.device_id}/approve", json={"profile": "VIEWER"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(srv.DEVICES.get_device(pending.device_id).status, "APPROVED")

    def test_loopback_operator_passes_with_local_ipc_secret(self) -> None:
        """The co-located console authenticates with the local IPC secret."""
        response = self.client.get("/api/devices", headers=self._operator_headers())
        self.assertEqual(response.status_code, 200)

    def test_loopback_without_token_is_no_longer_trusted(self) -> None:
        """A local reverse proxy / co-located process is NOT the owner:
        unauthenticated loopback requests must be refused like any LAN
        client (regression test for the gateway open-proxy bypass)."""
        response = self.client.get("/api/devices")
        self.assertEqual(response.status_code, 401)

    def test_loopback_with_wrong_secret_is_refused(self) -> None:
        response = self.client.get(
            "/api/devices", headers={"Authorization": "Bearer not-the-secret"},
        )
        self.assertEqual(response.status_code, 401)

    def test_remote_caller_without_token_is_refused(self) -> None:
        response = self._remote_client().get("/api/devices")
        self.assertEqual(response.status_code, 401)


class EscalationTests(HostSecurityTestCase):
    """Client-side privilege escalation must be structurally impossible."""

    def test_session_profile_field_is_rejected(self) -> None:
        record, token = self._pair_device("VIEWER")
        response = self.client.post(
            "/api/sessions/start",
            json={"device_id": record.device_id, "token": token, "profile": "ADMIN"},
        )
        self.assertEqual(response.status_code, 422)  # extra=forbid: no profile field exists

    def test_session_profile_comes_from_registry(self) -> None:
        record, token = self._pair_device("VIEWER")
        response = self.client.post(
            "/api/sessions/start", json={"device_id": record.device_id, "token": token},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["profile"], "VIEWER")

    def test_allow_protected_field_is_rejected(self) -> None:
        _, token = self._pair_device("ADMIN")
        response = self.client.post(
            "/api/system/processes/kill",
            json={"pid": 424242, "allow_protected": True},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 422)


class ApprovalStateTests(HostSecurityTestCase):
    """Approval is a one-way state machine; revocation is final."""

    def test_revoked_device_token_stops_working(self) -> None:
        record, token = self._pair_device("OPERATOR")
        self.client.post(f"/api/devices/{record.device_id}/revoke", headers=self._operator_headers())
        response = self.client.get("/api/devices", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 401)

    def test_revoked_device_cannot_be_reapproved(self) -> None:
        record, _ = self._pair_device("OPERATOR")
        self.client.post(f"/api/devices/{record.device_id}/revoke", headers=self._operator_headers())
        response = self.client.post(
            f"/api/devices/{record.device_id}/approve", json={"profile": "ADMIN"},
            headers=self._operator_headers(),
        )
        self.assertEqual(response.status_code, 409)

    def test_revoke_destroys_token_hash(self) -> None:
        record, _ = self._pair_device("OPERATOR")
        self.client.post(f"/api/devices/{record.device_id}/revoke", headers=self._operator_headers())
        self.assertEqual(srv.DEVICES.get_device(record.device_id).token_hash, "")

    def test_revoke_terminates_live_sessions(self) -> None:
        record, token = self._pair_device("OPERATOR")
        started = self.client.post(
            "/api/sessions/start", json={"device_id": record.device_id, "token": token},
        ).json()
        self.client.post(f"/api/devices/{record.device_id}/revoke", headers=self._operator_headers())
        # The session token must be dead: no endpoint accepts it anymore.
        response = self.client.get("/api/audit", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(srv.SESSIONS.active_sessions(), [])


class SessionLifecycleTests(HostSecurityTestCase):
    """Session stop is ownership-checked and releases consent subsystems."""

    def test_owner_can_stop_own_session(self) -> None:
        record, token = self._pair_device("OPERATOR")
        started = self.client.post(
            "/api/sessions/start", json={"device_id": record.device_id, "token": token},
        ).json()
        response = self.client.post(
            f"/api/sessions/{started['session_id']}/stop",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 200)

    def test_other_device_cannot_stop_foreign_session(self) -> None:
        owner, owner_token = self._pair_device("OPERATOR", name="owner")
        stranger, stranger_token = self._pair_device("ADMIN", name="stranger")
        started = self.client.post(
            "/api/sessions/start", json={"device_id": owner.device_id, "token": owner_token},
        ).json()
        response = self.client.post(
            f"/api/sessions/{started['session_id']}/stop",
            headers={"Authorization": f"Bearer {stranger_token}"},
        )
        # ADMIN carries sessions.manage, so this is allowed by design:
        self.assertEqual(response.status_code, 200)
        # ...but a VIEWER (no sessions.manage) must be refused:
        viewer, viewer_token = self._pair_device("VIEWER", name="viewer")
        started2 = self.client.post(
            "/api/sessions/start", json={"device_id": owner.device_id, "token": owner_token},
        ).json()
        response2 = self.client.post(
            f"/api/sessions/{started2['session_id']}/stop",
            headers={"Authorization": f"Bearer {viewer_token}"},
        )
        self.assertEqual(response2.status_code, 403)


class EmergencyStopTests(HostSecurityTestCase):
    """Emergency stop is a real kill switch, not a status flip."""

    def test_emergency_stop_burns_codes_and_locks_reconnection(self) -> None:
        code = srv.PAIRING.create_code()  # a live code that must not survive
        record, token = self._pair_device("OPERATOR")
        response = self.client.post("/api/security/emergency-stop", json={}, headers=self._operator_headers())
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertGreaterEqual(payload["pairing_codes_burned"], 1)
        self.assertEqual(payload["lockout_seconds"], srv.EMERGENCY_LOCKOUT_SECONDS)
        # The burned code no longer works:
        with self.assertRaises(srv.PairingError):
            srv.PAIRING.consume_code(code)
        # Reconnection is locked out for remote devices:
        blocked = self._remote_client().post(
            "/api/sessions/start",
            json={"device_id": record.device_id, "token": token},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(blocked.status_code, 503)

    def test_emergency_stop_terminates_sessions(self) -> None:
        record, token = self._pair_device("OPERATOR")
        self.client.post("/api/sessions/start", json={"device_id": record.device_id, "token": token})
        self.client.post("/api/security/emergency-stop", json={}, headers=self._operator_headers())
        self.assertEqual(srv.SESSIONS.active_sessions(), [])

    def test_emergency_stop_requires_capability_from_every_caller(self) -> None:
        """Even loopback callers without the IPC secret cannot trigger it."""
        response = self.client.post("/api/security/emergency-stop", json={})
        self.assertEqual(response.status_code, 401)


class NetworkGuardTests(HostSecurityTestCase):
    """DNS-rebinding and cross-site mutation defenses."""

    def test_foreign_origin_post_is_blocked(self) -> None:
        response = self.client.post(
            "/api/security/emergency-stop", json={},
            headers={"Origin": "https://evil.example", **self._operator_headers()},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "CSRF_BLOCKED")

    def test_allowed_origin_post_passes(self) -> None:
        response = self.client.post(
            "/api/security/emergency-stop", json={},
            headers={"Origin": "http://localhost:3000", **self._operator_headers()},
        )
        self.assertEqual(response.status_code, 200)

    def test_untrusted_host_header_is_blocked(self) -> None:
        response = self.client.get("/api/system/metrics", headers={"Host": "evil.example"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "UNTRUSTED_HOST")

    def test_pairing_claim_is_unauthenticated_by_design(self) -> None:
        code = srv.PAIRING.create_code()
        response = self._remote_client().post(
            "/api/devices/pair/claim",
            json={"pairing_code": code, "name": "lan-phone", "device_type": "phone"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "PENDING")

    def test_pairing_claim_refuses_bad_codes(self) -> None:
        response = self._remote_client().post(
            "/api/devices/pair/claim",
            json={"pairing_code": "TEKA-XXXX-XXXX", "name": "ghost", "device_type": "phone"},
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
