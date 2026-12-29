from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from datathor.generate.dataset import Dataset
from datathor.server import build_app
from datathor.server.faults import ConnectionDroppedError, Fault, FaultMode, FaultStore
from datathor.spec import loads

SPEC = {
    "datathor": "1",
    "name": "t",
    "base_path": "/v1",
    "entities": [{"name": "a", "id_field": "id", "count": 2, "fields": {"id": "string"}}],
    "endpoints": [{"path": "/a", "entity": "a", "envelope": {"items": "items"}, "pagination": {"style": "none"}}],
}


@pytest.fixture
def store() -> FaultStore:
    return FaultStore()


@pytest.fixture
def client(store: FaultStore) -> TestClient:
    spec = loads(json.dumps(SPEC))
    return TestClient(build_app(spec, Dataset(seed=1, rows={"a": [{"id": "a-1"}, {"id": "a-2"}]}), store))


def test_a_fault_body_replaces_the_default(client: TestClient, store: FaultStore):
    store.add(Fault(path="/a", status=400, body={"error_code": "INVALID_REQUEST", "message": "bad filter"}))
    response = client.get("/v1/a")
    assert response.status_code == 400
    assert response.json() == {"error_code": "INVALID_REQUEST", "message": "bad filter"}


def test_a_fault_body_works_beside_retry_after(client: TestClient, store: FaultStore):
    store.add(Fault(path="/a", status=429, retry_after=2, body={"error_code": "RATE_LIMITED"}))
    response = client.get("/v1/a")
    assert response.headers["Retry-After"] == "2"
    assert response.json()["error_code"] == "RATE_LIMITED"


def test_no_body_keeps_the_default_refusal(client: TestClient, store: FaultStore):
    store.add(Fault(path="/a", status=503))
    body = client.get("/v1/a").json()
    assert body["error"] == "fault"
    assert "503" in body["message"]


def test_a_fault_body_can_be_set_through_the_control_plane(client: TestClient):
    client.post("/_datathor/api/faults", json={"path": "/a", "status": 422, "body": {"code": "EXPORT_NOT_READY"}})
    assert client.get("/v1/a").json() == {"code": "EXPORT_NOT_READY"}


def test_the_control_plane_reports_the_body(client: TestClient):
    client.post("/_datathor/api/faults", json={"path": "/a", "status": 400, "body": {"code": "X"}, "times": 5})
    assert client.get("/_datathor/api/faults").json()["faults"][0]["body"] == {"code": "X"}


def test_a_dropped_connection_and_an_error_body_stay_distinguishable(client: TestClient, store: FaultStore):
    # The distinction the whole fault surface exists for: a dropped connection writes no
    # readable status, so a client cannot mistake it for a refusal it can parse.
    store.add(Fault(path="/a", mode=FaultMode.CLOSE))
    with pytest.raises(ConnectionDroppedError):
        client.get("/v1/a")
    assert client.get("/v1/a").status_code == 200
