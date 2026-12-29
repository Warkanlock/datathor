from __future__ import annotations

import json
from pathlib import Path

import pytest

from datathor.generate.relationships import order
from datathor.spec import SpecError, load, loads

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


def test_a_two_entity_cycle_names_both_entities() -> None:
    chicken = {"name": "chicken", "fields": {"id": "string", "eggId": {"ref": "egg.id"}}}
    egg = {"name": "egg", "fields": {"id": "string", "chickenId": {"ref": "chicken.id"}}}
    with pytest.raises(SpecError, match="chicken -> egg -> chicken"):
        loads(_spec_text([chicken, egg]))


def test_a_self_reference_is_a_cycle() -> None:
    with pytest.raises(SpecError, match="vendor -> vendor"):
        loads(_spec_text([{"name": "vendor", "fields": {"id": "string", "parentId": {"ref": "vendor.id"}}}]))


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
    with pytest.raises(SpecError, match="item -> item"):
        loads(_spec_text([{"name": "item", "fields": {"id": "string", "info": {"fields": {"items": {"embed": "item"}}}}}]))


@pytest.mark.parametrize("target", [{"count": 0}, {"embedded_only": True}])
def test_a_generated_child_cannot_draw_from_an_empty_reference_pool(target: dict) -> None:
    parent = {"name": "invoice", "fields": {"id": "string", "lines": {"embed": "line"}}}
    ref = {"ref": "product.id", "nullable": True, "null_rate": 0.5}
    child = {"name": "line", "embedded_only": True, "count": 0, "fields": {"details": {"fields": {"productId": ref}}}}
    with pytest.raises(SpecError, match=r"line.fields.details.productId.*product.id"):
        loads(_spec_text([parent, child, {**_plain("product"), **target}]))


def test_fields_that_never_draw_rows_need_no_reference_pool() -> None:
    from datathor.generate import generate

    details = {"fields": {"productId": {"ref": "product.id"}}, "nullable": True, "null_rate": 1}
    parent = {"name": "invoice", "count": 1, "fields": {"id": "string", "details": details, "lines": {"embed": "line", "count": [0, 0]}}}
    child = {"name": "line", "count": 0, "fields": {"id": "string", "productId": {"ref": "product.id"}}}
    spec = loads(_spec_text([parent, child, {**_plain("product"), "count": 0}]))
    assert generate(spec).of("invoice") == [{"id": "invoice-0001", "details": None, "lines": []}]


def test_a_copy_with_replaced_entities_uses_its_own_dependencies() -> None:
    from datathor.generate import generate

    spec = loads(_spec_text([_plain("invoice")]))
    replacement = loads(_spec_text([_plain("line")]))
    updated = spec.model_copy(update={"entities": replacement.entities})
    assert generate(updated).rows == {"line": [{"id": "line-0001"}]}
