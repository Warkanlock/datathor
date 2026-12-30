from __future__ import annotations

import json
import os
import stat
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.server import build_app
from datathor.server.library import read_by_name
from datathor.server.live import MAX_SPEC_BYTES, LiveMock, build_saved_app
from datathor.spec import loads
from datathor.spec.infer import infer_spec
from datathor.spec.starter import starter_spec

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

ORIGIN = "http://127.0.0.1:9999"
LOCAL = ("127.0.0.1", 8123)
API = "/_datathor/api"
SPECS = f"{API}/specs"
REVISION = "X-Datathor-Revision"
HEADERS = {"Origin": ORIGIN, REVISION: "0"}


def server(seed: int) -> LiveMock:
    spec = loads(json.dumps(starter_spec()))
    return LiveMock(build_app(spec, generate(spec, seed=seed)))


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "saved #1"
    monkeypatch.setenv("DATATHOR_HOME", str(folder))
    return folder


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(server(42), base_url=ORIGIN, client=LOCAL, headers=HEADERS) as local:
        yield local


@pytest.fixture
def draft() -> str:
    spec, _ = infer_spec({"id": 7, "label": "sample"}, path="/devices", count=4)
    return json.dumps(spec, indent=2)


def test_read_only_until_first_save_and_labels_are_not_paths(client: TestClient, home: Path) -> None:
    assert client.get(SPECS).json() == {"specs": []}
    assert client.get(f"{SPECS}/1").status_code == 404
    assert not home.exists()
    result = client.post(SPECS, json={"name": "  ../Café  "})
    assert result.status_code == 201
    entry = result.json()
    assert entry["name"] == "../Café"
    assert entry["endpoints"] == 3
    assert entry["seed"] == 42
    assert entry["version"] == 1
    assert "spec" not in entry
    assert client.post(SPECS, json={"name": "../CAFE\u0301"}).status_code == 409
    listing = client.get(SPECS)
    assert listing.headers["cache-control"] == "no-store"
    assert listing.json() == {"specs": [entry]}
    assert [file.name for file in home.iterdir()] == ["specs.sqlite3"]
    if os.name == "posix":
        assert stat.S_IMODE(home.stat().st_mode) == 0o700
        assert stat.S_IMODE((home / "specs.sqlite3").stat().st_mode) == 0o600


def test_save_draft_and_run_after_restart_with_its_original_seed(client: TestClient, draft: str) -> None:
    saved = client.post(SPECS, json={"name": "Inventory", "spec": draft}).json()
    url = f"{SPECS}/{saved['id']}"
    assert client.get(f"{API}/summary").json()["runtime"]["revision"] == 0
    assert client.get("/devices").status_code == 404
    with TestClient(server(17), base_url=ORIGIN, client=LOCAL, headers=HEADERS) as other:
        assert other.get(url).json() == {**saved, "spec": draft}
        summary = other.post(f"{url}/run", json={"version": 1}).json()
        assert summary["seed"] == 42
        assert summary["runtime"]["saved"] == {"id": saved["id"], "version": 1, "name": "Inventory"}
        assert summary == other.get(f"{API}/summary").json()
        rows = generate(loads(draft), seed=42).of("devices")
        assert other.get("/devices").json() == rows
        assert other.get("/devices/1").json() == rows[0]
        other.headers[REVISION] = "1"
        copy = other.post(SPECS, json={"name": "Copy"}).json()
        assert copy["seed"] == 42
        assert other.get(f"{SPECS}/{copy['id']}").json()["spec"] == draft
        assert other.post(f"{API}/run", content=draft, headers={"Content-Type": "application/json"}).json()["seed"] == 42
        other.headers[REVISION] = "2"
        assert other.post(f"{API}/restore", json={}).json()["seed"] == 17


def test_save_current_does_not_copy_tokens_or_faults(client: TestClient) -> None:
    token = client.post("/oauth/token").json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    client.post(f"{API}/faults", json={"path": "/tasks", "status": 429}).raise_for_status()
    entry = client.post(SPECS, json={"name": "Demo"}).json()
    url = f"{SPECS}/{entry['id']}"
    text = client.get(url).json()["spec"]
    assert json.loads(text) == client.get(f"{API}/spec").json()
    assert token not in text
    client.post(f"{url}/run", json={"version": 1}).raise_for_status()
    assert client.get(f"{API}/faults").json()["faults"] == []
    assert client.get("/api/v1/tasks", headers=auth).status_code == 401
    client.post(f"{API}/restore", headers={REVISION: "1"}, json={}).raise_for_status()
    assert client.get("/api/v1/tasks", headers=auth).status_code == 429


def test_invalid_overwrite_keeps_running_and_saved_copies(client: TestClient, draft: str) -> None:
    entry = client.post(SPECS, json={"name": "Good", "spec": draft}).json()
    url = f"{SPECS}/{entry['id']}"
    for text in ["{", "{}", json.dumps({**json.loads(draft), "base_path": "/_datathor"})]:
        result = client.put(url, json={"name": "Bad", "version": 1, "spec": text})
        assert result.status_code == 422
        assert result.json()["problems"]
    assert client.put(url, json={"name": "Big", "version": 1, "spec": " " * MAX_SPEC_BYTES + draft}).status_code == 413
    assert client.get(url).json() == {**entry, "spec": draft}
    assert client.get(f"{API}/summary").json()["runtime"]["revision"] == 0


