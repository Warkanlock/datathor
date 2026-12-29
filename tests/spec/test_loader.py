from __future__ import annotations

import json
from pathlib import Path

import pytest

from datathor.spec import PaginationStyle, RefField, SpecError, load, loads
from datathor.spec.models import DecimalField, EmbedField, EnumField, IntegerRangeField, ScalarField

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"

MINIMAL = """
{
  "datathor": "1",
  "name": "demo",
  "base_path": "/api/v1",
  "entities": [
    {"name": "project", "id_field": "id", "count": 3,
     "fields": {"id": "string", "name": "word"}}
  ],
  "endpoints": [{"path": "/projects", "entity": "project"}]
}
"""


def _spec(**overrides) -> str:
    body = json.loads(MINIMAL)
    body.update(overrides)
    return json.dumps(body)


def test_minimal_spec_loads():
    spec = loads(MINIMAL)
    assert spec.name == "demo"
    assert spec.base_path == "/api/v1"
    assert len(spec.entities) == 1
    assert spec.entity("project").count == 3


def test_shorthand_string_becomes_a_scalar_field():
    spec = loads(MINIMAL)
    field = spec.entity("project").fields["name"]
    assert isinstance(field, ScalarField)
    assert field.type == "word"


def test_unknown_field_type_names_the_path():
    body = json.loads(MINIMAL)
    body["entities"][0]["fields"]["name"] = "not_a_type"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    path, _ = exc.value.problems[0]
    assert path == "entities.0.fields.name.type"


def test_ref_to_missing_entity_is_rejected():
    body = json.loads(MINIMAL)
    body["entities"][0]["fields"]["ownerId"] = {"ref": "person.id"}
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "unknown entity 'person'" in exc.value.render()


def test_ref_to_missing_field_is_rejected():
    body = json.loads(MINIMAL)
    body["entities"].append({"name": "person", "id_field": "id", "count": 1, "fields": {"id": "string"}})
    body["entities"][0]["fields"]["ownerId"] = {"ref": "person.email"}
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "unknown field 'email'" in exc.value.render()


def test_ref_must_be_a_dotted_pair():
    body = json.loads(MINIMAL)
    body["entities"][0]["fields"]["ownerId"] = {"ref": "person"}
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "must be '<entity>.<field>'" in exc.value.render()


def test_id_field_must_be_declared():
    body = json.loads(MINIMAL)
    body["entities"][0]["id_field"] = "projectId"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "id_field 'projectId' is not in fields" in exc.value.render()


def test_duplicate_entity_names_are_rejected():
    body = json.loads(MINIMAL)
    body["entities"].append(dict(body["entities"][0]))
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "duplicate entity names: project" in exc.value.render()


def test_endpoint_entity_must_exist():
    body = json.loads(MINIMAL)
    body["endpoints"][0]["entity"] = "ghost"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "endpoints.0.entity points at unknown entity 'ghost'" in exc.value.render()


def test_single_endpoint_needs_a_path_parameter():
    body = json.loads(MINIMAL)
    body["endpoints"][0]["single"] = True
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "carries no path parameter" in exc.value.render()


def test_path_parameter_must_name_a_field():
    body = json.loads(MINIMAL)
    body["endpoints"][0] = {"path": "/projects/{projectId}", "entity": "project", "single": True}
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "path parameter 'projectId' is not a field" in exc.value.render()


def test_filter_must_name_a_field():
    body = json.loads(MINIMAL)
    body["endpoints"][0]["filters"] = {"teamId": "team"}
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "endpoints.0.filters.teamId points at unknown field 'team'" in exc.value.render()


def test_path_must_start_with_a_slash():
    body = json.loads(MINIMAL)
    body["endpoints"][0]["path"] = "projects"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "must start with '/'" in exc.value.render()


def test_unsupported_spec_version_is_rejected():
    with pytest.raises(SpecError) as exc:
        loads(_spec(datathor="2"))
    assert "is not supported" in exc.value.render()


def test_unknown_top_level_key_is_rejected():
    with pytest.raises(SpecError) as exc:
        loads(_spec(project_notes="anything"))
    assert "project_notes" in exc.value.render()


