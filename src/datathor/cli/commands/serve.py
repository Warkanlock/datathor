from __future__ import annotations

import json
from pathlib import Path

import click

from datathor.cli.help import Command
from datathor.cli.output import load_or_exit


@click.command(cls=Command, epilog="datathor serve --seed 42\ndatathor serve spec.json --port 8080")
@click.argument("spec_path", required=False, type=click.Path(path_type=Path), help="JSON spec file. Omit it to run the built-in demo.")
@click.option("--port", default=9999, help="Listen on this port. Use 0 for a free port.")
@click.option("--host", default="127.0.0.1", help="Bind to this address.")
@click.option("--seed", default=0, help="Seed for generated records.")
def serve(spec_path: Path | None, port: int, host: str, seed: int) -> None:
    """Start the local API and dashboard."""
    if not 0 <= port <= 65535:
        raise click.UsageError("Use a whole number from 0 to 65535 for --port.")
    if spec_path is None:
        from datathor.spec import loads
        from datathor.spec.starter import starter_spec

        spec = loads(json.dumps(starter_spec()))
    else:
        spec = load_or_exit(spec_path)
    for warning in spec.warnings:
        click.secho(f"warning: {warning}", fg="yellow", err=True)

    from datathor.cli.startup import run_server
    from datathor.generate import generate
    from datathor.server import build_app

    dataset = generate(spec, seed=seed)
    run_server(build_app(spec, dataset), host, port)
