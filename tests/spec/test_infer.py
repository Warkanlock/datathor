from __future__ import annotations

import json

import pytest

from datathor.generate import generate
from datathor.spec import loads
from datathor.spec.infer import infer_spec


def test_list_uses_every_row_and_discards_sample_values() -> None:
    sample = [
        {"id": 105, "owner": {"name": "sample owner"}, "score": 1, "active": False, "created": "2024-04-15T17:03:00Z"},
        {"id": 106, "owner": None, "score": 1.25, "contact": "name@example.com", "created": "2025-06-24T12:00:00.000+03:00"},
    ]
    spec, warnings = infer_spec(sample, path="/api/v2/work-items", count=7)
    assert warnings == []
    assert spec == {
        "datathor": "1",
        "name": "work_items",
        "entities": [
            {
                "name": "work_items",
                "count": 7,
                "id_field": "id",
                "fields": {
                    "id": "integer",
                    "owner": {"fields": {"name": "string"}, "nullable": True, "null_rate": 0.1},
                    "score": "number",
                    "active": {"type": "boolean", "nullable": True},
                    "created": "iso_datetime",
                    "contact": {"type": "email", "nullable": True},
                },
            }
        ],
        "endpoints": [{"path": "/api/v2/work-items", "entity": "work_items", "envelope": {"items": ""}}],
    }


def test_automatic_collection_uses_a_known_name_and_keeps_count_paths() -> None:
    sample = {"related": [{"id": 8}], "data": {"results": [{"key": "a"}]}, "meta": {"totalCount": 1234, "has_more": True, "cursor": "private"}}
    spec, warnings = infer_spec(sample)
    assert spec["endpoints"][0]["envelope"] == {"items": "data.results", "total": "meta.totalCount", "has_more": "meta.has_more"}
    assert spec["entities"][0]["id_field"] == "key"
    assert "extra response metadata" in warnings[0]
    assert "private" not in json.dumps(spec)
    alternate, _ = infer_spec(sample, collection="related")
    assert alternate["endpoints"][0]["envelope"]["items"] == "related"
    assert alternate["entities"][0]["id_field"] == "id"


def test_whole_object_override_serves_embedded_arrays_and_preserves_unusual_ids() -> None:
    sample = {"id": None, "_id": False, "data": [{"id": {"key": 1}, "tags": []}], "groups": [{"users": [{"id": 43}]}]}
    spec, warnings = infer_spec(sample, path="/groups/", collection="", count=2)
    assert spec["endpoints"][1] == {"path": "/groups/{__id}", "entity": "groups", "single": True}
    assert len(spec["entities"]) == 4
    assert warnings == [
        "id only contains nulls. Add a value to infer its type.",
        "data[].tags is empty. Add a list item to infer its type.",
        "Added a numeric __id field to identify each record.",
    ]
    rows = generate(loads(json.dumps(spec))).of("groups")
    for index, row in enumerate(rows, 1):
        assert row["id"] is None
        assert row["__id"] == index
        assert isinstance(row["data"][0]["id"]["key"], int)
        assert row["data"][0]["tags"] == []
        assert row["groups"][0]["users"][0]["id"] == index


def test_whole_object_can_keep_a_named_list_instead_of_extracting_it() -> None:
    sample = {"items": [{"id": 5}], "owner": "test"}
    auto, _ = infer_spec(sample)
    single, _ = infer_spec(sample, collection="")
    assert auto["endpoints"][0]["envelope"]["items"] == "items"
    root, child = single["entities"]
    assert root["fields"]["items"] == {"embed": child["name"], "count": [1, 1]}
    assert single["endpoints"][1]["single"]


def test_numeric_keys_give_embeds_the_same_names_as_the_browser() -> None:
    row = {"id": 1, "tasks": [{"id": 1}], "02": [{"id": 2}], "10": [{"id": 10}], "2": [{"id": 2}]}
    spec, _ = infer_spec(row)
    fields = spec["entities"][0]["fields"]
    assert [fields[key]["embed"] for key in ("2", "10", "tasks", "02")] == [f"records_child_{n}" for n in range(1, 5)]


def test_lists_infer_scalar_formats_and_report_lossy_bounds() -> None:
    sample = [{"id": 1, "tags": ["https://example.org/v1"] * 12, "day": "2024-04-15"}, {"id": 2, "day": "2024-11-30"}]
    spec, warnings = infer_spec(sample)
    assert spec["entities"][0]["fields"] == {"id": "integer", "tags": {"list": "url", "count": [0, 10]}, "day": "iso_date"}
    assert warnings == ["tags can generate an empty list in place of null or missing arrays.", "tags generates at most 10 items per record."]


@pytest.mark.parametrize("path", ["", "/", "//site", "/../site", "/v1?key=secret", "/user/{id}", "/_datathor", "/_datathor/api", "https://example.org"])
def test_invalid_paths_do_not_echo_input(path: str) -> None:
    with pytest.raises(ValueError, match="path") as exc:
        infer_spec({"id": 1}, path=path)
    assert "secret" not in str(exc.value)


@pytest.mark.parametrize("count", [0, 1001, False, 1.5])
def test_count_is_a_positive_integer_in_range(count: int) -> None:
    with pytest.raises(ValueError, match="whole number"):
        infer_spec({"id": 1}, count=count)


@pytest.mark.parametrize(
    ("sample", "message"),
    [
        (None, "one JSON object"),
        ([], "at least one object"),
        ([{"id": 1}, 2], "only objects"),
        ({"items": []}, "at least one object"),
        ({}, "Add a field"),
        ({"bad\nkey": 1}, "control characters"),
        ([{"flag": True}, {"flag": 0}], "flag mixes types"),
        ({"items": [1, None]}, "Remove null items"),
        ({"tags": [[1]]}, "nested arrays"),
        ({"id": 1, "comments": [{}]}, "Add a field"),
        ({str(i): 1 for i in range(201)}, "200 fields"),
    ],
)
def test_invalid_sample_explains_the_problem(sample: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        infer_spec(sample)


def test_collection_must_exist_and_hold_records() -> None:
    with pytest.raises(ValueError, match="collection"):
        infer_spec({"events": [{"id": 1}]}, collection="missing")


def test_depth_is_bounded_even_for_objects_with_one_field() -> None:
    sample = {"value": True}
    for _ in range(9):
        sample = {"nested": sample}
    with pytest.raises(ValueError, match="eight levels"):
        infer_spec(sample)