def test_broken_json_reports_the_line_and_column():
    with pytest.raises(SpecError) as exc:
        loads('{"datathor": "1",}')
    path, _ = exc.value.problems[0]
    assert path.startswith("line 1 column")


def test_missing_file_reports_the_source(tmp_path):
    with pytest.raises(SpecError) as exc:
        load(tmp_path / "datathor-does-not-exist.json")
    assert "datathor-does-not-exist.json" in exc.value.render()


def test_several_problems_are_all_reported():
    body = json.loads(MINIMAL)
    body["entities"][0]["fields"]["name"] = "not_a_type"
    body["entities"][0]["fields"]["other"] = "also_not_a_type"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert [path for path, _ in exc.value.problems] == ["entities.0.fields.name.type", "entities.0.fields.other.type"]


def test_embed_to_missing_entity_is_rejected():
    body = json.loads(MINIMAL)
    body["entities"][0]["fields"]["comments"] = {"embed": "project_note"}
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "unknown entity 'project_note'" in exc.value.render()


def test_decimal_range_preserves_the_requested_scale() -> None:
    body = json.loads(MINIMAL)
    body["entities"][0]["fields"]["duration"] = {"decimal": 3, "min": 10, "max": 100}
    field = loads(json.dumps(body)).entity("project").fields["duration"]
    assert isinstance(field, DecimalField)
    assert field.decimal == 3


def test_decimal_range_must_be_ordered():
    body = json.loads(MINIMAL)
    body["entities"][0]["fields"]["duration"] = {"decimal": 2, "min": 100, "max": 10}
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "is above max" in exc.value.render()


def test_embed_count_must_be_ordered():
    body = json.loads(MINIMAL)
    body["entities"].append({"name": "comment", "id_field": "id", "embedded_only": True, "count": 0, "fields": {"id": "string"}})
    body["entities"][0]["fields"]["comments"] = {"embed": "comment", "count": [5, 1]}
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "is above upper bound" in exc.value.render()


def test_next_route_style_needs_a_route():
    body = json.loads(MINIMAL)
    body["endpoints"][0]["pagination"] = {"style": "next_route"}
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "needs 'next_route' set" in exc.value.render()


def test_client_credentials_needs_a_token_path():
    with pytest.raises(SpecError) as exc:
        loads(_spec(auth={"kind": "client_credentials"}))
    assert "needs 'token_path'" in exc.value.render()


def test_object_and_array_types_need_an_explicit_shape():
    body = json.loads(MINIMAL)
    body["entities"][0]["fields"]["meta"] = "object"
    with pytest.raises(SpecError) as exc:
        loads(json.dumps(body))
    assert "needs an explicit shape" in exc.value.render()


def test_depends_on_is_derived_from_refs_and_embeds():
    body = json.loads(MINIMAL)
    body["entities"].append({"name": "comment", "id_field": "id", "embedded_only": True, "count": 0, "fields": {"id": "string"}})
    body["entities"].append(
        {
            "name": "task",
            "id_field": "id",
            "count": 2,
            "fields": {"id": "string", "projectId": {"ref": "project.id"}, "comments": {"embed": "comment"}},
        },
    )
    spec = loads(json.dumps(body))
    assert spec.entity("task").depends_on == ("project", "comment")
    assert spec.entity("project").depends_on == ()


def test_warning_for_a_short_token_life():
    spec = loads(_spec(auth={"kind": "client_credentials", "token_path": "/oauth/token", "expires_in": 30}))
    assert any("auth.expires_in is 30s" in warning and "refresh" in warning for warning in spec.warnings)


def test_warning_for_a_cursor_endpoint_with_no_cursor_path():
    body = json.loads(MINIMAL)
    body["endpoints"][0]["pagination"] = {"style": "cursor", "param": "cursor"}
    spec = loads(json.dumps(body))
    assert any("declares no 'cursor' path" in warning for warning in spec.warnings)


def test_a_clean_spec_carries_no_warnings():
    assert loads(MINIMAL).warnings == ()


def test_base_path_drops_a_trailing_slash():
    assert loads(_spec(base_path="/api/v1/")).base_path == "/api/v1"


