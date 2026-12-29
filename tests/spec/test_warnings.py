from __future__ import annotations

import json

import pytest

from datathor.spec import loads


def _spec(endpoint: dict, **top) -> str:
    body = {
        "datathor": "1",
        "name": "t",
        "entities": [{"name": "a", "id_field": "id", "count": 3, "fields": {"id": "string"}}],
        "endpoints": [endpoint],
    }
    body.update(top)
    return json.dumps(body)


def _warnings(endpoint: dict, **top) -> str:
    return " | ".join(loads(_spec(endpoint, **top)).warnings)


def test_a_next_route_endpoint_with_no_pointer_is_flagged():
    found = _warnings({"path": "/a", "entity": "a", "pagination": {"style": "next_route", "next_route": "/a/{cursor}", "size_param": "limit"}})
    assert "declares no 'cursor' or 'next_url' path" in found


def test_a_next_route_that_no_endpoint_serves_is_flagged():
    found = _warnings(
        {
            "path": "/a",
            "entity": "a",
            "envelope": {"items": "items", "cursor": "next"},
            "pagination": {"style": "next_route", "next_route": "/a/query/{cursor}", "size_param": "limit"},
        },
    )
    assert "no endpoint serves that path" in found


def test_a_last_item_id_endpoint_with_no_stop_signal_is_flagged():
    # A client that reads has_more and finds none walks one page and stops, so the mock
    # silently hides every row after the first page.
    found = _warnings({"path": "/a", "entity": "a", "envelope": {"items": "data"}, "pagination": {"style": "last_item_id", "param": "starting_after", "size_param": "limit"}})
    assert "declares no 'has_more' path" in found


def test_a_missing_size_param_is_flagged():
    found = _warnings({"path": "/a", "entity": "a", "envelope": {"items": "items", "cursor": "next"}, "pagination": {"style": "cursor"}})
    assert "always pages at" in found


def test_a_complete_cursor_endpoint_carries_no_warning():
    assert _warnings({"path": "/a", "entity": "a", "envelope": {"items": "items", "cursor": "pageInfo.next"}, "pagination": {"style": "cursor", "size_param": "limit"}}) == ""


def test_a_single_endpoint_needs_no_size_param():
    body = {
        "datathor": "1",
        "name": "t",
        "entities": [{"name": "a", "id_field": "id", "count": 3, "fields": {"id": "string"}}],
        "endpoints": [{"path": "/a/{id}", "entity": "a", "single": True}],
    }
    assert loads(json.dumps(body)).warnings == ()


def test_the_shipped_examples_carry_no_warnings():
    from pathlib import Path

    examples = Path(__file__).resolve().parents[2] / "examples"
    # Every JSON file under examples/ is a spec, except the entity list the
    # importer example reads. The recursive glob keeps a spec in a new sub-folder covered.
    found = [path for path in sorted(examples.rglob("*.json")) if path.name != "ledger-entities.json"]
    assert len(found) >= 4, f"the glob found {len(found)} specs, so it stopped covering the examples"
    for spec_file in found:
        spec = loads(spec_file.read_text(encoding="utf-8"))
        assert spec.warnings == (), f"{spec_file.name}: {spec.warnings}"


def test_every_shipped_example_serves_a_route():
    from pathlib import Path

    # "Serve any of these straight away" is the first line of examples/README.md. A spec with
    # no endpoint answers nothing, so it belongs in tests/, not here.
    examples = Path(__file__).resolve().parents[2] / "examples"
    for spec_file in sorted(examples.rglob("*.json")):
        if spec_file.name == "ledger-entities.json":
            continue
        spec = loads(spec_file.read_text(encoding="utf-8"))
        assert spec.endpoints, f"{spec_file.name} declares no endpoint, so it cannot be served"


def test_a_narrow_id_type_warns_when_a_single_record_route_looks_it_up():
    body = {
        "datathor": "1",
        "name": "t",
        "entities": [{"name": "balance", "id_field": "currency", "count": 20, "fields": {"currency": "currency_code"}}],
        "endpoints": [{"path": "/balances", "entity": "balance"}, {"path": "/balances/{currency}", "entity": "balance", "single": True}],
    }
    warnings = loads(json.dumps(body)).warnings
    assert any("draws from a small set" in warning for warning in warnings), warnings


def test_a_narrow_id_type_warns_when_a_ref_points_at_it():
    body = {
        "datathor": "1",
        "name": "t",
        "entities": [
            {"name": "balance", "id_field": "currency", "count": 20, "fields": {"currency": "currency_code"}},
            {"name": "entry", "id_field": "id", "count": 5, "fields": {"id": "uuid", "currency": {"ref": "balance.currency"}}},
        ],
    }
    assert any("draws from a small set" in warning for warning in loads(json.dumps(body)).warnings)


def test_a_narrow_id_type_is_silent_when_nothing_looks_a_row_up():
    # A spec can serve a balance keyed by currency and offers no single-record route. A
    # warning there would push the reader to invent a field the vendor does not send.
    body = {
        "datathor": "1",
        "name": "t",
        "entities": [{"name": "balance", "id_field": "currency", "count": 20, "fields": {"currency": "currency_code"}}],
        "endpoints": [{"path": "/balances", "entity": "balance", "envelope": {"items": ""}}],
    }
    assert loads(json.dumps(body)).warnings == ()


@pytest.mark.parametrize("style", ["cursor", "next_route", "next_url", "last_item_id", "page", "offset", "none"])
def test_bare_arrays_only_work_without_a_continuation_field(style: str) -> None:
    endpoint = {
        "path": "/a",
        "entity": "a",
        "envelope": {"items": "", "cursor": "next", "next_url": "url", "has_more": "more"},
        "pagination": {"style": style, "size_param": "limit", "next_route": "/a/{cursor}"},
    }
    found = _warnings(endpoint)
    assert ("bare array" in found) == (style in {"cursor", "next_route", "next_url", "last_item_id"})


@pytest.mark.parametrize(
    "envelope",
    [
        {"items": "data", "cursor": "data.next"},
        {"items": "data.rows", "cursor": "data"},
        {"items": "rows", "cursor": "rows"},
        {"items": "rows", "cursor": "meta.next", "total": "meta"},
        {"items": "rows", "cursor": "meta.next", "has_more": "meta.next"},
    ],
)
def test_overlapping_response_paths_warn_before_a_walk_loses_rows(envelope: dict[str, str]) -> None:
    found = _warnings({"path": "/a", "entity": "a", "envelope": envelope, "pagination": {"style": "cursor", "size_param": "limit"}})
    assert "endpoints.0" in found
    assert "overlap" in found


def test_siblings_and_unused_paths_do_not_conflict() -> None:
    envelope = {"items": "data.rows", "cursor": "data.next", "total": "data.rowsCount", "next_url": "data.rows"}
    assert not _warnings({"path": "/a", "entity": "a", "envelope": envelope, "pagination": {"style": "cursor", "size_param": "limit"}})