def test_two_servers_cannot_replace_the_same_version(client: TestClient, draft: str) -> None:
    entry = client.post(SPECS, json={"name": "Original"}).json()
    url = f"{SPECS}/{entry['id']}"
    with TestClient(server(17), base_url=ORIGIN, client=LOCAL, headers=HEADERS) as other, ThreadPoolExecutor(max_workers=2) as workers:
        updates = [workers.submit(api.put, url, json={"name": "Next", "version": 1, "spec": draft}) for api in (client, other)]
        assert sorted(task.result().status_code for task in updates) == [200, 409]
    assert client.get(url).json()["version"] == 2
    assert client.request("DELETE", url, json={"version": 1}).status_code == 409
    assert client.post(f"{url}/run", json={"version": 1}).status_code == 409
    client.post(f"{url}/run", json={"version": 2}).raise_for_status()
    assert client.get(SPECS).status_code == 409
    assert client.post(SPECS, json={"name": "Old"}).status_code == 409
    assert client.request("DELETE", url, json={"version": 2}).status_code == 409
    client.headers[REVISION] = "1"
    rows = client.get("/devices").json()
    assert client.request("DELETE", url, json={"version": 2}).json() == {"ok": True}
    assert client.get(url).status_code == 404
    assert client.get("/devices").json() == rows
    assert client.post(SPECS, json={"name": "Next"}).json()["id"] != entry["id"]


@pytest.mark.parametrize("payload", [{"name": " "}, {"name": "a\nb"}, {"name": "x" * 81}, {"name": 1}, {"name": "abc", "spec": None}, {"name": "abc", "extra": "private"}])
def test_invalid_input_never_creates_library(client: TestClient, home: Path, payload: dict) -> None:
    assert client.post(SPECS, json=payload).status_code == 422
    assert not home.exists()


def test_library_requires_a_local_cli_session_and_current_revision(home: Path) -> None:
    live = server(42)
    for target, origin, peer in [(live.original, ORIGIN, LOCAL), (live, ORIGIN, ("192.0.2.5", 8000)), (live, "http://remote.example.org", LOCAL)]:
        with TestClient(target, base_url=origin, client=peer, headers={**HEADERS, "Origin": origin}) as api:
            assert api.get(SPECS).status_code == 403
            assert api.post(SPECS, json={"name": "Test"}).status_code == 403
    with TestClient(live, base_url=ORIGIN, client=LOCAL) as api:
        assert api.get(SPECS).status_code == 409
        assert api.get(SPECS, headers={**HEADERS, "Origin": "http://example.org"}).status_code == 403
        assert api.post(SPECS, headers={REVISION: "0"}, json={"name": "Test"}).status_code == 403
        assert api.post(SPECS, headers=HEADERS, content="{}").status_code == 415
    assert not home.exists()


def test_unavailable_library_leaves_other_files_and_running_mock_alone(client: TestClient, home: Path) -> None:
    home.mkdir()
    path = home / "specs.sqlite3"
    path.write_bytes(b"unrelated file here")
    assert client.get(SPECS).status_code == 503
    assert client.post(SPECS, json={"name": "Demo"}).status_code == 503
    assert path.read_bytes() == b"unrelated file here"
    assert client.get(f"{API}/summary").json()["name"] == "demo"


def test_default_library_survives_a_working_directory_change(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATATHOR_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    with TestClient(server(2**65), base_url=ORIGIN, client=LOCAL, headers=HEADERS) as first:
        entry = first.post(SPECS, json={"name": "Shared"}).json()
        assert entry["seed"] == 2**65
    folder = tmp_path / ".datathor"
    assert (folder / "specs.sqlite3").is_file()
    monkeypatch.chdir(folder)
    with TestClient(server(19), base_url=ORIGIN, client=LOCAL, headers=HEADERS) as second:
        assert second.get(SPECS).json() == {"specs": [entry]}
        assert second.post(f"{SPECS}/{entry['id']}/run", json={"version": 1}).json()["seed"] == 2**65


def test_symbolic_link_does_not_redirect_database_writes(client: TestClient, home: Path) -> None:
    home.mkdir()
    other = home / "other"
    other.touch()
    (home / "specs.sqlite3").symlink_to(other)
    assert client.post(SPECS, json={"name": "Demo"}).status_code == 503
    assert not other.read_bytes()


def test_restore_keeps_the_named_startup_snapshot_after_a_replacement(client: TestClient, draft: str) -> None:
    saved = client.post(SPECS, json={"name": "Inventory", "spec": draft}).json()
    startup = build_saved_app(*read_by_name("inventory"), seed=0)
    with TestClient(LiveMock(startup), base_url=ORIGIN, client=LOCAL, headers=HEADERS) as api:
        initial = api.get(f"{API}/summary").json()
        assert initial["name"] == "devices"
        assert initial["runtime"] == {"original": "Inventory", "revision": 0, "modified": False, "saved": {"id": saved["id"], "version": 1, "name": "Inventory"}}
        rows = api.get("/devices").json()
        client.put(f"{SPECS}/{saved['id']}", json={"name": "Changed", "version": 1}).raise_for_status()
        switched = api.post(f"{SPECS}/{saved['id']}/run", json={"version": 2}).json()
        assert switched["seed"] == 42
        assert switched["runtime"]["saved"]["name"] == "Changed"
        restored = api.post(f"{API}/restore", headers={REVISION: "1"}, json={}).json()
        assert restored["runtime"] == {**initial["runtime"], "revision": 2}
        assert restored["seed"] == 0
        assert api.get("/devices").json() == rows
        snapshot = api.post(SPECS, headers={REVISION: "2"}, json={"name": "Copy"}).json()
        assert snapshot["seed"] == 0
        assert client.get(f"{SPECS}/{snapshot['id']}").json()["spec"] == draft
