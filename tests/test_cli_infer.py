from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from datathor.cli import app
from datathor.spec import loads
from datathor.spec.sample import MAX_SAMPLE_CHARS

runner = CliRunner()


def test_infer_writes_a_runnable_spec_from_a_named_collection(tmp_path: Path) -> None:
    source = tmp_path / "sample response.json"
    source.write_text('{"items":[{"id":1}],"data":{"tasks":[{"id":7284,"title":"private sample"}]}}', encoding="utf-8")
    target = tmp_path / "spec.json"
    result = runner.invoke(app, ["infer", str(source), "--collection", "data.tasks", "--path", "/api/tasks", "--count", "7", "--out", str(target)])

    assert result.exit_code == 0, result.output
    assert "wrote" in result.stdout
    assert "1 endpoint" in result.stdout
    assert "metadata" in result.stderr
    text = target.read_text(encoding="utf-8")
    assert "private sample" not in text + result.output
    assert "7284" not in text + result.output
    spec = loads(text)
    assert spec.endpoints[0].path == "/api/tasks"
    assert spec.endpoints[0].envelope.items == "data.tasks"
    assert spec.entities[0].count == 7
    assert runner.invoke(app, ["validate", str(target), "--strict"]).exit_code == 0


@pytest.mark.parametrize("args", [[], ["-"]])
def test_infer_reads_standard_input_and_keeps_warnings_out_of_json(args: list[str]) -> None:
    result = runner.invoke(app, ["infer", *args], input='[{"café":true}]')
    assert result.exit_code == 0, result.output
    assert "Added a numeric id" in result.stderr
    spec = loads(result.stdout)
    assert spec.endpoints[0].path == "/records"
    assert spec.entities[0].count == 10
    assert "café" in spec.entities[0].fields


def test_whole_keeps_the_record_with_its_embedded_list() -> None:
    result = runner.invoke(app, ["infer", "--whole"], input='{"items":[{"title":"sample"}]}')
    assert result.exit_code == 0, result.output
    spec = loads(result.stdout)
    assert "items" in spec.entities[0].fields
    assert spec.endpoints[1].path == "/records/{id}"


@pytest.mark.parametrize("options", [["--collection", "items", "--whole"], ["--collection", ""], ["--count", "0"], ["--count", "1001"]])
def test_invalid_options_show_infer_usage(options: list[str]) -> None:
    result = runner.invoke(app, ["infer", *options])
    assert result.exit_code == 2
    assert not result.stdout
    assert "datathor infer --help" in result.stderr


def test_infer_with_no_argument_does_not_wait_for_an_interactive_terminal(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    with app.make_context("datathor", ["infer"]) as ctx, pytest.raises(click.exceptions.Exit) as exc:
        app.invoke(ctx)
    assert exc.value.exit_code == 2
    assert "pipe JSON" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("sample", "hint"),
    [
        (b'{"id": 1, "id": 2}', "Duplicate field"),
        (b'{"id": NaN}', "finite"),
        (b'{"id": 1e9999}', "finite"),
        (b'[{"id": true},{"id": 1}]', "mixes types"),
        (b'{"title": "\xff"}', "UTF-8"),
        pytest.param(b"[" * 129 + b"null" + b"]" * 129, "nesting", id="deep"),
        pytest.param(b"[" * 4000 + b"]" * 4000, "nesting", id="recursive"),
        pytest.param(b" " * MAX_SAMPLE_CHARS + b"{}", "100,000", id="oversize"),
    ],
)
def test_infer_rejects_invalid_samples_without_replacing_the_output(tmp_path: Path, sample: bytes, hint: str) -> None:
    target = tmp_path / "spec.json"
    target.write_text("existing", encoding="utf-8")
    result = runner.invoke(app, ["infer", "--out", str(target)], input=sample)
    assert result.exit_code == 1
    assert not result.stdout
    assert hint in result.stderr
    assert target.read_text(encoding="utf-8") == "existing"


def test_infer_rejects_overwriting_the_sample(tmp_path: Path) -> None:
    source = tmp_path / "sample.json"
    source.write_bytes(b'{"id":1}')
    result = runner.invoke(app, ["infer", str(source), "--out", str(source)])
    assert result.exit_code == 1
    assert "Choose a different output path" in result.stderr
    assert source.read_bytes() == b'{"id":1}'


def test_infer_reports_a_syntax_error_without_echoing_the_sample(tmp_path: Path) -> None:
    source = tmp_path / "response.json"
    source.write_bytes(b'{\n  "data": "private sample",\n}')
    result = runner.invoke(app, ["infer", str(source)])
    assert result.exit_code == 1
    assert not result.stdout
    assert "response.json" in result.stderr
    assert "line " in result.stderr
    assert "column " in result.stderr
    assert "trailing comma" in result.stderr
    assert "private sample" not in result.stderr
    assert "datathor infer " in result.stderr


def test_infer_keeps_terminal_controls_out_of_warnings() -> None:
    result = runner.invoke(app, ["infer"], input='{"id":1,"status\\u009b":null}')
    assert result.exit_code == 0, result.output
    assert "status" in result.stderr
    assert "\x9b" not in result.output
    assert "status\x9b" in json.loads(result.stdout)["entities"][0]["fields"]


def test_infer_protects_redirected_input_from_overwriting(tmp_path: Path) -> None:
    source = tmp_path / "response.json"
    source.write_bytes(b'{"id":42}')
    with source.open("rb") as response:
        command = [sys.executable, "-m", "datathor.main", "infer", "--out", str(source)]
        result = subprocess.run(command, stdin=response, capture_output=True, text=True, timeout=10, check=False)  # noqa: S603
    assert result.returncode == 1
    assert "Choose a different output path" in result.stderr
    assert source.read_bytes() == b'{"id":42}'
