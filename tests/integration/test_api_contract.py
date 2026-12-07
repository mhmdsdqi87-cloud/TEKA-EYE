"""Integration tests for the TEKA EYE host API contract.

Uses the sync FastAPI TestClient against the real application. The test
client's peer address is not a loopback address, so requests exercise
the device bearer-token authentication path: a device is registered,
approved, and its token used for every call.
"""
import pytest
from fastapi.testclient import TestClient

from host.server import DEVICES, PAIRING, app

client = TestClient(app)


@pytest.fixture(scope="module")
def auth_headers() -> dict:
    """Register and approve a test device, returning bearer headers."""
    code = PAIRING.create_code(60)
    record, token = DEVICES.pair_request("Test Console", "web", code)
    DEVICES.approve(record.device_id, "ADMIN")
    return {"Authorization": f"Bearer {token}"}


def test_host_contract(auth_headers):
    """GET /api/host returns the contracted identity fields."""
    response = client.get("/api/host", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert {"name", "platform", "os_version", "host_version", "port"} <= set(body)


def test_metrics_contract(auth_headers):
    """GET /api/system/metrics returns cpu and memory sections."""
    response = client.get("/api/system/metrics", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert "cpu" in body and "memory" in body
    assert body["cpu"]["cores"] >= 1
    assert body["memory"]["total"] > 0


def test_processes_contract(auth_headers):
    """GET /api/system/processes returns a list of process entries."""
    response = client.get("/api/system/processes", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    if body:
        assert "pid" in body[0] and "name" in body[0]


def test_remote_request_without_token_is_rejected():
    """Remote callers without credentials receive 401."""
    response = client.get("/api/host")
    assert response.status_code == 401
