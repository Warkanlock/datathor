from __future__ import annotations

import json

from datathor.generate import generate
from datathor.spec import loads

CHILD = {"name": "comment", "id_field": "id", "embedded_only": True, "count": 0, "fields": {"id": "string", "d": "sentence"}}


def _two_parents(*, first_embeds: bool) -> str:
    parent = {"name": "a", "id_field": "id", "count": 3, "fields": {"id": "string"}}
    if first_embeds:
        parent["fields"]["comments"] = {"embed": "comment", "count": [2, 2]}
    other = {"name": "c", "id_field": "id", "count": 3, "fields": {"id": "string", "comments": {"embed": "comment", "count": [2, 2]}}}
    return json.dumps({"datathor": "1", "name": "t", "entities": [CHILD, parent, other], "endpoints": []})


def _child_values(rows: list) -> list:
    return [[child["d"] for child in row["comments"]] for row in rows]


def _child_ids(rows: list) -> list:
    return [child["id"] for row in rows for child in row["comments"]]


def test_a_second_parent_embed_does_not_move_child_values():
    # With one stream per child entity, the children of one parent were drawn from the
    # same sequence as another parent's, so adding an embed shifted unrelated values.
    with_embed = generate(loads(_two_parents(first_embeds=True)), seed=5).of("c")
    without_embed = generate(loads(_two_parents(first_embeds=False)), seed=5).of("c")
    assert _child_values(with_embed) == _child_values(without_embed)


def test_child_ids_stay_unique_across_parents():
    rows = generate(loads(_two_parents(first_embeds=True)), seed=5)
    ids = _child_ids(rows.of("a")) + _child_ids(rows.of("c"))
    assert len(ids) == len(set(ids))


def test_child_ids_are_positional_and_shift_when_a_parent_is_added():
    # The documented limit of the isolation. Sequential ids come from one counter per
    # entity, because they must be unique across it. So values are isolated and positional
    # ids are not. Assert on a top-level entity's ids, which nothing else can move.
    with_embed = generate(loads(_two_parents(first_embeds=True)), seed=5).of("c")
    without_embed = generate(loads(_two_parents(first_embeds=False)), seed=5).of("c")
    assert _child_ids(with_embed) != _child_ids(without_embed)


def test_a_top_level_entity_id_is_stable_whatever_else_changes():
    with_embed = generate(loads(_two_parents(first_embeds=True)), seed=5).of("c")
    without_embed = generate(loads(_two_parents(first_embeds=False)), seed=5).of("c")
    assert [row["id"] for row in with_embed] == [row["id"] for row in without_embed] == ["c-0001", "c-0002", "c-0003"]
