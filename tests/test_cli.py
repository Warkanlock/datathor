from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from click.testing import CliRunner
from rich.text import Text

from datathor import __version__
from datathor.cli import app

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"

runner = CliRunner()


@pytest.fixture
def bad_spec(tmp_path: Path) -> Path:
    target = tmp_path / "bad.json"
    body = {
        "datathor": "1",
        "name": "demo",
        "entities": [{"name": "project", "id_field": "id", "count": 1, "fields": {"id": "string", "name": "not_a_type"}}],
    }
    target.write_text(json.dumps(body), encoding="utf-8")
    return target


def test_validate_accepts_the_example():
    result = runner.invoke(app, ["validate", str(EXAMPLES / "minimal.json")])
    assert result.exit_code == 0
    assert "3 entities, 4 endpoints, 1 reference, 0 warnings" in Text.from_ansi(result.stdout).plain


def test_validate_exits_non_zero_and_names_the_problem(bad_spec: Path):
    result = runner.invoke(app, ["validate", str(bad_spec)])
    assert result.exit_code == 1
    assert "entities.0.fields.name.type" in Text.from_ansi(result.output).plain


def test_validate_reports_a_warning_without_failing(tmp_path: Path):
    target = tmp_path / "warn.json"
    body = {
        "datathor": "1",
        "name": "demo",
        "auth": {"kind": "client_credentials", "token_path": "/oauth/token", "expires_in": 30},
        "entities": [{"name": "project", "id_field": "id", "count": 1, "fields": {"id": "string"}}],
    }
    target.write_text(json.dumps(body), encoding="utf-8")
    result = runner.invoke(app, ["validate", str(target)])
    assert result.exit_code == 0
    assert Text.from_ansi(result.stdout).plain.splitlines()[0] == "ok: 1 entity, 0 endpoints, 0 references, 1 warning"
    assert "warning:" in result.stdout
    strict = runner.invoke(app, ["validate", "--strict", str(target)])
    assert strict.exit_code == 1
    assert "warning:" in strict.stdout
    assert runner.invoke(app, ["validate", "--strict", str(EXAMPLES / "minimal.json")]).exit_code == 0


def test_validate_on_a_missing_file_exits_non_zero(tmp_path: Path):
    result = runner.invoke(app, ["validate", str(tmp_path / "absent.json")])
    assert result.exit_code == 1


def test_init_writes_a_spec_that_validates(tmp_path: Path):
    target = tmp_path / "demo.json"
    written = runner.invoke(app, ["init", "--name", "widgets", "--out", str(target)])
    assert written.exit_code == 0
    assert json.loads(target.read_text(encoding="utf-8"))["name"] == "widgets"

    checked = runner.invoke(app, ["validate", str(target)])
    assert checked.exit_code == 0


def test_init_writes_plain_json_to_standard_output():
    result = runner.invoke(app, ["init", "--name", "widgets"])
    assert result.exit_code == 0
    assert json.loads(result.stdout)["name"] == "widgets"


def test_version_prints_the_package_version():
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in Text.from_ansi(result.stdout).plain


def test_no_arguments_shows_help():
    result = runner.invoke(app, [])
    assert result.exit_code == 2
    assert "validate" in result.stdout
    assert "serve" in result.stdout
    assert result.stderr == ""


def test_serve_help_describes_the_demo_and_defaults():
    result = runner.invoke(app, ["serve", "--help"])

    assert result.exit_code == 0
    assert "demo" in result.stdout
    assert "127.0.0.1" in result.stdout
    assert "9999" in result.stdout
    assert "--seed" in result.stdout


def test_fixture_export_refuses_symbolic_links_before_writing(tmp_path: Path) -> None:
    fixtures = tmp_path / "out"
    fixtures.mkdir()
    protected = tmp_path / "other.json"
    protected.write_text("untouched", encoding="utf-8")
    (fixtures / "task.json").symlink_to(protected)
    result = runner.invoke(app, ["generate", str(EXAMPLES / "minimal.json"), "--out", str(fixtures)])
    assert result.exit_code == 1
    assert "task.json" in result.output
    assert protected.read_text(encoding="utf-8") == "untouched"
    assert not (fixtures / "project.json").exists()


