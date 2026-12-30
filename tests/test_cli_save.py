from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path
from unittest.mock import Mock

import click
import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from datathor.cli import app
from datathor.server.library import read_by_name
from datathor.server.live import MAX_SPEC_BYTES, LiveMock

runner = CliRunner()
NAME = "Mika's devices"
SPEC = json.dumps(
    {
        "name": "inventory",
        "entities": [{"name": "device", "count": 4, "fields": {"id": "integer"}}],
        "endpoints": [{"entity": "device", "path": "/devices"}],
    },
)


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "saved mocks"
    monkeypatch.setenv("DATATHOR_HOME", str(folder))
    monkeypatch.chdir(tmp_path)
    return folder


def test_infer_saves_a_runnable_copy_without_the_sample(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sample = b'{"data":{"items":[{"id":7342,"label":"private sample"}]},"trace":"secret value"}'
    source = Path("response.json")
    source.write_bytes(sample)
    args = ["infer", str(source), "--collection", "data.items", "--path", "/devices", "--count", "3"]
    plain = runner.invoke(app, args)
    assert plain.exit_code == 0
    assert not home.exists()

    result = runner.invoke(app, [*args, "--save", NAME, "--seed", "42"], env={"UV": "uv", "UV_RUN_RECURSION_DEPTH": None})
    assert result.exit_code == 0, result.output
    assert source.read_bytes() == sample
    assert "metadata" in result.stderr
    entry, text = read_by_name(NAME)
    assert json.loads(text) == json.loads(plain.stdout)
    assert entry.seed == 42
    for value in ("private sample", "secret value", "7342"):
        assert value not in text + result.output

    command = shlex.split(result.stdout.splitlines()[-1])
    assert command == ["uvx", "datathor", "serve", "--saved", NAME]
    start = Mock()
    monkeypatch.setattr("datathor.cli.startup.run_server", start)
    assert runner.invoke(app, command[2:]).exit_code == 0
    listing = json.loads(runner.invoke(app, ["list", "--json"]).stdout)
    with TestClient(LiveMock(start.call_args.args[0]), base_url="http://127.0.0.1:9999", client=("127.0.0.1", 8123)) as client:
        assert len(client.get("/devices").json()["data"]["items"]) == 3
        assert client.get("/_datathor/api/specs", headers={"X-Datathor-Revision": "0"}).json() == {"specs": listing}


@pytest.mark.parametrize("source", [None, "-", "my spec.json"])
def test_save_accepts_an_existing_spec_from_a_file_or_pipe(source: str | None) -> None:
    path = Path(source) if source and source != "-" else None
    if path:
        path.write_text(SPEC)
    args = ["save", NAME, source] if source else ["save", NAME]
    result = runner.invoke(app, args, input=None if path else SPEC)
    assert result.exit_code == 0, result.output
    assert "serve --saved" in result.stdout
    entry, text = read_by_name(NAME)
    assert entry.seed == 0
    assert json.loads(text) == json.loads(SPEC)
    if path:
        assert path.read_text() == SPEC


def test_both_save_paths_require_explicit_replacement_and_keep_the_seed() -> None:
    assert runner.invoke(app, ["save", "Café", "--seed", "17"], input=SPEC).exit_code == 0
    previous = read_by_name("Café")
    inferred = ["infer", "--save", "  CAFE\u0301  "]
    for args, text in [(inferred, '{"id":1}'), (["save", "café"], SPEC)]:
        duplicate = runner.invoke(app, args, input=text)
        assert duplicate.exit_code == 1
        assert "--replace" in duplicate.stderr
        assert read_by_name("Café") == previous

    result = runner.invoke(app, [*inferred, "--replace"], input='{"id":1}')
    assert result.exit_code == 0, result.output
    updated, text = read_by_name("Café")
    assert updated.id == previous[0].id
    assert updated.version == previous[0].version + 1
    assert updated.seed == 17
    assert json.loads(text)["endpoints"][0]["path"] == "/records"
    assert runner.invoke(app, ["save", "Café", "--replace", "--seed", "0"], input=SPEC).exit_code == 0
    assert read_by_name("Café")[0].seed == 0


@pytest.mark.parametrize("options", [["--seed", "0"], ["--replace"], ["--out", "spec.json", "--save", NAME]])
def test_infer_rejects_incompatible_output_options(home: Path, options: list[str]) -> None:
    result = runner.invoke(app, ["infer", *options], input='{"id":1}')
    assert result.exit_code == 2
    assert "--save" in result.stderr
    assert not result.stdout
    assert not home.exists()
    assert not Path("spec.json").exists()


@pytest.mark.parametrize("args", [["save", " "], ["infer", "--save", "x" * 81]])
def test_invalid_names_leave_the_library_uncreated(args: list[str], home: Path) -> None:
    result = runner.invoke(app, args, input=SPEC if args[0] == "save" else '{"id":1}')
    assert result.exit_code != 0
    assert "80" in result.stderr
    assert not home.exists()


def test_save_requires_a_file_or_a_pipe_in_an_interactive_terminal(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    with app.make_context("datathor", ["save", NAME]) as ctx, pytest.raises(click.exceptions.Exit) as exc:
        app.invoke(ctx)
    assert exc.value.exit_code == 2
    assert not home.exists()


@pytest.mark.parametrize(
    "invalid",
    [
        b'{"title":"private sample",',
        b"\xff",
        b"{}",
        SPEC.replace("/devices", "/_datathor").encode(),
        pytest.param(b" " * MAX_SPEC_BYTES + SPEC.encode(), id="too-large"),
    ],
)
def test_bad_spec_never_replaces_a_saved_mock(invalid: bytes) -> None:
    assert runner.invoke(app, ["save", NAME], input=SPEC).exit_code == 0
    previous = read_by_name(NAME)
    result = runner.invoke(app, ["save", NAME, "--replace", "--seed", "34"], input=invalid)
    assert result.exit_code == 1
    assert result.stderr
    assert not result.stdout
    assert "private sample" not in result.stderr
    assert read_by_name(NAME) == previous


def test_retry_keeps_the_saved_name_and_inference_options() -> None:
    source = Path("broken response.json")
    source.write_text('{"data":')
    options = ["--save", NAME, "--collection", "data.items", "--path", "/devices", "--count", "3", "--seed", "0", "--replace"]
    result = runner.invoke(app, ["infer", str(source), *options], env={"UV": None, "UV_RUN_RECURSION_DEPTH": None})
    assert result.exit_code == 1
    command = shlex.split(result.stderr.splitlines()[-1])
    assert command[:2] == ["datathor", "infer"]
    with app.commands["infer"].make_context("infer", command[2:]) as retry, app.commands["infer"].make_context("infer", [str(source), *options]) as original:
        assert retry.params == original.params


def test_cli_does_not_overwrite_a_dashboard_edit_during_generation(monkeypatch: pytest.MonkeyPatch) -> None:
    from datathor.generate import generate
    from datathor.server.library import save_spec

    saved = save_spec(NAME, SPEC, seed=17, endpoints=1, target=None)
    edited = SPEC.replace("/devices", "/sensors")

    def concurrent_edit(*args, **kwargs):
        save_spec(NAME, edited, seed=42, endpoints=1, target=(saved.id, saved.version))
        return generate(*args, **kwargs)

    monkeypatch.setattr("datathor.generate.generate", concurrent_edit)
    result = runner.invoke(app, ["save", NAME, "--replace"], input=SPEC)
    assert result.exit_code == 1
    assert "changed" in result.stderr
    entry, text = read_by_name(NAME)
    assert (entry.seed, text) == (42, edited)
