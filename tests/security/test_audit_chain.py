"""Tamper-evidence and reliability tests for the audit log."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from security.audit_log import AuditLog


class AuditChainTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = Path(tempfile.mkdtemp(prefix="teka-audit-test-"))

    def test_chain_is_valid_over_normal_writes(self) -> None:
        audit = AuditLog(self._tmp)
        for index in range(25):
            audit.log("AUTH", f"event {index}")
        report = audit.verify_chain()
        self.assertTrue(report["valid"])
        self.assertEqual(report["checked"], 25)
        self.assertIsNone(report["first_broken_at"])

    def test_tampering_breaks_the_chain(self) -> None:
        audit = AuditLog(self._tmp)
        for index in range(10):
            audit.log("AUTH", f"event {index}", device_id="dev-1")
        # Rewrite one stored message without fixing the chain hashes.
        lines = (self._tmp / "audit.log").read_text(encoding="utf-8").splitlines()
        forged = json.loads(lines[3])
        forged["message"] = "tampered in transit"
        lines[3] = json.dumps(forged)
        (self._tmp / "audit.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
        report = AuditLog(self._tmp).verify_chain()
        self.assertFalse(report["valid"])
        self.assertIsNotNone(report["first_broken_at"])

    def test_deleted_entry_breaks_the_chain(self) -> None:
        audit = AuditLog(self._tmp)
        for index in range(10):
            audit.log("AUTH", f"event {index}")
        lines = (self._tmp / "audit.log").read_text(encoding="utf-8").splitlines()
        del lines[5]
        (self._tmp / "audit.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertFalse(AuditLog(self._tmp).verify_chain()["valid"])

    def test_secrets_are_redacted(self) -> None:
        audit = AuditLog(self._tmp)
        audit.log("AUTH", "login with token=supersecret123 failed")
        entry = audit.query(limit=1)[0]
        self.assertNotIn("supersecret123", entry["message"])
        self.assertIn("<redacted>", entry["message"])

    def test_bearer_header_shape_is_redacted(self) -> None:
        audit = AuditLog(self._tmp)
        audit.log("AUTH", "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.abc")
        entry = audit.query(limit=1)[0]
        self.assertNotIn("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9", entry["message"])

    def test_failed_writes_are_counted_not_silent(self) -> None:
        # Make the audit.log path itself a directory: every write must
        # fail loudly (dropped counter increments) instead of vanishing.
        blocked_path = self._tmp / "audit.log"
        blocked_path.mkdir()
        audit = AuditLog(self._tmp)
        audit.log("AUTH", "this write will fail")
        self.assertEqual(audit.dropped_count, 1)
        self.assertFalse(audit.verify_chain()["valid"])  # degraded state is visible

    def test_query_is_bounded_and_newest_first(self) -> None:
        audit = AuditLog(self._tmp)
        for index in range(500):
            audit.log("SESSION", f"event {index}")
        page = audit.query(limit=10)
        self.assertEqual(len(page), 10)
        self.assertIn("499", page[0]["message"])

    def test_structured_fields_are_stored(self) -> None:
        audit = AuditLog(self._tmp)
        audit.log(
            "PROCESS", "kill refused", "WARNING",
            device_id="dev-9", actor="dev-9", operation="kill", result="denied",
        )
        entry = audit.query(limit=1)[0]
        self.assertEqual(entry["device_id"], "dev-9")
        self.assertEqual(entry["actor"], "dev-9")
        self.assertEqual(entry["operation"], "kill")
        self.assertEqual(entry["result"], "denied")
        self.assertIsNotNone(entry["prev_hash"])
        self.assertIsNotNone(entry["entry_hash"])


if __name__ == "__main__":
    unittest.main()
