"""Integration tests for the TEKA EYE host API contract.

Uses the sync FastAPI TestClient against the real application. The
client presents as a remote LAN device (non-loopback peer, Host header
pinned to 127.0.0.1 as when reaching the host through its published
address), so every authenticated call exercises the real device
bearer-token path. Stores are swapped for isolated temp copies so the
run never touches the operator's real device registry.
"""
import tempfile
import unittest
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import host.server as srv
from security.authentication import PairingCodeStore
from security.device_registry import DeviceRegistry


@pytest.fixture(scope="module")
def isolated_stores():
    tmp = Path(tempfile.mkdtemp(prefix="teka-contract-test-"))
    saved = (srv.PAIRING, srv.DEVICES)
    pairing = PairingCodeStore()
    srv.PAIRING = pairing
    srv.DEVICES = DeviceRegistry(tmp, pairing)
    yield srv.PAIRING, srv.DEVICES
    srv.PAIRING, srv.DEVICES = saved


@pytest.fixture(scope="module")
def client() -> TestClient:
    # Remote-LAN presentation: same pattern as the security suite's
    # _remote_client — a non-loopback socket peer with a trusted Host
    # header (the host is reached through its published loopback address).
    return TestClient(
        srv.app,
        base_url="http://198.51.100.7",
        client=("198.51.100.7", 51001),
        headers={"Host": "127.0.0.1"},
    )


@pytest.fixture(scope="module")
def auth_headers(isolated_stores) -> dict:
    """Register and approve a test device, returning bearer headers."""
    pairing, devices = isolated_stores
    code = pairing.create_code(60)
    record, token = devices.pair_request("Test Console", "web", code)
    devices.approve(record.device_id, "ADMIN")
    return {"Authorization": f"Bearer {token}"}


def test_host_contract(client, auth_headers):
    """GET /api/host returns the contracted identity fields."""
    response = client.get("/api/host", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert {"name", "platform", "os_version", "host_version", "port"} <= set(body)


def test_metrics_contract(client, auth_headers):
    """GET /api/system/metrics returns cpu and memory sections."""
    response = client.get("/api/system/metrics", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert "cpu" in body and "memory" in body
    assert body["cpu"]["cores"] >= 1
    assert body["memory"]["total"] > 0


def test_processes_contract(client, auth_headers):
    """GET /api/system/processes returns a list of process entries."""
    response = client.get("/api/system/processes", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    if body:
        assert "pid" in body[0] and "name" in body[0]


def test_remote_request_without_token_is_rejected(client):
    """Remote callers without credentials receive 401."""
    response = client.get("/api/host")
    assert response.status_code == 401
