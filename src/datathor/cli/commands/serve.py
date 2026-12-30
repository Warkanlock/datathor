from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import click

from datathor.cli.errors import display_text, show_error
from datathor.cli.help import Command
from datathor.cli.output import EXIT_BAD_INPUT, load_or_exit

if TYPE_CHECKING:
    from fastapi import FastAPI


def _saved_app(name: str, seed: int | None) -> FastAPI:
    from datathor.server import library

    try:
        entry, text = library.read_by_name(name)
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint="--saved") from exc
    except library.MissingSpecError as exc:
        show_error(f"No saved spec named {name!r}.", action="List saved specs", command=["list"])
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc
    except library.LibraryError as exc:
        show_error(str(exc))
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc

    from datathor.server.live import SpecTooLargeError, build_saved_app
    from datathor.spec import SpecError

    try:
        return build_saved_app(entry, text, seed=seed)
    except SpecTooLargeError as exc:
        show_error(f"Saved spec {entry.name!r} exceeds 1 MiB.", hint="Reduce the spec size in the dashboard editor.")
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc
    except SpecError as exc:
        show_error(f"Cannot run saved spec {entry.name!r}.", problems=exc.problems, hint="Edit the saved spec in the dashboard.")
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc


def _file_or_demo(spec_path: Path | None, seed: int | None) -> FastAPI:
    if spec_path is None:
        from datathor.spec import loads
        from datathor.spec.starter import starter_spec

        spec = loads(json.dumps(starter_spec()))
    else:
        spec = load_or_exit(spec_path)

    from datathor.generate import generate
    from datathor.server import build_app

    return build_app(spec, generate(spec, seed=0 if seed is None else seed))


@click.command(cls=Command, epilog='datathor serve --seed 42\ndatathor serve --saved "Task board"\ndatathor serve spec.json --port 8080')
@click.argument("spec_path", required=False, type=click.Path(path_type=Path), help="JSON spec file. With no file or --saved, run the built-in demo.")
@click.option("--saved", metavar="NAME", help="Run a saved spec by name. See datathor list.")
@click.option("--port", default=9999, help="Listen on this port. Use 0 for a free port.")
@click.option("--host", default="127.0.0.1", help="Bind to this address.")
@click.option("--seed", type=int, help="Override the seed for this run. Defaults to the saved seed or 0 for a file or demo.")
def serve(spec_path: Path | None, saved: str | None, port: int, host: str, seed: int | None) -> None:
    """Start the local API and dashboard."""
    if not 0 <= port <= 65535:
        raise click.UsageError("Use a whole number from 0 to 65535 for --port.")
    if saved is not None and spec_path is not None:
        raise click.UsageError("Choose either a spec file or --saved NAME.")
    app = _saved_app(saved, seed) if saved is not None else _file_or_demo(spec_path, seed)
    for warning in app.state.spec.warnings:
        click.secho(f"warning: {display_text(warning)}", fg="yellow", err=True)

    from datathor.cli.startup import run_server

    run_server(app, host, port)
