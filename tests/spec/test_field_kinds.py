from __future__ import annotations

import json

import pytest

from datathor.generate import generate
from datathor.spec import SpecError, loads
from datathor.spec.models import IntegerRangeField, ListField


def _spec(fields: dict, extra_entities: list | None = None, **top) -> str:
    body = {
        "datathor": "1",
        "name": "t",
        "entities": [{"name": "a", "id_field": "id", "count": 3, "fields": {"id": "string", **fields}}, *(extra_entities or [])],
        "endpoints": [],
    }
    body.update(top)
    return json.dumps(body)


def test_a_list_of_scalars_generates_an_array():
    spec = loads(_spec({"attachmentIds": {"list": "uuid", "count": [2, 2]}}))
    assert isinstance(spec.entity("a").fields["attachmentIds"], ListField)
    for row in generate(spec, 3).of("a"):
        assert len(row["attachmentIds"]) == 2
        assert all(isinstance(value, str) for value in row["attachmentIds"])


def test_a_list_honours_its_count_range():
    spec = loads(_spec({"tags": {"list": "word", "count": [0, 4]}}))
    for row in generate(spec, 3).of("a"):
        assert 0 <= len(row["tags"]) <= 4


def test_a_list_of_objects_is_refused_and_points_at_embed():
    with pytest.raises(SpecError) as exc:
        loads(_spec({"tags": {"list": "object"}}))
    assert "must be a scalar" in exc.value.render()
    assert "embed" in exc.value.render()


def test_a_list_count_must_be_ordered():
    with pytest.raises(SpecError) as exc:
        loads(_spec({"tags": {"list": "word", "count": [4, 1]}}))
    assert "is above upper bound" in exc.value.render()


def test_a_bounded_integer_needs_no_magic_tag():
    # `{"type": "integer", "min": 0, "max": 10}` is what a reader writes. It used to fail
    # with "Extra inputs are not permitted" on min, because it routed to scalar.
    spec = loads(_spec({"qty": {"type": "integer", "min": 5, "max": 9}}))
    assert isinstance(spec.entity("a").fields["qty"], IntegerRangeField)
    for row in generate(spec, 3).of("a"):
        assert 5 <= row["qty"] <= 9


def test_the_explicit_integer_tag_still_works():
    spec = loads(_spec({"qty": {"integer": True, "min": 1, "max": 2}}))
    assert isinstance(spec.entity("a").fields["qty"], IntegerRangeField)


def test_a_plain_integer_with_no_bounds_stays_a_scalar():
    spec = loads(_spec({"n": "integer"}))
    assert spec.entity("a").fields["n"].kind == "scalar"


def test_an_explicit_kind_expands_its_shorthand_children():
    # Mixing an explicit tag with shorthand inside it used to fail validation, because the
    # expander returned early on `kind`.
    spec = loads(_spec({"nested": {"kind": "object", "fields": {"city": "city", "n": {"type": "integer", "min": 1, "max": 2}}}}))
    row = generate(spec, 3).of("a")[0]
    assert isinstance(row["nested"]["city"], str)
    assert 1 <= row["nested"]["n"] <= 2