def test_bare_array_envelope_is_recognised():
    body = json.loads(MINIMAL)
    body["endpoints"][0]["envelope"] = {"items": ""}
    spec = loads(json.dumps(body))
    assert spec.endpoints[0].envelope.bare_array


def test_example_minimal_loads_with_no_warnings():
    spec = load(EXAMPLES / "minimal.json")
    assert spec.warnings == ()
    assert {entity.name for entity in spec.entities} == {"project", "task", "comment"}
    task = spec.entity("task")
    assert isinstance(task.fields["projectId"], RefField)
    assert isinstance(task.fields["priority"], IntegerRangeField)
    assert isinstance(task.fields["comments"], EmbedField)
    assert isinstance(spec.entity("project").fields["status"], EnumField)


def test_example_pagination_styles_covers_every_style():
    spec = load(EXAMPLES / "pagination-styles.json")
    used = {endpoint.pagination.style for endpoint in spec.endpoints}
    assert used == set(PaginationStyle)


def test_endpoint_path_parameters_are_extracted():
    spec = load(EXAMPLES / "minimal.json")
    single = next(endpoint for endpoint in spec.endpoints if endpoint.single)
    assert single.path_params == ("taskId",)


@pytest.mark.parametrize("field", [{"ref": "missing.id"}, {"ref": "project.missing"}, {"embed": "missing"}])
def test_an_invalid_nested_target_names_the_full_path(field: dict) -> None:
    entity = {"name": "project", "fields": {"id": "string", "details": {"fields": {"owner": field}}}}
    with pytest.raises(SpecError) as exc:
        loads(_spec(entities=[entity]))
    assert "entities.project.fields.details.owner" in exc.value.render()


def test_an_invalid_object_shape_raises_a_spec_error() -> None:
    entity = {"name": "project", "fields": {"id": "string", "details": {"fields": []}}}
    with pytest.raises(SpecError) as exc:
        loads(_spec(entities=[entity]))
    assert "entities.0.fields.details.fields" in exc.value.render()


def test_invalid_utf8_names_the_file(tmp_path: Path) -> None:
    source = tmp_path / "invalid.json"
    source.write_bytes(b"\xff")
    with pytest.raises(SpecError) as exc:
        load(source)
    assert str(source) in exc.value.render()


def test_error_filter_keeps_siblings_and_repeated_messages_in_order() -> None:
    from datathor.spec.loader import _drop_cascades

    problems = [("a", "parent"), ("a.b", "intermediate"), ("a.bc", "sibling"), ("a.b.c", "first"), ("a.b.c", "second"), ("ab", "different root")]
    assert _drop_cascades(problems) == problems[2:]


def test_many_bad_fields_keep_every_leaf_in_input_order() -> None:
    fields = {f"bad_{index}": "unknown_kind" for index in range(1000)}
    with pytest.raises(SpecError) as exc:
        loads(_spec(entities=[{"name": "item", "fields": fields}]))
    assert [path for path, _ in exc.value.problems] == [f"entities.0.fields.{key}.type" for key in fields]


@pytest.mark.parametrize("low, high", [(0.001, 0.009), (-0.009, -0.001), (1e100, 1e101), (0, float("inf"))])
def test_decimal_range_must_contain_a_value_at_the_requested_scale(low: float, high: float) -> None:
    fields = {"id": "string", "duration": {"decimal": 2, "min": low, "max": high}}
    with pytest.raises(SpecError, match=r"entities\.0\.fields\.duration"):
        loads(_spec(entities=[{"name": "project", "fields": fields}]))


@pytest.mark.parametrize("name", ["../other", "nested/name", "nested\\name", "bad\x00name"])
def test_every_entity_name_must_fit_in_one_fixture_file_name(name: str) -> None:
    with pytest.raises(SpecError, match=r"entities\.0\.name"):
        loads(_spec(entities=[{"name": name, "fields": {"id": "string"}}], endpoints=[]))


@pytest.mark.parametrize("path", ["oauth/token", "//example.org/token", "https://example.org/token", "/\\example.org/token"])
def test_a_handshake_uses_a_local_path(path: str) -> None:
    with pytest.raises(SpecError, match="token_path"):
        loads(_spec(auth={"kind": "client_credentials", "token_path": path}))
