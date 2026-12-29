from __future__ import annotations

import json
from pathlib import Path

import click

from datathor.cli.help import Command
from datathor.cli.output import count_label, load_or_exit


@click.command(cls=Command, epilog="datathor serve --seed 42\ndatathor serve spec.json --port 8080")
@click.argument("spec_path", required=False, type=click.Path(path_type=Path), help="JSON spec file. Omit it to run the built-in demo.")
@click.option("--port", default=9999, help="Listen on this port.")
@click.option("--host", default="127.0.0.1", help="Bind to this address.")
@click.option("--seed", default=0, help="Seed for generated records.")
def serve(spec_path: Path | None, port: int, host: str, seed: int) -> None:
    """Start the local API and dashboard."""
    if spec_path is None:
        from datathor.spec import loads
        from datathor.spec.starter import starter_spec

        spec = loads(json.dumps(starter_spec()))
    else:
        spec = load_or_exit(spec_path)
    for warning in spec.warnings:
        click.secho(f"warning: {warning}", fg="yellow", err=True)

    import uvicorn

    from datathor.generate import generate
    from datathor.server import build_app
    from datathor.server.ui import UI_PREFIX

    dataset = generate(spec, seed=seed)
    server = build_app(spec, dataset)

    address = f"[{host}]" if ":" in host else host
    base = f"http://{address}:{port}"
    total = sum(len(rows) for rows in dataset.rows.values())
    click.echo(f"Serving {spec.name} with seed {seed}, {count_label(total, 'row')} across {count_label(len(spec.entities), 'entity', 'entities')}")
    click.echo(f"API        {base}{spec.base_path}")
    click.echo(f"Dashboard  {base}{UI_PREFIX}")
    uvicorn.run(server, host=host, port=port, log_level="warning")
