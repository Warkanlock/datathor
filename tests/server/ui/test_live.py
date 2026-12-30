from __future__ import annotations

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from starlette.concurrency import run_in_threadpool

from datathor.generate import generate
from datathor.server import build_app
from datathor.server.live import LiveMock, is_loopback
from datathor.spec import loads
from datathor.spec.infer import infer_spec
from datathor.spec.starter import starter_spec

if TYPE_CHECKING:
    from fastapi import FastAPI

ORIGIN = "http://127.0.0.1:9999"
LOCAL = ("127.0.0.1", 8123)
API = "/_datathor/api"
SEED = 19


def headers(revision: int = 0) -> dict[str, str]:
    return {"Origin": ORIGIN, "X-Datathor-Revision": str(revision)}


@pytest.fixture
def original() -> FastAPI:
    spec = loads(json.dumps(starter_spec()))
    return build_app(spec, generate(spec, seed=SEED))


@pytest.fixture
def live(original: FastAPI) -> Iterator[TestClient]:
    with TestClient(LiveMock(original), base_url=ORIGIN, client=LOCAL) as client:
        yield client


@pytest.fixture
def draft() -> dict:
    result, _ = infer_spec({"id": 73, "label": "sample"}, path="/devices", count=4)
    return {**result, "base_path": "/v2"}


def test_switch_replaces_routes_and_restores_original_tokens_and_faults(live: TestClient, draft: dict) -> None:
    token = live.post("/oauth/token").json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    original = live.get(f"{API}/spec").json()
    before = live.get("/api/v1/tasks", headers=auth).json()
    fault = {"path": "/tasks", "status": 429}
    assert live.post(f"{API}/faults", json=fault).status_code == 201

    response = live.post(f"{API}/run", json=draft, headers=headers())
    assert response.status_code == 200
    summary = response.json()
    assert summary == live.get(f"{API}/summary").json()
    assert summary["runtime"] == {"revision": 1, "original": "demo", "modified": True}
    assert summary["seed"] == SEED
    assert summary["base_path"] == "/v2"
    assert live.get("/api/v1/tasks", headers=auth).status_code == 404
    assert live.post("/oauth/token").status_code == 404
    assert live.get(f"{API}/faults").json()["faults"] == []
    expected = generate(loads(json.dumps(draft)), seed=SEED).of("devices")
    assert live.get("/v2/devices").json() == expected
    assert live.get("/v2/devices/1").json() == expected[0]
    assert live.get(f"{API}/records/devices").json()["rows"] == expected
    assert live.get(f"{API}/spec").json()["name"] == "devices"

    # A new mock with identical routes still needs isolated state.
    assert live.post(f"{API}/run", json=original, headers=headers(1)).status_code == 200
    assert live.get("/api/v1/tasks", headers=auth).status_code == 401
    assert live.get(f"{API}/faults").json()["faults"] == []
    restored = live.post(f"{API}/restore", json={}, headers=headers(2)).json()
    assert restored["runtime"] == {"revision": 3, "original": "demo", "modified": False}
    assert live.get(f"{API}/spec").json() == original
    assert live.get("/v2/devices").status_code == 404
    assert live.get("/api/v1/tasks", headers=auth).status_code == 429
    assert live.get("/api/v1/tasks", headers=auth).json() == before


def test_other_tabs_cannot_overwrite_a_newer_mock(live: TestClient, draft: dict) -> None:
    summary = live.post(f"{API}/run", json=draft, headers=headers()).json()
    for path in ("run", "restore"):
        result = live.post(f"{API}/{path}", json=starter_spec(), headers=headers())
        assert result.status_code == 409
        assert "Reload" in result.json()["detail"]
    assert live.get(f"{API}/summary").json() == summary


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost", "127.0.0.2"])
def test_local_bind_addresses(host: str) -> None:
    assert is_loopback(host)


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.0.2.5", "localhost.example.org", None])  # noqa: S104 - Never enable switching on a wildcard bind.
def test_other_bind_addresses(host: str | None) -> None:
    assert not is_loopback(host)


def test_embedded_apps_and_nonlocal_requests_cannot_switch(original: FastAPI, draft: dict) -> None:
    for target, origin, peer in [
        (original, ORIGIN, LOCAL),
        (LiveMock(original), ORIGIN, ("192.0.2.5", 8123)),
        (LiveMock(original), "http://remote.example.org:9999", LOCAL),
    ]:
        with TestClient(target, base_url=origin, client=peer) as client:
            assert "runtime" not in client.get(f"{API}/summary").json()
            response = client.post(f"{API}/run", json=draft, headers={**headers(), "Origin": origin})
            assert response.status_code == 403


