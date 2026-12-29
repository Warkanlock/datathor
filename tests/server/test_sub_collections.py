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
            "name": "invoice_line",
            "id_field": "lineId",
            "id_format": "slug:line",
            "embedded_only": True,
            "count": 0,
            "fields": {"lineId": "string", "glCode": "word", "amount": {"decimal": 2, "min": 1, "max": 90}},
        },
        {
            "name": "invoice",
            "id_field": "id",
            "id_format": "slug:inv",
            "count": 5,
            "fields": {"id": "string", "total": {"decimal": 2, "min": 10, "max": 900}, "lines": {"embed": "invoice_line", "count": [3, 3], "cap": 100}},
        },
    ],
    "endpoints": [
        {"path": "/invoices", "entity": "invoice", "envelope": {"items": "items", "total": "totalCount"}, "pagination": {"style": "none"}},
        {"path": "/invoices/{id}", "entity": "invoice", "single": True},
        {
            "path": "/invoices/{id}/lines",
            "entity": "invoice_line",
            "from_embed": "invoice.lines",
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
    body = client.get("/api/v1/invoices/inv-0001/lines", params={"limit": 10}).json()
    assert body["totalCount"] == 3
    assert body["items"] == client.get("/api/v1/invoices/inv-0001").json()["lines"]


def test_each_parent_serves_only_its_own_children(client: TestClient):
    first = {row["lineId"] for row in client.get("/api/v1/invoices/inv-0001/lines", params={"limit": 10}).json()["items"]}
    second = {row["lineId"] for row in client.get("/api/v1/invoices/inv-0002/lines", params={"limit": 10}).json()["items"]}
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
        body = client.get("/api/v1/invoices/inv-0001/lines", params=params).json()
        seen.extend(row["lineId"] for row in body["items"])
        cursor = body.get("pageInfo", {}).get("nextCursor")
        if not cursor:
            break
    assert len(seen) == 3
    assert len(set(seen)) == 3


def test_an_unknown_parent_gives_404(client: TestClient):
    assert client.get("/api/v1/invoices/inv-9999/lines").status_code == 404


def test_a_single_record_stays_bare_when_no_envelope_is_declared(client: TestClient):
    body = client.get("/api/v1/invoices/inv-0001").json()
    assert body["id"] == "inv-0001"
    assert "items" not in body


def test_a_single_record_wraps_when_an_envelope_is_declared():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][1]["envelope"] = {"items": "data"}
    spec = loads(json.dumps(body))
    client = TestClient(build_app(spec, generate(spec, seed=9)))
    answer = client.get("/api/v1/invoices/inv-0001").json()
    assert answer["data"]["id"] == "inv-0001"


def test_from_embed_must_name_a_parent_and_a_field():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][2]["from_embed"] = "invoice"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "must be '<parent_entity>.<embed_field>'" in exc.value.render()


def test_from_embed_must_name_an_embed_field():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][2]["from_embed"] = "invoice.total"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "which is not an embed field" in exc.value.render()


def test_from_embed_must_agree_with_the_endpoint_entity():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][2]["entity"] = "invoice"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "and the endpoint serves entity" in exc.value.render()


def test_from_embed_needs_the_parent_id_in_the_path():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][2]["path"] = "/lines"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "must carry the parent's id as a path parameter" in exc.value.render()


def test_an_unknown_parent_entity_is_refused():
    body = json.loads(json.dumps(SPEC))
    body["endpoints"][2]["from_embed"] = "ghost.lines"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "unknown entity 'ghost'" in exc.value.render()


def test_the_route_carries_no_warning():
    assert _spec().warnings == ()


def test_one_embedded_record_belongs_to_its_parent() -> None:
    route = {"path": "/invoices/{id}/lines/{lineId}", "single": True, "entity": "invoice_line", "from_embed": "invoice.lines"}
    spec = _spec(endpoints=[*SPEC["endpoints"], route])
    with TestClient(build_app(spec, generate(spec, seed=9))) as client:
        line = client.get("/api/v1/invoices/inv-0001").json()["lines"][0]
        assert client.get(f"/api/v1/invoices/inv-0001/lines/{line['lineId']}").json() == line
        assert client.get(f"/api/v1/invoices/inv-0002/lines/{line['lineId']}").status_code == 404


def test_an_embedded_single_needs_a_child_parameter() -> None:
    with pytest.raises(SpecError, match="child"):
        _spec(endpoints=[{**SPEC["endpoints"][2], "single": True}])
