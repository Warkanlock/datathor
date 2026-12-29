from __future__ import annotations

import json
from pathlib import Path

import pytest

from datathor.generate.relationships import CycleError, order
from datathor.spec import load, loads

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def _spec_text(entities: list[dict]) -> str:
    return json.dumps({"datathor": "1", "name": "billing", "entities": entities})


def _plain(name: str) -> dict:
    return {"name": name, "id_field": "id", "count": 1, "fields": {"id": "string"}}


def test_a_reference_target_comes_first():
    spec = loads(
        _spec_text(
            [
                {"name": "invoice", "id_field": "id", "count": 2, "fields": {"id": "string", "vendorId": {"ref": "vendor.id"}}},
                _plain("vendor"),
            ],
        ),
    )
    assert order(spec) == ("vendor", "invoice")


def test_an_embed_target_comes_first():
    spec = loads(
        _spec_text(
            [
                {"name": "invoice", "id_field": "id", "count": 2, "fields": {"id": "string", "lines": {"embed": "line"}}},
                {"name": "line", "id_field": "id", "count": 0, "embedded_only": True, "fields": {"id": "string"}},
            ],
        ),
    )
    assert order(spec) == ("line", "invoice")


def test_independent_entities_keep_the_spec_order():
    spec = loads(_spec_text([_plain("zulu"), _plain("alpha"), _plain("mike")]))
    assert order(spec) == ("zulu", "alpha", "mike")


def test_every_entity_appears_once():
    spec = load(EXAMPLES / "minimal.json")
    names = order(spec)
    assert sorted(names) == sorted(entity.name for entity in spec.entities)
    assert len(names) == len(set(names))


def test_the_order_is_stable_across_calls():
    spec = load(EXAMPLES / "minimal.json")
    assert order(spec) == order(spec)
    assert order(spec) == order(load(EXAMPLES / "minimal.json"))


def test_a_dependency_of_a_dependency_comes_first():
    spec = loads(
        _spec_text(
            [
                {"name": "payment", "id_field": "id", "count": 1, "fields": {"id": "string", "invoiceId": {"ref": "invoice.id"}}},
                {"name": "invoice", "id_field": "id", "count": 1, "fields": {"id": "string", "vendorId": {"ref": "vendor.id"}}},
                _plain("vendor"),
            ],
        ),
    )
    assert order(spec) == ("vendor", "invoice", "payment")


def test_a_two_entity_cycle_names_both_entities():
    spec = loads(
        _spec_text(
            [
                {"name": "chicken", "id_field": "id", "count": 1, "fields": {"id": "string", "eggId": {"ref": "egg.id"}}},
                {"name": "egg", "id_field": "id", "count": 1, "fields": {"id": "string", "chickenId": {"ref": "chicken.id"}}},
            ],
        ),
    )
    with pytest.raises(CycleError) as exc:
        order(spec)
    message = str(exc.value)
    assert "chicken" in message
    assert "egg" in message


def test_a_self_reference_is_a_cycle():
    spec = loads(_spec_text([{"name": "vendor", "id_field": "id", "count": 1, "fields": {"id": "string", "parentId": {"ref": "vendor.id"}}}]))
    with pytest.raises(CycleError) as exc:
        order(spec)
    assert "vendor" in str(exc.value)


def test_the_example_spec_orders_the_lines_before_the_invoice():
    names = order(load(EXAMPLES / "minimal.json"))
    assert names.index("vendor") < names.index("invoice")
    assert names.index("invoice_line") < names.index("invoice")


def test_nested_dependencies_resolve_before_the_parent() -> None:
    from datathor.generate import generate

    details = {"fields": {"owner": {"fields": {"vendorId": {"ref": "vendor.id"}}}, "lines": {"embed": "line", "count": [1, 1]}}}
    invoice = {"name": "invoice", "count": 1, "fields": {"id": "string", "details": details}}
    line = {"name": "line", "embedded_only": True, "fields": {"id": "integer"}}
    spec = loads(_spec_text([invoice, _plain("vendor"), line]))
    assert order(spec) == ("vendor", "line", "invoice")
    assert generate(spec).rows == {
        "vendor": [{"id": "vendor-0001"}],
        "line": [],
        "invoice": [{"id": "invoice-0001", "details": {"owner": {"vendorId": "vendor-0001"}, "lines": [{"id": 1}]}}],
    }


def test_an_embed_cycle_inside_an_object_stops_before_generation() -> None:
    spec = loads(_spec_text([{"name": "item", "fields": {"id": "string", "info": {"fields": {"items": {"embed": "item"}}}}}]))
    with pytest.raises(CycleError, match="item -> item"):
        order(spec)
