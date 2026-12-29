from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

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
        "entities": [{"name": "vendor", "id_field": "id", "count": 1, "fields": {"id": "string", "name": "not_a_type"}}],
    }
    target.write_text(json.dumps(body), encoding="utf-8")
    return target


def test_validate_accepts_the_example():
    result = runner.invoke(app, ["validate", str(EXAMPLES / "minimal.json")])
    assert result.exit_code == 0
    assert "3 entities, 4 endpoints, 1 references, 0 warnings" in result.stdout


def test_validate_exits_non_zero_and_names_the_problem(bad_spec: Path):
    result = runner.invoke(app, ["validate", str(bad_spec)])
    assert result.exit_code == 1
    assert "entities.0.fields.name.type" in result.output


def test_validate_reports_a_warning_without_failing(tmp_path: Path):
    target = tmp_path / "warn.json"
    body = {
        "datathor": "1",
        "name": "demo",
        "auth": {"kind": "client_credentials", "token_path": "/oauth/token", "expires_in": 30},
        "entities": [{"name": "vendor", "id_field": "id", "count": 1, "fields": {"id": "string"}}],
    }
    target.write_text(json.dumps(body), encoding="utf-8")
    result = runner.invoke(app, ["validate", str(target)])
    assert result.exit_code == 0
    assert "1 warnings" in result.stdout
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
    assert __version__ in result.stdout


def test_no_arguments_shows_help():
    result = runner.invoke(app, [])
    assert "validate" in result.output
    assert "serve" in result.output


def test_fixture_export_refuses_symbolic_links_before_writing(tmp_path: Path) -> None:
    fixtures = tmp_path / "out"
    fixtures.mkdir()
    protected = tmp_path / "other.json"
    protected.write_text("untouched", encoding="utf-8")
    (fixtures / "invoice.json").symlink_to(protected)
    result = runner.invoke(app, ["generate", str(EXAMPLES / "minimal.json"), "--out", str(fixtures)])
    assert result.exit_code == 1
    assert "invoice.json" in result.output
    assert protected.read_text(encoding="utf-8") == "untouched"
    assert not (fixtures / "vendor.json").exists()
