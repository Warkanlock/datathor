from __future__ import annotations

import json
from pathlib import Path

import pytest

from datathor.generate.relationships import order
from datathor.spec import SpecError, load, loads

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def _spec_text(entities: list[dict]) -> str:
    return json.dumps({"datathor": "1", "name": "workspace", "entities": entities})


def _plain(name: str) -> dict:
    return {"name": name, "id_field": "id", "count": 1, "fields": {"id": "string"}}


def test_a_reference_target_comes_first():
    spec = loads(
        _spec_text(
            [
                {"name": "task", "id_field": "id", "count": 2, "fields": {"id": "string", "projectId": {"ref": "project.id"}}},
                _plain("project"),
            ],
        ),
    )
    assert order(spec) == ("project", "task")


def test_an_embed_target_comes_first():
    spec = loads(
        _spec_text(
            [
                {"name": "task", "id_field": "id", "count": 2, "fields": {"id": "string", "comments": {"embed": "comment"}}},
                {"name": "comment", "id_field": "id", "count": 0, "embedded_only": True, "fields": {"id": "string"}},
            ],
        ),
    )
    assert order(spec) == ("comment", "task")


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
                {"name": "event", "id_field": "id", "count": 1, "fields": {"id": "string", "taskId": {"ref": "task.id"}}},
                {"name": "task", "id_field": "id", "count": 1, "fields": {"id": "string", "projectId": {"ref": "project.id"}}},
                _plain("project"),
            ],
        ),
    )
    assert order(spec) == ("project", "task", "event")


def test_a_two_entity_cycle_names_both_entities() -> None:
    chicken = {"name": "chicken", "fields": {"id": "string", "eggId": {"ref": "egg.id"}}}
    egg = {"name": "egg", "fields": {"id": "string", "chickenId": {"ref": "chicken.id"}}}
    with pytest.raises(SpecError, match="chicken -> egg -> chicken"):
        loads(_spec_text([chicken, egg]))


def test_a_self_reference_is_a_cycle() -> None:
    with pytest.raises(SpecError, match="project -> project"):
        loads(_spec_text([{"name": "project", "fields": {"id": "string", "parentId": {"ref": "project.id"}}}]))


def test_the_example_spec_orders_the_comments_before_the_task():
    names = order(load(EXAMPLES / "minimal.json"))
    assert names.index("project") < names.index("task")
    assert names.index("comment") < names.index("task")


def test_nested_dependencies_resolve_before_the_parent() -> None:
    from datathor.generate import generate

    details = {"fields": {"owner": {"fields": {"projectId": {"ref": "project.id"}}}, "comments": {"embed": "comment", "count": [1, 1]}}}
    task = {"name": "task", "count": 1, "fields": {"id": "string", "details": details}}
    comment = {"name": "comment", "embedded_only": True, "fields": {"id": "integer"}}
    spec = loads(_spec_text([task, _plain("project"), comment]))
    assert order(spec) == ("project", "comment", "task")
    assert generate(spec).rows == {
        "project": [{"id": "project-0001"}],
        "comment": [],
        "task": [{"id": "task-0001", "details": {"owner": {"projectId": "project-0001"}, "comments": [{"id": 1}]}}],
    }


def test_an_embed_cycle_inside_an_object_stops_before_generation() -> None:
    with pytest.raises(SpecError, match="item -> item"):
        loads(_spec_text([{"name": "item", "fields": {"id": "string", "info": {"fields": {"items": {"embed": "item"}}}}}]))


@pytest.mark.parametrize("target", [{"count": 0}, {"embedded_only": True}])
def test_a_generated_child_cannot_draw_from_an_empty_reference_pool(target: dict) -> None:
    parent = {"name": "task", "fields": {"id": "string", "comments": {"embed": "comment"}}}
    ref = {"ref": "user.id", "nullable": True, "null_rate": 0.5}
    child = {"name": "comment", "embedded_only": True, "count": 0, "fields": {"details": {"fields": {"userId": ref}}}}
    with pytest.raises(SpecError, match=r"comment.fields.details.userId.*user.id"):
        loads(_spec_text([parent, child, {**_plain("user"), **target}]))


def test_fields_that_never_draw_rows_need_no_reference_pool() -> None:
    from datathor.generate import generate

    details = {"fields": {"userId": {"ref": "user.id"}}, "nullable": True, "null_rate": 1}
    parent = {"name": "task", "count": 1, "fields": {"id": "string", "details": details, "comments": {"embed": "comment", "count": [0, 0]}}}
    child = {"name": "comment", "count": 0, "fields": {"id": "string", "userId": {"ref": "user.id"}}}
    spec = loads(_spec_text([parent, child, {**_plain("user"), "count": 0}]))
    assert generate(spec).of("task") == [{"id": "task-0001", "details": None, "comments": []}]


def test_a_copy_with_replaced_entities_uses_its_own_dependencies() -> None:
    from datathor.generate import generate

    spec = loads(_spec_text([_plain("task")]))
    replacement = loads(_spec_text([_plain("comment")]))
    updated = spec.model_copy(update={"entities": replacement.entities})
    assert generate(updated).rows == {"comment": [{"id": "comment-0001"}]}
