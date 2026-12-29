from __future__ import annotations

import json
import re
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from datathor.generate.engine import generate
from datathor.spec import FieldType, SpecError, load, loads

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"

ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_DATETIME_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
TWO_PLACES_PATTERN = re.compile(r"^\d+\.\d{2}$")

CONTAINER_TYPES = (FieldType.OBJECT, FieldType.ARRAY)


def _spec_text(entities: list[dict]) -> str:
    return json.dumps({"datathor": "1", "name": "workspace", "entities": entities})


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value)


def _whole_number(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _parses_as_uuid(value: object) -> bool:
    if not isinstance(value, str):
        return False
    return str(UUID(value)) == value


SHAPES: dict[FieldType, Callable[[Any], bool]] = {
    FieldType.STRING: _text,
    FieldType.INTEGER: _whole_number,
    FieldType.NUMBER: lambda value: isinstance(value, float),
    FieldType.BOOLEAN: lambda value: type(value) is bool,
    FieldType.EMAIL: lambda value: _text(value) and "@" in value,
    FieldType.UUID: _parses_as_uuid,
    FieldType.SLUG: lambda value: _text(value) and " " not in value,
    FieldType.WORD: _text,
    FieldType.SENTENCE: _text,
    FieldType.URL: lambda value: _text(value) and value.startswith("http"),
    FieldType.PHONE: _text,
    FieldType.ISO_DATE: lambda value: _text(value) and bool(ISO_DATE_PATTERN.match(value)),
    FieldType.ISO_DATETIME: lambda value: _text(value) and bool(ISO_DATETIME_PATTERN.match(value)),
    FieldType.UNIX_TIMESTAMP: lambda value: _whole_number(value) and value > 0,
    FieldType.CURRENCY_CODE: lambda value: _text(value) and len(value) == 3 and value.isupper(),
    FieldType.COUNTRY_CODE: lambda value: _text(value) and len(value) == 2,
    FieldType.LANGUAGE_CODE: _text,
    FieldType.COMPANY_NAME: _text,
    FieldType.PERSON_NAME: _text,
    FieldType.FIRST_NAME: _text,
    FieldType.LAST_NAME: _text,
    FieldType.JOB_TITLE: _text,
    FieldType.CITY: _text,
    FieldType.STREET_ADDRESS: _text,
    FieldType.POSTAL_CODE: _text,
    FieldType.IBAN: lambda value: _text(value) and len(value) >= 15,
    FieldType.BIC: lambda value: _text(value) and len(value) in {8, 11},
}


def test_the_shape_table_covers_every_field_type():
    expected = {member for member in FieldType if member not in CONTAINER_TYPES}
    assert set(SHAPES) == expected


def test_every_field_type_generates_the_right_shape():
    fields = {"id": "string"} | {member.value: member.value for member in FieldType if member not in CONTAINER_TYPES}
    spec = loads(_spec_text([{"name": "probe", "id_field": "id", "count": 5, "fields": fields}]))
    rows = generate(spec, seed=3).of("probe")
    assert len(rows) == 5
    for row in rows:
        for member, holds in SHAPES.items():
            assert holds(row[member.value]), f"{member.value} gave {row[member.value]!r}"


def test_the_same_seed_gives_identical_rows():
    spec = load(EXAMPLES / "minimal.json")
    assert generate(spec, 42).rows == generate(spec, 42).rows


def test_two_different_seeds_give_different_rows():
    spec = load(EXAMPLES / "minimal.json")
    assert generate(spec, 42).rows != generate(spec, 43).rows


def test_a_new_field_on_one_entity_leaves_another_entity_unchanged():
    base = [
        {"name": "project", "id_field": "id", "id_format": "slug:project", "count": 6, "fields": {"id": "string", "name": "word", "ownerEmail": "email"}},
        {"name": "task", "id_field": "id", "id_format": "slug:task", "count": 6, "fields": {"id": "string", "projectId": {"ref": "project.id"}}},
    ]
    grown = json.loads(json.dumps(base))
    grown[1]["fields"]["title"] = "sentence"

    before = generate(loads(_spec_text(base)), 42)
    after = generate(loads(_spec_text(grown)), 42)

    assert before.of("project") == after.of("project")
    assert after.of("task")[0]["title"] != ""


def test_the_first_slug_id_is_stable():
    dataset = generate(load(EXAMPLES / "minimal.json"), 42)
    assert dataset.of("project")[0]["id"] == "project-0001"
    assert dataset.of("project")[24]["id"] == "project-0025"
    assert dataset.of("task")[0]["taskId"] == "task-0001"


def test_slug_ids_are_zero_padded_and_unique():
    spec = loads(_spec_text([{"name": "project", "id_field": "id", "id_format": "slug:project", "count": 30, "fields": {"id": "string"}}]))
    ids = [row["id"] for row in generate(spec, 1).of("project")]
    assert ids[0] == "project-0001"
    assert ids[9] == "project-0010"
    assert ids[29] == "project-0030"
    assert len(set(ids)) == 30


def test_an_id_with_no_format_falls_back_to_the_declared_type():
    spec = loads(
        _spec_text(
            [
                {"name": "project", "id_field": "id", "count": 4, "fields": {"id": "uuid"}},
                {"name": "member", "id_field": "id", "count": 4, "fields": {"id": "string"}},
            ],
        ),
    )
    dataset = generate(spec, 5)
    project_ids = [row["id"] for row in dataset.of("project")]
    assert all(_parses_as_uuid(value) for value in project_ids)
    assert len(set(project_ids)) == 4
    assert [row["id"] for row in dataset.of("member")] == ["member-0001", "member-0002", "member-0003", "member-0004"]


def test_a_declared_id_type_other_than_uuid_is_honoured():
    # The country code identifies the region. A generated slug would change the key.
    spec = loads(_spec_text([{"name": "region", "id_field": "country", "count": 5, "fields": {"country": "country_code", "total": "number"}}]))
    values = [row["country"] for row in generate(spec, 5).of("region")]
    assert all(value.isalpha() and len(value) == 2 for value in values), values
    assert not any(value.startswith("region-") for value in values)


def test_string_ids_keep_the_positional_fallback():
    # `string` keeps the positional id, because a faker word repeats inside a few rows and
    # carries no ordering a reader can assert on.
    spec = loads(_spec_text([{"name": "thing", "id_field": "id", "count": 3, "fields": {"id": "string"}}]))
    assert [row["id"] for row in generate(spec, 5).of("thing")] == ["thing-0001", "thing-0002", "thing-0003"]


def test_an_unknown_id_format_is_rejected_at_load():
    # The loader refuses it, so the generator never sees one. Before the grammar existed,
    # 'slug=project' loaded even though only 'slug:project' was valid.
    with pytest.raises(SpecError) as exc:
        loads(_spec_text([{"name": "project", "id_field": "id", "id_format": "ulid", "count": 1, "fields": {"id": "string"}}]))
    assert "ulid" in exc.value.render()


def test_the_numeric_id_format_pads_to_its_width():
    spec = loads(_spec_text([{"name": "project", "id_field": "id", "id_format": "numeric:8", "count": 2, "fields": {"id": "string"}}]))
    assert [row["id"] for row in generate(spec, 0).of("project")] == ["00000001", "00000002"]


def test_the_uuid_id_format_gives_stable_unique_ids():
    spec = loads(_spec_text([{"name": "project", "id_field": "id", "id_format": "uuid", "count": 5, "fields": {"id": "string"}}]))
    first = [row["id"] for row in generate(spec, 7).of("project")]
    assert first == [row["id"] for row in generate(spec, 7).of("project")]
    assert len(set(first)) == 5


def test_a_decimal_renders_a_fixed_scale_string():
    spec = loads(_spec_text([{"name": "sample", "id_field": "id", "count": 200, "fields": {"id": "string", "duration": {"decimal": 2, "min": 10, "max": 5000}}}]))
    for row in generate(spec, 42).of("sample"):
        duration = row["duration"]
        assert isinstance(duration, str)
        assert TWO_PLACES_PATTERN.match(duration), duration
        assert Decimal(duration).as_tuple().exponent == -2


def test_a_decimal_respects_its_bounds_and_scale():
    spec = loads(_spec_text([{"name": "sample", "id_field": "id", "count": 200, "fields": {"id": "string", "duration": {"decimal": 3, "min": 5, "max": 9}}}]))
    for row in generate(spec, 11).of("sample"):
        duration = Decimal(row["duration"])
        assert Decimal(5) <= duration <= Decimal(9)
        assert duration.as_tuple().exponent == -3


def test_a_decimal_can_render_a_float():
    spec = loads(_spec_text([{"name": "sample", "id_field": "id", "count": 3, "fields": {"id": "string", "duration": {"decimal": 2, "as_string": False}}}]))
    for row in generate(spec, 2).of("sample"):
        assert isinstance(row["duration"], float)


def test_an_integer_range_stays_inside_its_bounds():
    spec = loads(_spec_text([{"name": "task", "id_field": "id", "count": 100, "fields": {"id": "string", "priority": {"integer": True, "min": 1, "max": 3}}}]))
    values = {row["priority"] for row in generate(spec, 4).of("task")}
    assert values == {1, 2, 3}


def test_an_enum_uses_every_value():
    spec = loads(_spec_text([{"name": "project", "id_field": "id", "count": 60, "fields": {"id": "string", "status": {"enum": ["ACTIVE", "INACTIVE", "PENDING"]}}}]))
    values = {row["status"] for row in generate(spec, 6).of("project")}
    assert values == {"ACTIVE", "INACTIVE", "PENDING"}


def test_a_full_null_rate_always_gives_none_and_a_zero_rate_never_does():
    spec = loads(
        _spec_text(
            [
                {
                    "name": "project",
                    "id_field": "id",
                    "count": 40,
                    "fields": {
                        "id": "string",
                        "always": {"type": "email", "nullable": True, "null_rate": 1.0},
                        "never": {"type": "email", "nullable": True, "null_rate": 0.0},
                    },
                },
            ],
        ),
    )
    rows = generate(spec, 7).of("project")
    assert all(row["always"] is None for row in rows)
    assert all(row["never"] is not None for row in rows)


def test_every_reference_points_at_an_existing_value():
    dataset = generate(load(EXAMPLES / "minimal.json"), 42)
    project_ids = {row["id"] for row in dataset.of("project")}
    assert project_ids
    for row in dataset.of("task"):
        assert row["projectId"] in project_ids


def test_a_reference_to_an_empty_entity_names_the_field():
    entities = [
        {"name": "project", "id_field": "id", "count": 0, "fields": {"id": "string"}},
        {"name": "task", "id_field": "id", "count": 3, "fields": {"id": "string", "projectId": {"ref": "project.id"}}},
    ]
    with pytest.raises(SpecError) as exc:
        loads(_spec_text(entities))
    message = str(exc.value)
    assert "projectId" in message
    assert "project" in message


def test_a_nullable_reference_to_an_empty_entity_gives_none():
    spec = loads(
        _spec_text(
            [
                {"name": "project", "id_field": "id", "count": 0, "fields": {"id": "string"}},
                {"name": "task", "id_field": "id", "count": 3, "fields": {"id": "string", "projectId": {"ref": "project.id", "nullable": True, "null_rate": 1.0}}},
            ],
        ),
    )
    assert all(row["projectId"] is None for row in generate(spec, 0).of("task"))


def test_embedded_children_stay_nested_inside_the_parent():
    spec = loads(
        _spec_text(
            [
                {"name": "comment", "id_field": "commentId", "id_format": "slug:comment", "count": 0, "embedded_only": True, "fields": {"commentId": "string", "body": "sentence"}},
                {"name": "task", "id_field": "id", "count": 10, "fields": {"id": "string", "comments": {"embed": "comment", "count": [1, 5], "cap": 400}}},
            ],
        ),
    )
    for row in generate(spec, 42).of("task"):
        comments = row["comments"]
        assert isinstance(comments, list)
        assert 1 <= len(comments) <= 5
        for comment in comments:
            assert set(comment) == {"commentId", "body"}
            assert comment["commentId"].startswith("comment-")


def test_the_example_embed_stops_at_its_cap():
    rows = generate(load(EXAMPLES / "minimal.json"), 42).of("task")
    lengths = [len(row["comments"]) for row in rows]
    assert sum(lengths) == 400
    assert all(length <= 5 for length in lengths)
    assert lengths[0] >= 1
    assert lengths[-1] == 0


def test_the_embed_cap_bounds_the_total_child_count():
    spec = loads(
        _spec_text(
            [
                {"name": "comment", "id_field": "id", "count": 0, "embedded_only": True, "fields": {"id": "string"}},
                {"name": "task", "id_field": "id", "count": 20, "fields": {"id": "string", "comments": {"embed": "comment", "count": [3, 5], "cap": 12}}},
            ],
        ),
    )
    rows = generate(spec, 8).of("task")
    total = sum(len(row["comments"]) for row in rows)
    assert total == 12
    assert rows[-1]["comments"] == []


def test_an_embedded_only_entity_holds_an_empty_row_list():
    dataset = generate(load(EXAMPLES / "minimal.json"), 42)
    assert "comment" in dataset.rows
    assert dataset.of("comment") == []


def test_a_zero_count_entity_holds_an_empty_row_list():
    spec = loads(_spec_text([{"name": "project", "id_field": "id", "count": 0, "fields": {"id": "string"}}]))
    dataset = generate(spec, 0)
    assert dataset.rows == {"project": []}


def test_an_object_field_nests_a_dict():
    spec = loads(
        _spec_text(
            [
                {
                    "name": "project",
                    "id_field": "id",
                    "count": 4,
                    "fields": {"id": "string", "address": {"fields": {"city": "city", "postalCode": "postal_code", "geo": {"fields": {"lat": "number"}}}}},
                },
            ],
        ),
    )
    for row in generate(spec, 9).of("project"):
        address = row["address"]
        assert set(address) == {"city", "postalCode", "geo"}
        assert isinstance(address["geo"]["lat"], float)


def test_a_nullable_object_field_gives_none():
    spec = loads(
        _spec_text(
            [{"name": "project", "id_field": "id", "count": 4, "fields": {"id": "string", "address": {"fields": {"city": "city"}, "nullable": True, "null_rate": 1.0}}}],
        ),
    )
    assert all(row["address"] is None for row in generate(spec, 10).of("project"))


def test_the_dataset_carries_the_seed_and_every_entity_key():
    spec = load(EXAMPLES / "minimal.json")
    dataset = generate(spec, 42)
    assert dataset.seed == 42
    assert set(dataset.rows) == {entity.name for entity in spec.entities}
    assert dataset.count("task") == 200


def test_only_streams_that_draw_fake_values_construct_faker(mocker) -> None:
    from datathor.generate import engine

    factory = mocker.spy(engine, "Faker")
    fields = {
        "id": "integer",
        "valid": "boolean",
        "metadata": {"fields": {"key": "uuid"}},
        "tags": {"list": "word", "count": [2, 2]},
        "unused": {"type": "email", "nullable": True, "null_rate": 1},
    }
    spec = loads(_spec_text([{"name": "item", "count": 2, "fields": fields}]))
    rows = generate(spec, seed=42).of("item")
    assert factory.call_count == 1
    assert rows == [
        {"id": 1, "valid": False, "metadata": {"key": "4d677749-ad67-4bdb-b78b-1deb24489fe5"}, "tags": ["once", "indeed"], "unused": None},
        {"id": 2, "valid": False, "metadata": {"key": "390b9876-7408-4992-b92b-9b4eb6613ebe"}, "tags": ["even", "growth"], "unused": None},
    ]


def test_generated_contacts_do_not_point_to_live_domains() -> None:
    from urllib.parse import urlsplit

    fields = {"id": "string", "website": "url", "links": {"list": "url", "count": [2, 2]}, "email": "email"}
    spec = loads(_spec_text([{"name": "contact", "id_field": "id", "count": 30, "fields": fields}]))
    contacts = generate(spec, seed=42).of("contact")
    assert len({row["website"] for row in contacts}) > 1
    for row in contacts:
        assert row["email"].split("@")[1] in {"example.net", "example.com", "example.org"}
        assert len(row["links"]) == 2
        for url in [row["website"], *row["links"]]:
            parts = urlsplit(url)
            assert parts.scheme == "https"
            assert parts.hostname
            assert parts.hostname.endswith(".invalid")
