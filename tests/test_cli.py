from __future__ import annotations

import json
import shlex
import socket
import sys
from pathlib import Path
from unittest.mock import Mock

import click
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
    help_result = runner.invoke(app, ["--help"])
    assert result.exit_code == 2
    assert help_result.exit_code == 0
    assert result.stdout == help_result.stdout
    assert "uvx datathor serve --seed 42" in result.stdout
    assert result.stderr == ""


@pytest.mark.parametrize("command", [None, *app.commands])
def test_help_fits_a_narrow_pipe_without_color_or_truncated_commands(command: str | None) -> None:
    args = [command, "--help"] if command else ["--help"]
    result = runner.invoke(app, args, terminal_width=40, env={"TERM": "xterm-256color", "NO_COLOR": None})

    assert result.exit_code == 0
    assert result.stderr == ""
    assert result.stdout.isascii()
    assert "\x1b" not in result.stdout
    assert f"v{__version__}" in result.stdout
    assert max(map(len, result.stdout.splitlines())) <= 40
    if command:
        assert f"datathor {command}" in result.stdout
        for param in app.commands[command].params:
            if isinstance(param, click.Option):
                assert param.opts[0] in result.stdout
    else:
        for cmd in app.commands.values():
            assert cmd.name in result.stdout
            assert cmd.help.splitlines()[0] in " ".join(result.stdout.split())


def test_serve_help_describes_the_demo_and_defaults():
    result = runner.invoke(app, ["serve", "--help"])

    assert result.exit_code == 0
    assert "datathor serve [OPTIONS] [SPEC_PATH]" in result.stdout
    assert "datathor serve --seed 42" in result.stdout
    assert "demo" in result.stdout
    assert "--saved" in result.stdout
    assert "saved seed or 0" in " ".join(result.stdout.split())
    for default in ("127.0.0.1", "9999"):
        assert f"[default: {default}]" in result.stdout