@pytest.mark.parametrize("alias", ["same", "hardlink", "input_symlink"])
def test_import_keeps_the_source_when_the_output_names_the_same_file(tmp_path: Path, alias: str) -> None:
    original = (EXAMPLES / "connectors/tracker-entities.json").read_bytes()
    source = tmp_path / "entities.json"
    source.write_bytes(original)
    target = tmp_path / "draft.json"
    if alias == "hardlink":
        target.hardlink_to(source)
    elif alias == "input_symlink":
        source.rename(target)
        source.symlink_to(target)
    else:
        target = source

    result = runner.invoke(app, ["import", str(source), "--out", str(target)])

    assert source.read_bytes() == original
    assert result.exit_code == 1
    assert target.name in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("conflict", ["spec", "directory"])
def test_fixture_export_checks_every_target_before_replacing_a_sibling(tmp_path: Path, conflict: str) -> None:
    original = (EXAMPLES / "minimal.json").read_bytes()
    sibling = tmp_path / "project.json"
    sibling.write_bytes(b"existing fixture")
    spec = tmp_path / "task.json"
    if conflict == "directory":
        spec.mkdir()
        spec = tmp_path / "spec.json"
    spec.write_bytes(original)

    result = runner.invoke(app, ["generate", str(spec), "--out", str(tmp_path)])

    assert spec.read_bytes() == original
    assert sibling.read_bytes() == b"existing fixture"
    assert result.exit_code == 1
    assert "task.json" in result.stderr


@pytest.mark.parametrize("link", ["symlink", "hardlink"])
def test_init_preserves_files_with_another_name(tmp_path: Path, link: str) -> None:
    original = tmp_path / "other.json"
    original.write_bytes(b"untouched")
    target = tmp_path / "demo.json"
    if link == "symlink":
        target.symlink_to(original)
    else:
        target.hardlink_to(original)

    result = runner.invoke(app, ["init", "--out", str(target)])

    assert original.read_bytes() == b"untouched"
    assert result.exit_code == 1
    assert target.name in result.stderr


def test_init_reports_a_write_error_for_a_missing_parent(tmp_path: Path) -> None:
    target = tmp_path / "missing" / "demo.json"
    result = runner.invoke(app, ["init", "--out", str(target)])

    assert result.exit_code == 1
    assert target.name in result.stderr
    assert result.stdout == ""


def test_serve_without_a_file_runs_the_starter_in_memory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from datathor.generate import generate
    from datathor.spec import loads

    monkeypatch.chdir(tmp_path)
    run = Mock()
    monkeypatch.setattr("uvicorn.run", run)
    result = runner.invoke(app, ["serve", "--seed", "42"])

    assert result.exit_code == 0, result.output
    assert not list(tmp_path.iterdir())
    run.assert_called_once()
    assert run.call_args.kwargs["host"] == "127.0.0.1"
    assert run.call_args.kwargs["port"] == 9999
    assert "http://127.0.0.1:9999/_datathor" in result.stdout
    assert "http://127.0.0.1:9999/api/v1" in result.stdout
    demo = loads(runner.invoke(app, ["init"]).stdout)
    server = run.call_args.args[0]
    assert server.state.spec == demo
    assert server.state.dataset == generate(demo, seed=42)


def test_serve_keeps_explicit_specs_and_reports_the_bound_address(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = Mock()
    monkeypatch.setattr("uvicorn.run", run)
    path = tmp_path / "custom.json"
    runner.invoke(app, ["init", "--collection", "devices", "--out", str(path)])
    result = runner.invoke(app, ["serve", str(path), "--host", "::1", "--port", "8081"])

    assert result.exit_code == 0, result.output
    assert "http://[::1]:8081/_datathor" in result.stdout
    server = run.call_args.args[0]
    assert server.state.dataset.seed == 0
    assert server.state.dataset.count("devices") == 100
    assert run.call_args.kwargs["host"] == "::1"
    assert run.call_args.kwargs["port"] == 8081


def test_serve_rejects_an_explicit_invalid_spec_instead_of_running_the_demo(bad_spec: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = Mock()
    monkeypatch.setattr("uvicorn.run", run)
    result = runner.invoke(app, ["serve", str(bad_spec)])

    assert result.exit_code == 1
    assert "entities.0.fields.name.type" in result.stderr
    run.assert_not_called()
