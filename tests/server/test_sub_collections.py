from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import SpecError, loads

SPEC = {
    "datathor": "1",
    "name": "t",
    "base_path": "/api/v1",
    "entities": [
        {
            "name": "comment",
            "id_field": "commentId",
            "id_format": "slug:comment",
            "embedded_only": True,
            "count": 0,
            "fields": {"commentId": "string", "author": "person_name", "score": {"decimal": 2, "min": 1, "max": 90}},
        },
        {
            "name": "task",
            "id_field": "id",
            "id_format": "slug:task",
            "count": 5,
            "fields": {"id": "string", "duration": {"decimal": 2, "min": 10, "max": 900}, "comments": {"embed": "comment", "count": [3, 3], "cap": 100}},
        },
    ],
    "endpoints": [
        {"path": "/tasks", "entity": "task", "envelope": {"items": "items", "total": "totalCount"}, "pagination": {"style": "none"}},
        {"path": "/tasks/{id}", "entity": "task", "single": True},
        {
            "path": "/tasks/{id}/comments",
            "entity": "comment",
            "from_embed": "task.comments",
            "envelope": {"items": "items", "total": "totalCount", "cursor": "pageInfo.nextCursor"},
            "pagination": {"style": "cursor", "param": "cursor", "size_param": "limit", "default_size": 2},
        },
    ],
}


def _spec(**changes):
    body = json.loads(json.dumps(SPEC))
    body.update(changes)
    return loads(json.dumps(body))


@pytest.fixture
def client() -> TestClient:
    spec = _spec()
    return TestClient(build_app(spec, generate(spec, seed=9)))


def test_a_sub_collection_route_serves_the_parent_children(client: TestClient):
    body = client.get("/api/v1/tasks/task-0001/comments", params={"limit": 10}).json()
    assert body["totalCount"] == 3
    assert body["items"] == client.get("/api/v1/tasks/task-0001").json()["comments"]


def test_each_parent_serves_only_its_own_children(client: TestClient):
    first = {row["commentId"] for row in client.get("/api/v1/tasks/task-0001/comments", params={"limit": 10}).json()["items"]}
    second = {row["commentId"] for row in client.get("/api/v1/tasks/task-0002/comments", params={"limit": 10}).json()["items"]}
    assert first
    assert second
    assert first.isdisjoint(second)


def test_a_sub_collection_paginates(client: TestClient):
    seen: list[str] = []
    cursor = None
    for _ in range(10):
        params = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        body = client.get("/api/v1/tasks/task-0001/comments", params=params).json()
        seen.extend(row["commentId"] for row in body["items"])
        cursor = body.get("pageInfo", {}).get("nextCursor")
        if not cursor:
            break
    assert len(seen) == 3
    assert len(set(seen)) == 3


def test_an_unknown_parent_gives_404(client: TestClient):
    assert client.get("/api/v1/tasks/task-9999/comments").status_code == 404


def test_a_single_record_stays_bare_when_no_envelope_is_declared(client: TestClient):
    body = client.get("/api/v1/tasks/task-0001").json()
    assert body["id"] == "task-0001"
    assert "items" not in body


def test_a_single_record_wraps_when_an_envelope_is_declared():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][1]["envelope"] = {"items": "data"}
    spec = loads(json.dumps(body))
    client = TestClient(build_app(spec, generate(spec, seed=9)))
    answer = client.get("/api/v1/tasks/task-0001").json()
    assert answer["data"]["id"] == "task-0001"


def test_from_embed_must_name_a_parent_and_a_field():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][2]["from_embed"] = "task"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "must be '<parent_entity>.<embed_field>'" in exc.value.render()


def test_from_embed_must_name_an_embed_field():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][2]["from_embed"] = "task.duration"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "which is not an embed field" in exc.value.render()


def test_from_embed_must_agree_with_the_endpoint_entity():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][2]["entity"] = "task"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "and the endpoint serves entity" in exc.value.render()


def test_from_embed_needs_the_parent_id_in_the_path():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][2]["path"] = "/comments"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "must carry the parent's id as a path parameter" in exc.value.render()


def test_an_unknown_parent_entity_is_refused():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][2]["from_embed"] = "ghost.comments"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "unknown entity 'ghost'" in exc.value.render()


def test_the_route_carries_no_warning():
    assert _spec().warnings == ()


def test_one_embedded_record_belongs_to_its_parent() -> None:
    route = {"path": "/tasks/{id}/comments/{commentId}", "single": True, "entity": "comment", "from_embed": "task.comments"}
    spec = _spec(endpoints=[*SPEC["endpoints"], route])
    with TestClient(build_app(spec, generate(spec, seed=9))) as client:
        comment = client.get("/api/v1/tasks/task-0001").json()["comments"][0]
        assert client.get(f"/api/v1/tasks/task-0001/comments/{comment['commentId']}").json() == comment
        assert client.get(f"/api/v1/tasks/task-0002/comments/{comment['commentId']}").status_code == 404


def test_an_embedded_single_needs_a_child_parameter() -> None:
    with pytest.raises(SpecError, match="child"):
        _spec(endpoints=[{**SPEC["endpoints"][2], "single": True}])
