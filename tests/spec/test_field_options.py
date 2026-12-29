from __future__ import annotations

import json
import re

import pytest

from datathor.generate import generate
from datathor.spec import SpecError, loads

RFC3339_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _spec(fields: dict, endpoint: dict | None = None) -> str:
    return json.dumps(
        {
            "datathor": "1",
            "name": "t",
            "entities": [{"name": "a", "id_field": "id", "count": 40, "fields": {"id": "string", **fields}}],
            "endpoints": [endpoint] if endpoint else [],
        },
    )


def test_a_null_rate_without_nullable_is_refused():
    # Setting the rate and forgetting the flag produced no nulls at all, silently.
    with pytest.raises(SpecError) as exc:
        loads(_spec({"note": {"type": "sentence", "null_rate": 0.5}}))
    assert "has no effect unless 'nullable' is true" in exc.value.render()


def test_a_null_rate_with_nullable_is_accepted():
    spec = loads(_spec({"note": {"type": "sentence", "nullable": True, "null_rate": 1.0}}))
    assert all(row["note"] is None for row in generate(spec, 1).of("a"))


def test_a_zero_null_rate_never_gives_a_null():
    spec = loads(_spec({"note": {"type": "sentence", "nullable": True, "null_rate": 0.0}}))
    assert all(row["note"] is not None for row in generate(spec, 1).of("a"))


def test_an_enum_null_rate_without_nullable_is_refused():
    with pytest.raises(SpecError) as exc:
        loads(_spec({"state": {"enum": ["A", "B"], "null_rate": 0.5}}))
    assert "has no effect unless 'nullable' is true" in exc.value.render()


def test_an_unsupported_method_is_refused():
    # A typo used to mount a route nobody calls, and the mock looked healthy.
    with pytest.raises(SpecError) as exc:
        loads(_spec({}, {"path": "/a", "entity": "a", "method": "FETCH"}))
    assert "method 'FETCH' is not supported" in exc.value.render()


def test_a_lowercase_method_is_accepted_and_upper_cased():
    spec = loads(_spec({}, {"path": "/a", "entity": "a", "method": "post"}))
    assert spec.endpoints[0].method == "POST"


def test_a_datetime_renders_one_documented_shape():
    # "real vendor response shapes" is the pitch, so the rendering is pinned rather than
    # left to whatever the formatter does today.
    spec = loads(_spec({"at": "iso_datetime", "on": "iso_date"}))
    for row in generate(spec, 1).of("a"):
        assert RFC3339_PATTERN.match(row["at"]), row["at"]
        assert ISO_DATE_PATTERN.match(row["on"]), row["on"]


def test_a_datetime_does_not_move_with_the_clock():
    # faker's clock-relative helpers would break a committed test tomorrow.
    spec = loads(_spec({"at": "iso_datetime"}))
    assert [row["at"] for row in generate(spec, 1).of("a")] == [row["at"] for row in generate(spec, 1).of("a")]


class TestEnumProvenance:
    """
    A hand-written closed set is a guess until somebody names where it came from.

    A guess a test asserts on is the worst kind of wrong: the mock answers 200, the test
    passes, and nothing tells the reader the values never came from the vendor. So every enum
    states a source, or admits it cannot.
    """

    def _spec(self, status_field: dict) -> str:
        return json.dumps(
            {
                "datathor": "1",
                "name": "t",
                "entities": [{"name": "thing", "id_field": "id", "count": 3, "fields": {"id": "uuid", "status": status_field}}],
            },
        )

    def test_an_enum_with_no_source_warns(self):
        warnings = loads(self._spec({"enum": ["A", "B"]})).warnings
        assert any("no 'source'" in warning for warning in warnings), warnings
        assert any("entities.thing.fields.status" in warning for warning in warnings), warnings

    def test_a_named_source_silences_the_warning(self):
        assert loads(self._spec({"enum": ["A", "B"], "source": "connectors/demo/constants.py ACME_STATUSES"})).warnings == ()

    def test_unconfirmed_silences_the_warning_too(self):
        assert loads(self._spec({"enum": ["A", "B"], "unconfirmed": True})).warnings == ()

    def test_a_source_and_unconfirmed_together_are_rejected(self):
        # Naming a source IS the confirmation, so carrying both says two opposite things.
        with pytest.raises(SpecError) as caught:
            loads(self._spec({"enum": ["A", "B"], "source": "somewhere", "unconfirmed": True}))
        assert "not both" in caught.value.render()

    def test_an_enum_nested_in_an_object_is_reported_with_its_full_path(self):
        body = json.dumps(
            {
                "datathor": "1",
                "name": "t",
                "entities": [
                    {
                        "name": "thing",
                        "id_field": "id",
                        "count": 2,
                        "fields": {"id": "uuid", "method": {"fields": {"kind": {"enum": ["ACH", "WIRE"]}}}},
                    },
                ],
            },
        )
        warnings = loads(body).warnings
        assert any("fields.method.kind" in warning for warning in warnings), warnings

    def test_unconfirmed_enums_lists_every_admitted_guess(self):
        body = json.dumps(
            {
                "datathor": "1",
                "name": "t",
                "entities": [
                    {
                        "name": "thing",
                        "id_field": "id",
                        "count": 2,
                        "fields": {
                            "id": "uuid",
                            "status": {"enum": ["A"], "unconfirmed": True},
                            "kind": {"enum": ["B"], "source": "connectors/demo/dto.py"},
                        },
                    },
                ],
            },
        )
        assert loads(body).unconfirmed_enums == ("thing.status",)

    def test_provenance_does_not_change_the_generated_values(self):
        plain = generate(loads(self._spec({"enum": ["A", "B", "C"]})), seed=9).of("thing")
        marked = generate(loads(self._spec({"enum": ["A", "B", "C"], "unconfirmed": True})), seed=9).of("thing")
        # Provenance is a note to the reader, never an input to the generator.
        assert [row["status"] for row in plain] == [row["status"] for row in marked]
