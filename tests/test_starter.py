from pathlib import Path

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient
from rich.text import Text

from datathor.cli import app
from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import loads


@pytest.mark.parametrize("collection", ["devices", "sensor-data_2"])
def test_custom_collection_supports_cursor_paging_and_lookup(collection: str) -> None:
    result = CliRunner().invoke(app, ["init", "--name", "lab", "--collection", collection])
    assert result.exit_code == 0
    spec = loads(result.stdout)
    assert spec.name == "lab"
    assert [entity.name for entity in spec.entities] == [collection]
    assert not spec.warnings
    dataset = generate(spec, seed=42)
    route = f"/api/v1/{collection}"
    with TestClient(build_app(spec, dataset)) as client:
        first = client.get(route).raise_for_status().json()
        cursor = first["pageInfo"]["nextPageCursor"]
        second = client.get(route, params={"page-cursor": cursor}).raise_for_status().json()
        assert first["items"] + second["items"] == dataset.of(collection)[:20]
        record = second["items"][0]
        assert client.get(f"{route}/{record['id']}").raise_for_status().json() == record


@pytest.mark.parametrize("collection", ["", "..", "a/b", "a?b", "a#b", "{id}", "two words"])
def test_invalid_collection_leaves_the_output_file_intact(collection: str, tmp_path: Path) -> None:
    path = tmp_path / "existing.json"
    path.write_text("{}")
    result = CliRunner().invoke(app, ["init", "--collection", collection, "--out", str(path)])
    assert result.exit_code == 2
    assert "--collection" in Text.from_ansi(result.stderr).plain
    assert path.read_text() == "{}"
