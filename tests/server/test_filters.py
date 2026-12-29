from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from datathor.generate.dataset import Dataset
from datathor.server import build_app
from datathor.spec import SpecError, loads

ROWS = [
    {"id": "a-1", "updatedAt": "2026-01-01T00:00:00Z", "amount": 10, "status": "OPEN", "note": "first bill"},
    {"id": "a-2", "updatedAt": "2026-06-15T00:00:00Z", "amount": 250, "status": "PAID", "note": "second bill"},
    {"id": "a-3", "updatedAt": "2026-09-01T00:00:00Z", "amount": 900, "status": "OPEN", "note": "third invoice"},
    {"id": "a-4", "updatedAt": None, "amount": 5, "status": "VOID", "note": "no timestamp"},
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
                    "amount": {"type": "integer", "min": 1, "max": 999},
                    "status": {"enum": ["OPEN", "PAID", "VOID"]},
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
    # The load-bearing case. Every incremental pull sends a comparison, and equality on a
    # timestamp never hits: the mock answered 200 with an empty page and the client read
    # that as "nothing changed" — a silent wrong answer.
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
    client = _client({"min_amount": "amount:gte"})
    assert _ids(client, min_amount="250") == ["a-2", "a-3"]


@pytest.mark.parametrize(
    ("op", "value", "expected"),
    [
        ("amount:gte", "9.5", ["a-1", "a-2", "a-3"]),
        ("amount:gt", "250", ["a-3"]),
        ("amount:gte", "250", ["a-2", "a-3"]),
        ("amount:lt", "250", ["a-1", "a-4"]),
        ("amount:lte", "250", ["a-1", "a-2", "a-4"]),
        ("status:eq", "OPEN", ["a-1", "a-3"]),
        ("status:ne", "OPEN", ["a-2", "a-4"]),
        ("note:contains", "invoice", ["a-3"]),
    ],
)
def test_every_comparison_narrows_correctly(op: str, value: str, expected: list[str]):
    assert _ids(_client({"q": op}), q=value) == expected


def test_a_filter_with_no_comparison_still_means_equality():
    assert _ids(_client({"status": "status"}), status="PAID") == ["a-2"]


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
    from tests.server.conftest import client_for, payment_spec

    spec = payment_spec({"path": "/payments", "entity": "payment", "filters": {"q": f"state:{op}"}})
    rows = [{"id": label, "state": value} for label, value in [("float", 2.0), ("int", 10), ("str", "10"), ("bool", True), ("null", None)]]
    rows.append({"id": "missing"})
    response = client_for(spec, rows).get("/payments", params={"q": query})
    assert response.json()["items"] == [row for row in rows if row["id"] in expected]
