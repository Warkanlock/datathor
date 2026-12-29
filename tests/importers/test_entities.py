from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from datathor.importers import ArtifactError, import_entities, import_entities_body
from datathor.spec import FieldType, loads

LEDGER = Path(__file__).resolve().parents[2] / "examples" / "connectors" / "ledger-entities.json"


def _body(fields: list[dict[str, Any]], **overrides: Any) -> dict[str, Any]:
    return {"entities": [{"name": "project", "fields": fields, **overrides}]}


def test_sample_loads_and_reports_gaps() -> None:
    result = import_entities(LEDGER)
    spec = loads(json.dumps(result.spec))

    assert spec.name == "ledger"
    assert spec.endpoints == ()
    assert {"response envelope", "endpoint routes", "auth handshake", "enum values", "nested object shape", "relationship target", "format inference"} <= {
        gap.what for gap in result.gaps
    }
    for gap in result.gaps:
        assert gap.path
        assert gap.what
        assert gap.why
        if gap.path.startswith("entities."):
            assert gap.path.split(".")[1] in {entity.name for entity in spec.entities}


def test_suggestions_are_comments_and_include_the_documentation_link() -> None:
    body = _body([{"name": "id"}], name="work_category", notes="https://example.org/categories")
    result = import_entities_body(body, "example")

    assert result.spec["endpoints"] == []
    (suggestion,) = result.suggested_endpoints
    assert suggestion.startswith("# ")
    assert "/work-categories" in suggestion
    assert "https://example.org/categories" in suggestion


def test_graphql_types_map_to_valid_field_types() -> None:
    fields = [
        {"name": "id", "type": "ID!"},
        {"name": "name", "type": "String!"},
        {"name": "items_count", "type": "Int"},
        {"name": "is_private", "type": "Boolean"},
        {"name": "created_at", "type": "ISO8601DateTime"},
        {"name": "owners", "type": "[User!]!"},
        {"name": "plan", "type": "Plan"},
    ]
    result = import_entities_body(_body(fields), "example")
    project = loads(json.dumps(result.spec)).entity("project")

    assert project.fields["id"].type is FieldType.STRING
    assert project.fields["name"].type is FieldType.STRING
    assert project.fields["items_count"].type is FieldType.INTEGER
    assert project.fields["is_private"].type is FieldType.BOOLEAN
    assert project.fields["created_at"].type is FieldType.ISO_DATETIME
    assert project.fields["owners"].type is FieldType.STRING
    assert project.fields["plan"].type is FieldType.STRING

    unmapped = [gap for gap in result.gaps if gap.what == "field type"]
    assert {gap.path for gap in unmapped} == {"entities.project.fields.owners", "entities.project.fields.plan"}
    assert any("[User!]!" in gap.why for gap in unmapped)
    assert any("Plan" in gap.why for gap in unmapped)


def test_missing_id_field_is_added_as_a_string() -> None:
    result = import_entities_body(_body([{"name": "status", "type": "string"}]), "example")
    entity = loads(json.dumps(result.spec)).entity("project")

    assert entity.id_field == "id"
    assert entity.fields["id"].type is FieldType.STRING
    added = next(gap for gap in result.gaps if gap.what == "id field")
    assert added.path == "entities.project.id_field"
    assert "'id'" in added.why


@pytest.mark.parametrize("name_key", ["source_type", "api_name"])
def test_alternative_entity_names_and_explicit_key(name_key: str) -> None:
    body = {"entities": [{name_key: "project", "id_field": "key", "fields": [{"name": "key", "type": "integer"}]}]}
    result = import_entities_body(body, "example")
    entity = loads(json.dumps(result.spec)).entity("project")

    assert entity.id_field == "key"
    assert entity.fields["key"].type is FieldType.INTEGER
    assert all(gap.what != "id field" for gap in result.gaps)


def test_entity_without_fields_is_skipped_and_reported() -> None:
    body = _body([{"name": "id", "type": "string"}])
    body["entities"].append({"name": "empty", "fields": []})
    result = import_entities_body(body, "example")

    assert [entity["name"] for entity in result.spec["entities"]] == ["project"]
    skipped = next(gap for gap in result.gaps if gap.what == "usable fields")
    assert skipped.path == "entities.empty"


