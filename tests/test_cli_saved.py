from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from datathor.cli import app
from datathor.generate import generate
from datathor.server.library import SavedSpec, read_spec, save_spec
from datathor.spec import loads

runner = CliRunner()
NAME = "Café sensors"
SPEC = json.dumps(
    {
        "name": "internal-sample",
        "entities": [{"name": "sensor", "count": 3, "fields": {"id": "integer", "label": "string"}}],
        "endpoints": [{"entity": "sensor", "path": "/sensors"}],
    }
)


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "saved mocks"
    monkeypatch.setenv("DATATHOR_HOME", str(folder))
    return folder


@pytest.fixture
def entry() -> SavedSpec:
    return save_spec(NAME, SPEC, seed=1234, endpoints=1, target=None)


def test_list_empty_library_explains_how_to_save_without_creating_files(home: Path) -> None:
    human = runner.invoke(app, ["list"])
    assert human.exit_code == 0
    assert "save" in human.stdout.lower()
    assert "dashboard" in human.stdout.lower()
    result = runner.invoke(app, ["list", "--json"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == []
    assert not home.exists()


def test_list_shows_only_saved_metadata(entry: SavedSpec) -> None:
    other = save_spec("Alternate", SPEC, seed=57, endpoints=1, target=None)
    human = runner.invoke(app, ["list"])
    assert human.exit_code == 0
    for saved in (entry, other):
        assert saved.name in human.stdout
        assert str(saved.seed) in human.stdout
    assert "internal-sample" not in human.stdout
    assert "\x1b" not in human.stdout

    result = runner.invoke(app, ["list", "--json"], color=True)
    assert result.exit_code == 0
    assert result.stderr == ""
    assert sorted(json.loads(result.stdout), key=lambda item: item["id"]) == [asdict(entry), asdict(other)]


def test_list_keeps_full_names_in_a_narrow_terminal() -> None:
    entry = save_spec("Mika's device inventory in 東京", SPEC, seed=456, endpoints=1, target=None)
    result = runner.invoke(app, ["list"], terminal_width=40)
    assert result.exit_code == 0
    assert entry.name in result.stdout
    assert "Seed 456" in result.stdout
    assert "1 endpoint" in result.stdout


@pytest.mark.parametrize("options,seed", [([], 1234), (["--seed", "0"], 0), (["--seed", "29"], 29)])
def test_serve_by_normalized_name_keeps_saved_seed_and_body(entry: SavedSpec, monkeypatch: pytest.MonkeyPatch, options: list[str], seed: int) -> None:
    run = Mock()
    monkeypatch.setattr("datathor.cli.startup.run_server", run)
    result = runner.invoke(app, ["serve", "--saved", "  CAFE\u0301 SENSORS  ", "--port", "8081", "--host", "::1", *options])
    assert result.exit_code == 0, result.output
    run.assert_called_once()
    server, host, port = run.call_args.args
    assert (host, port) == ("::1", 8081)
    assert server.state.dataset == generate(loads(SPEC), seed=seed)
    assert read_spec(entry.id) == (entry, SPEC)


def test_missing_saved_spec_does_not_open_a_file_of_the_same_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    Path("devices.json").write_text(SPEC)
    run = Mock()
    monkeypatch.setattr("datathor.cli.startup.run_server", run)
    result = runner.invoke(app, ["serve", "--saved", "devices.json"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "devices.json" in result.stderr
    assert "datathor list" in result.stderr
    run.assert_not_called()


def test_file_and_saved_name_are_exclusive(home: Path) -> None:
    result = runner.invoke(app, ["serve", "missing.json", "--saved", "missing"])
    assert result.exit_code == 2
    assert "--saved" in result.stderr
    assert "file" in result.stderr.lower()
    assert "datathor serve --help" in result.stderr
    assert not home.exists()


def test_broken_saved_spec_points_to_the_editor_without_echoing_its_contents() -> None:
    save_spec(NAME, '{"name":"private-value"', seed=42, endpoints=1, target=None)
    result = runner.invoke(app, ["serve", "--saved", NAME])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert NAME in result.stderr
    assert "dashboard" in result.stderr
    assert "private-value" not in result.stderr


@pytest.mark.parametrize("args", [["list", "--json"], ["serve", "--saved", NAME]])
def test_unreadable_library_returns_a_cli_error_without_touching_the_file(home: Path, args: list[str]) -> None:
    home.mkdir()
    path = home / "specs.sqlite3"
    path.write_bytes(b"invalid database")
    result = runner.invoke(app, args)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "DATATHOR_HOME" in result.stderr
    assert path.read_bytes() == b"invalid database"