def test_help_respects_terminal_color_preferences(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("COLORTERM", "truecolor")
    with app.make_context("datathor", [], color=True, terminal_width=80) as ctx:
        colored = ctx.get_help()
        assert "\x1b[38;2;246;107;56m" in colored
        assert "uvx datathor serve --seed 42" in click.unstyle(colored)
        monkeypatch.setenv("NO_COLOR", "1")
        plain = ctx.get_help()
        assert plain.isascii()
        assert "\x1b" not in plain
        monkeypatch.delenv("NO_COLOR")
        monkeypatch.setenv("TERM", "dumb")
        assert ctx.get_help() == plain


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
    monkeypatch.setattr("datathor.cli.startup.run_server", run)
    result = runner.invoke(app, ["serve", "--seed", "42"])

    assert result.exit_code == 0, result.output
    assert not list(tmp_path.iterdir())
    run.assert_called_once()
    assert run.call_args.args[1:] == ("127.0.0.1", 9999)
    demo = loads(runner.invoke(app, ["init"]).stdout)
    server = run.call_args.args[0]
    assert server.state.spec == demo
    assert server.state.dataset == generate(demo, seed=42)


def test_serve_keeps_explicit_specs_and_bind_options(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = Mock()
    monkeypatch.setattr("datathor.cli.startup.run_server", run)
    path = tmp_path / "custom.json"
    runner.invoke(app, ["init", "--collection", "devices", "--out", str(path)])
    result = runner.invoke(app, ["serve", str(path), "--host", "::1", "--port", "8081"])

    assert result.exit_code == 0, result.output
    server = run.call_args.args[0]
    assert server.state.dataset.seed == 0
    assert server.state.dataset.count("devices") == 100
    assert run.call_args.args[1:] == ("::1", 8081)


def test_serve_rejects_an_explicit_invalid_spec_instead_of_running_the_demo(bad_spec: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = Mock()
    monkeypatch.setattr("datathor.cli.startup.run_server", run)
    result = runner.invoke(app, ["serve", str(bad_spec)])

    assert result.exit_code == 1
    assert "entities.0.fields.name.type" in result.stderr
    run.assert_not_called()


def test_serve_prints_the_bound_port_in_plain_logs(monkeypatch: pytest.MonkeyPatch) -> None:
    import uvicorn

    ports: list[int] = []

    async def record_port(server: uvicorn.Server) -> None:
        ports.append(server.servers[0].sockets[0].getsockname()[1])

    monkeypatch.setattr(uvicorn.Server, "main_loop", record_port)
    result = runner.invoke(app, ["serve", "--seed", "42", "--port", "0"])
    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    assert ports[0] > 0
    assert result.stdout.splitlines() == [
        "Serving demo with seed 42, 225 rows across 2 entities",
        f"API        http://127.0.0.1:{ports[0]}/api/v1",
        f"Dashboard  http://127.0.0.1:{ports[0]}/_datathor",
    ]


@pytest.mark.parametrize("saved,seed", [(False, 42), (True, 0), (True, None)])
def test_busy_port_suggests_a_free_port_and_preserves_options(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, saved: bool, seed: int | None) -> None:
    from datathor.server.library import save_spec

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATATHOR_HOME", str(tmp_path / "library"))
    name = "team's mock.json"
    if saved:
        save_spec(name, runner.invoke(app, ["init"]).stdout, seed=19, endpoints=3, target=None)
        source = ["--saved", name]
    else:
        runner.invoke(app, ["init", "--out", name])
        source = [name]
    seed_option = [] if seed is None else ["--seed", str(seed)]
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = str(listener.getsockname()[1])
        args = ["serve", *source, *seed_option, "--host", "127.0.0.1", "--port", port]
        result = runner.invoke(app, args, env={"UV": "uv", "UV_RUN_RECURSION_DEPTH": None})
    assert result.exit_code in {1, 3}  # Uvicorn 0.30 exits with 1 on a busy port.
    assert result.stdout == ""
    assert f"Port {port} is already in use on 127.0.0.1" in result.stderr
    assert "Errno" not in result.stderr
    retry = shlex.split(result.stderr.splitlines()[-1])
    assert retry[:3] == ["uvx", "datathor", "serve"]
    with app.commands["serve"].make_context("serve", retry[3:]) as ctx:
        assert ctx.params == {"seed": seed, "spec_path": None if saved else Path(name), "saved": name if saved else None, "port": 0, "host": "127.0.0.1"}


@pytest.mark.parametrize("width", [40, 80])
def test_startup_matches_help_and_keeps_urls_intact(width: int, monkeypatch: pytest.MonkeyPatch) -> None:
    from datathor.cli.startup import startup_message
    from datathor.generate import generate
    from datathor.spec import loads

    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("COLORTERM", "truecolor")
    source = json.loads(runner.invoke(app, ["init", "--name", "sensor", "--collection", "devices"]).stdout)
    source["entities"][0]["count"] = 1
    source["base_path"] = "/v2"
    spec = loads(json.dumps(source))
    dataset = generate(spec, seed=42)

    with app.make_context("datathor", [], color=True, terminal_width=width) as ctx:
        message = startup_message(ctx, spec, dataset, "::1", 8081)
        assert message.splitlines()[:2] == ctx.command.commands["serve"].make_context("serve", [], parent=ctx).get_help().splitlines()[:2]
        assert "\x1b[38;2;246;107;56m" in message
        text = click.unstyle(message)
        assert max(map(len, text.splitlines())) <= width
        assert "Serving sensor" in text
        assert "Seed 42 · 1 row · 1 entity" in text
        assert text.index("http://[::1]:8081/_datathor") < text.index("http://[::1]:8081/v2")
        assert "Ctrl+C" in text

        monkeypatch.setenv("NO_COLOR", "1")
        plain = startup_message(ctx, spec, dataset, "::1", 8081)
        assert plain.isascii()
        assert "\x1b" not in plain
        assert "Serving sensor with seed 42, 1 row across 1 entity" in plain
        monkeypatch.delenv("NO_COLOR")
        monkeypatch.setenv("TERM", "dumb")
        assert startup_message(ctx, spec, dataset, "::1", 8081) == plain


@pytest.mark.parametrize("value", ["-1", "65536", "invalid"])
def test_invalid_port_is_a_usage_error(value: str) -> None:
    result = runner.invoke(app, ["serve", "--port", value])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "--port" in result.stderr
    assert "datathor serve --help" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("command", ["serve", "validate", "generate", "import"])
def test_invalid_json_names_the_location_and_fix_without_echoing_input(command: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    spec = Path("my spec.json")
    spec.write_text('{\n  "name": "private-value",\n}', encoding="utf-8")
    result = runner.invoke(app, [command, str(spec)])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Invalid JSON in my spec.json" in result.stderr
    assert "line " in result.stderr
    assert "column " in result.stderr
    assert "Remove the trailing comma" in result.stderr
    assert "private-value" not in result.stderr
    assert "\x1b" not in result.stderr
    action = "import" if command == "import" else "validate"
    assert shlex.split(result.stderr.splitlines()[-1])[-3:] == ["datathor", action, str(spec)]


@pytest.mark.parametrize(
    "content,fix",
    [
        (b"\xff", "UTF-8"),
        (b"", "empty"),
        (b'{"name": "demo"', "ends early"),
        (b'{"name": "demo" "entities": []}', "missing comma"),
        (b'{"name" "demo"}', "colon"),
        (b'{name: "demo"}', "double quotes"),
        (b"[]", "JSON object"),
    ],
)
def test_input_errors_give_specific_fixes(content: bytes, fix: str, tmp_path: Path) -> None:
    spec = tmp_path / "demo.json"
    spec.write_bytes(content)
    result = runner.invoke(app, ["serve", str(spec)])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert fix in result.stderr


def test_invalid_spec_lists_all_fields_and_keeps_strict_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    spec = Path("-devices.json")
    fields = {"id": "string", "enum": "emaill", "ref": "nonsense", "list": {"list": "integre"}}
    spec.write_text(json.dumps({"name": "demo", "entities": [{"name": "device", "fields": fields}]}))
    result = runner.invoke(app, ["validate", "--strict", "--", str(spec)])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr.index("entities.0.fields.enum.type") < result.stderr.index("entities.0.fields.ref.type") < result.stderr.index("entities.0.fields.list.list")
    assert 'Did you mean "email"?' in result.stderr
    assert 'Did you mean "integer"?' in result.stderr
    assert "datathor validate --strict -- -devices.json" in result.stderr


def test_error_style_follows_stderr(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from datathor.cli.errors import show_error

    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: False)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    with app.make_context("datathor", [], terminal_width=40) as ctx:
        show_error("Missing file", ctx=ctx)
        result = capsys.readouterr()
        assert result.out == ""
        assert "ϟ" in result.err
        assert f"v{__version__}" in result.err
        assert "\x1b" in result.err
        monkeypatch.setenv("NO_COLOR", "1")
        show_error("Missing file", ctx=ctx)
        assert capsys.readouterr().err == "ERROR  Missing file\n"
        monkeypatch.delenv("NO_COLOR")
        monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
        monkeypatch.setattr(sys.stderr, "isatty", lambda: False)
        show_error("Missing file", ctx=ctx)
        assert capsys.readouterr().err == "ERROR  Missing file\n"