@pytest.mark.parametrize("action", ["run", "restore"])
def test_switch_requires_same_origin_json_and_a_revision(live: TestClient, action: str, draft: dict) -> None:
    url = f"{API}/{action}"
    assert live.post(url, json=draft).status_code == 403
    assert live.post(url, headers={**headers(), "Origin": "http://localhost:1234"}, json=draft).status_code == 403
    assert live.post(url, headers=headers(), content=json.dumps(draft)).status_code == 415
    assert live.post(url, headers={"Origin": ORIGIN}, json=draft).status_code == 409
    assert live.get(f"{API}/summary").json()["runtime"]["revision"] == 0


@pytest.mark.parametrize(
    "change",
    [
        {"count": 250001},
        {"id_format": "numeric:9999999999"},
        {"id_format": "slug:" + "a" * 1025},
        {"fields": {"id": "integer", "entry": {"fields": {"tags": {"list": "string", "count": [0, 1000000]}}}}},
    ],
    ids=["rows", "numeric-id", "slug", "nested-list"],
)
def test_rejects_excessive_generation_before_allocating(live: TestClient, draft: dict, change: dict) -> None:
    draft["entities"][0].update(change)
    result = live.post(f"{API}/run", json=draft, headers=headers())
    assert result.status_code == 422
    assert "dashboard" in result.json()["problems"][0]["message"]
    assert live.get(f"{API}/summary").json()["name"] == "demo"


def test_size_estimate_honors_embed_caps(live: TestClient, draft: dict) -> None:
    draft["entities"][0]["fields"]["events"] = {"embed": "event", "count": [1, 1000000], "cap": 2}
    draft["entities"].append({"name": "event", "embedded_only": True, "fields": {"name": "string"}})
    assert live.post(f"{API}/run", json=draft, headers=headers()).status_code == 200
    assert sum(len(row["events"]) for row in live.get("/v2/devices").json()) == 2


def test_errors_leave_the_current_mock_intact(live: TestClient, draft: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    from datathor.generate.engine import GenerationError

    def fail(*args, **kwargs):
        raise GenerationError("cannot generate data")

    before = live.get(f"{API}/summary").json()
    url = f"{API}/run"
    payload = {**headers(), "Content-Type": "application/json"}
    assert live.post(url, headers=payload, content=b" " * (1024 * 1024 + 1)).status_code == 413
    for body in (b"{", b"\xff", b"{}"):
        assert live.post(url, headers=payload, content=body).status_code == 422
    assert live.post(url, headers=headers(), json={**draft, "endpoints": []}).status_code == 422
    assert live.post(url, headers=headers(), json={**draft, "base_path": "/_datathor"}).status_code == 422
    assert live.post(url, headers=headers(), json={**draft, "auth": {"token_path": "/_datathor/api/run"}}).status_code == 422
    monkeypatch.setattr("datathor.generate.generate", fail)
    assert live.post(url, headers=headers(), json=draft).status_code == 422
    assert live.get(f"{API}/summary").json() == before
    assert live.post("/oauth/token").status_code == 200


def test_generation_keeps_current_app_available_and_serializes_switches(live: TestClient, draft: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    started, resume = Event(), Event()

    def slow_generate(*args, **kwargs):
        started.set()
        assert resume.wait(5)
        return generate(*args, **kwargs)

    monkeypatch.setattr("datathor.generate.generate", slow_generate)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(live.post, f"{API}/run", json=draft, headers=headers())
        try:
            assert started.wait(5)
            assert live.get(f"{API}/summary").json()["name"] == "demo"
            assert live.post("/oauth/token").status_code == 200
            assert live.post(f"{API}/run", headers=headers(), json=draft).status_code == 409
        finally:
            resume.set()
        assert first.result().status_code == 200
    assert live.get(f"{API}/summary").json()["name"] == "devices"


def test_request_in_progress_finishes_against_the_previous_dataset(live: TestClient, draft: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    started, resume = Event(), Event()

    async def delay(_fault) -> None:
        started.set()
        assert await run_in_threadpool(resume.wait, 5)

    monkeypatch.setattr("datathor.server.app.apply_fault", delay)
    live.post(f"{API}/run", json=draft, headers=headers()).raise_for_status()
    expected = live.get("/v2/devices").json()
    live.post(f"{API}/faults", json={"path": "/devices", "status": 503}).raise_for_status()
    with ThreadPoolExecutor(max_workers=1) as pool:
        previous = pool.submit(live.get, "/v2/devices")
        try:
            assert started.wait(5)
            live.post(f"{API}/restore", headers=headers(1), json={}).raise_for_status()
            assert live.get("/v2/devices").status_code == 404
        finally:
            resume.set()
        assert previous.result().json() == expected
