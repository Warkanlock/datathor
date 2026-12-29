from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from datathor.generate.dataset import Dataset
from datathor.server import build_app
from datathor.spec import SpecError, loads

ROWS = [
    {"id": "a-1", "updatedAt": "2026-01-01T00:00:00Z", "duration": 10, "status": "OPEN", "note": "first note"},
    {"id": "a-2", "updatedAt": "2026-06-15T00:00:00Z", "duration": 250, "status": "DONE", "note": "second note"},
    {"id": "a-3", "updatedAt": "2026-09-01T00:00:00Z", "duration": 900, "status": "OPEN", "note": "third task"},
    {"id": "a-4", "updatedAt": None, "duration": 5, "status": "CLOSED", "note": "no timestamp"},
]


def _client(filters: dict) -> TestClient:
    body = {
        "datathor": "1",
        "name": "t",
        "base_path": "/v1",
        "entities": [
            {
                "name": "a",
                "id_field": "id",
                "count": 4,
                "fields": {
                    "id": "string",
                    "updatedAt": "iso_datetime",
                    "duration": {"type": "integer", "min": 1, "max": 999},
                    "status": {"enum": ["OPEN", "DONE", "CLOSED"]},
                    "note": "sentence",
                },
            },
        ],
        "endpoints": [{"path": "/a", "entity": "a", "filters": filters, "envelope": {"items": "items", "total": "total"}, "pagination": {"style": "none"}}],
    }
    spec = loads(json.dumps(body))
    return TestClient(build_app(spec, Dataset(seed=1, rows={"a": ROWS})))


def _ids(client: TestClient, **params) -> list[str]:
    return [row["id"] for row in client.get("/v1/a", params=params).json()["items"]]


def test_a_timestamp_comparison_returns_the_changed_rows():
    # A cutoff between two timestamps must still include the later rows.
    client = _client({"updated_after": "updatedAt:gte"})
    assert _ids(client, updated_after="2026-06-01T00:00:00Z") == ["a-2", "a-3"]


def test_equality_on_a_timestamp_still_finds_nothing():
    client = _client({"updated_after": "updatedAt"})
    assert _ids(client, updated_after="2026-06-01T00:00:00Z") == []


def test_a_null_value_never_satisfies_a_comparison():
    client = _client({"updated_after": "updatedAt:gt"})
    assert "a-4" not in _ids(client, updated_after="2020-01-01T00:00:00Z")


def test_a_number_compares_as_a_number_not_as_text():
    # As text, "250" sorts above "1000". The comparison has to line the types up first.
    client = _client({"min_duration": "duration:gte"})
    assert _ids(client, min_duration="250") == ["a-2", "a-3"]


@pytest.mark.parametrize(
    ("op", "value", "expected"),
    [
        ("duration:gte", "9.5", ["a-1", "a-2", "a-3"]),
        ("duration:gt", "250", ["a-3"]),
        ("duration:gte", "250", ["a-2", "a-3"]),
        ("duration:lt", "250", ["a-1", "a-4"]),
        ("duration:lte", "250", ["a-1", "a-2", "a-4"]),
        ("status:eq", "OPEN", ["a-1", "a-3"]),
        ("status:ne", "OPEN", ["a-2", "a-4"]),
        ("note:contains", "task", ["a-3"]),
    ],
)
def test_every_comparison_narrows_correctly(op: str, value: str, expected: list[str]):
    assert _ids(_client({"q": op}), q=value) == expected


def test_a_filter_with_no_comparison_still_means_equality():
    assert _ids(_client({"status": "status"}), status="DONE") == ["a-2"]


def test_an_absent_query_parameter_narrows_nothing():
    assert _ids(_client({"updated_after": "updatedAt:gte"})) == ["a-1", "a-2", "a-3", "a-4"]


def test_the_total_reflects_the_filtered_count():
    client = _client({"updated_after": "updatedAt:gte"})
    body = client.get("/v1/a", params={"updated_after": "2026-06-01T00:00:00Z"}).json()
    assert body["total"] == 2


def test_two_filters_both_apply():
    client = _client({"updated_after": "updatedAt:gte", "status": "status"})
    assert _ids(client, updated_after="2026-01-01T00:00:00Z", status="OPEN") == ["a-1", "a-3"]


def test_an_unknown_comparison_is_refused_at_load():
    body = {
        "datathor": "1",
        "name": "t",
        "entities": [{"name": "a", "id_field": "id", "count": 1, "fields": {"id": "string"}}],
        "endpoints": [{"path": "/a", "entity": "a", "filters": {"q": "id:approximately"}}],
    }
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "approximately" in exc.value.render()


def test_a_filter_field_is_still_resolved_when_it_carries_a_comparison():
    body = {
        "datathor": "1",
        "name": "t",
        "entities": [{"name": "a", "id_field": "id", "count": 1, "fields": {"id": "string"}}],
        "endpoints": [{"path": "/a", "entity": "a", "filters": {"q": "ghost:gte"}}],
    }
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "unknown field 'ghost'" in exc.value.render()


@pytest.mark.parametrize(
    ("op", "query", "expected"),
    [("gte", "2", ["float", "int", "bool"]), ("lt", "bad", ["float", "int", "str", "bool"]), ("eq", "None", ["null", "missing"]), ("contains", "0", ["float", "int", "str"])],
)
def test_filters_keep_mixed_value_semantics(op: str, query: str, expected: list[str]) -> None:
    from tests.server.conftest import client_for, event_spec

    spec = event_spec({"path": "/events", "entity": "event", "filters": {"q": f"state:{op}"}})
    rows = [{"id": label, "state": value} for label, value in [("float", 2.0), ("int", 10), ("str", "10"), ("bool", True), ("null", None)]]
    rows.append({"id": "missing"})
    response = client_for(spec, rows).get("/events", params={"q": query})
    assert response.json()["items"] == [row for row in rows if row["id"] in expected]
