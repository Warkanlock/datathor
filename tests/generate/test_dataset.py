from __future__ import annotations

import pytest

from datathor.generate.dataset import Dataset


@pytest.fixture
def rows() -> Dataset:
    return Dataset(
        seed=1,
        rows={
            "project": [
                {"id": None, "name": "no id"},
                {"id": "7", "name": "text seven"},
                {"id": 7, "name": "number seven"},
                {"id": "project-1", "name": "first"},
            ],
        },
    )


def test_an_exact_match_wins_over_an_earlier_text_match(rows: Dataset):
    # The text compare exists because a path parameter arrives as text. It must stay a
    # fallback: an exact match later in the collection beats a text match earlier in it.
    assert rows.find("project", "id", 7)["name"] == "number seven"
    assert rows.find("project", "id", "7")["name"] == "text seven"


def test_a_none_value_never_matches_the_text_none(rows: Dataset):
    # A connector that builds a path from an unset value must get a 404, not a record.
    assert rows.find("project", "id", "None") is None
    assert rows.find("project", "id", None) is None


def test_an_unknown_field_name_never_matches(rows: Dataset):
    # This returned row zero, so a typo in a path parameter served a real record.
    assert rows.find("project", "does_not_exist", "None") is None
    assert rows.find("project", "does_not_exist", "project-1") is None


def test_a_plain_lookup_still_works(rows: Dataset):
    assert rows.find("project", "id", "project-1")["name"] == "first"


def test_an_unknown_entity_gives_nothing(rows: Dataset):
    assert rows.find("ghost", "id", "project-1") is None
    assert rows.of("ghost") == []
    assert rows.count("ghost") == 0


def test_count_matches_the_rows(rows: Dataset):
    assert rows.count("project") == 4