def test_container_fields_are_dropped_and_reported() -> None:
    result = import_entities(LEDGER)
    invoice = loads(json.dumps(result.spec)).entity("invoice")

    assert {"totalAmount", "lines"}.isdisjoint(invoice.fields)
    shape = next(gap for gap in result.gaps if gap.what == "nested object shape")
    assert shape.path == "entities.invoice"
    assert "totalAmount" in shape.why
    assert "lines" in shape.why


def test_name_inference_records_a_gap_for_every_guess() -> None:
    fields = [
        {"name": "id", "type": "string"},
        {"name": "contact.email", "type": "string"},
        {"name": "price.currency", "type": "string"},
        {"name": "countryCode", "type": "string"},
        {"name": "startDate", "type": "string"},
        {"name": "created_at", "type": "string"},
        {"name": "submissionDateTime", "type": "string"},
        {"name": "subject", "type": "string"},
    ]
    result = import_entities_body(_body(fields), "example")
    entity = loads(json.dumps(result.spec)).entity("project")

    assert entity.fields["contact.email"].type is FieldType.EMAIL
    assert entity.fields["price.currency"].type is FieldType.CURRENCY_CODE
    assert entity.fields["countryCode"].type is FieldType.COUNTRY_CODE
    assert entity.fields["startDate"].type is FieldType.ISO_DATE
    assert entity.fields["created_at"].type is FieldType.ISO_DATETIME
    assert entity.fields["submissionDateTime"].type is FieldType.ISO_DATETIME
    assert entity.fields["subject"].type is FieldType.STRING

    inferred = {gap.path for gap in result.gaps if gap.what == "format inference"}
    assert inferred == {
        "entities.project.fields.contact.email",
        "entities.project.fields.price.currency",
        "entities.project.fields.countryCode",
        "entities.project.fields.startDate",
        "entities.project.fields.created_at",
        "entities.project.fields.submissionDateTime",
    }


def test_foreign_key_names_are_reported_and_no_ref_is_emitted() -> None:
    fields = [{"name": "id", "type": "string"}, {"name": "ownerId", "type": "string"}, {"name": "group_id", "type": "string"}, {"name": "teamIds", "type": "string"}]
    result = import_entities_body(_body(fields), "example")

    assert not loads(json.dumps(result.spec)).entity("project").refs
    relationship = next(gap for gap in result.gaps if gap.what == "relationship target")
    assert "ownerId" in relationship.why
    assert "group_id" in relationship.why
    assert "teamIds" in relationship.why


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ([], "sample"),
        ({}, "entities"),
        ({"entities": {}}, "list"),
        ({"entities": [{"name": "project", "fields": []}]}, "usable field"),
        ({"entities": [{"source_type": "project", "fields": [{"name": "id"}]}, {"source_type": "project", "fields": [{"name": "code"}]}]}, "duplicate entity"),
    ],
)
def test_malformed_body_names_the_source(body: Any, reason: str) -> None:
    with pytest.raises(ArtifactError, match=reason) as error:
        import_entities_body(body, "sample")
    assert "sample" in str(error.value)


@pytest.mark.parametrize("fields", [1, None, {}, "column", [True], [{}], [{"name": " "}], [{"name": "code", "type": "object"}, {"name": " code "}]])
def test_malformed_fields_reject_the_whole_input(fields: Any) -> None:
    body = _body([{"name": "id", "type": "integer"}])
    body["entities"].append({"source_type": "item", "fields": fields})

    with pytest.raises(ArtifactError, match="fields") as error:
        import_entities_body(body, "sample")
    assert "sample" in str(error.value)


@pytest.mark.parametrize("content", [b'{"entities": {}}', b'{"entities":', b"\xff"])
def test_malformed_file_names_the_file(tmp_path: Path, content: bytes) -> None:
    target = tmp_path / "broken_entities.json"
    target.write_bytes(content)

    with pytest.raises(ArtifactError, match=r"broken_entities\.json"):
        import_entities(target)


def test_import_is_deterministic() -> None:
    body = json.loads(LEDGER.read_text(encoding="utf-8"))

    first = import_entities_body(body, "ledger")
    second = import_entities_body(body, "ledger")

    assert first == second
