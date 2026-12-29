from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from datathor.cli.output import count_label, load_or_exit


def serve(
    spec_path: Annotated[Path | None, typer.Argument(help="Path to a JSON spec. Omit it to run the project and task demo in memory.")] = None,
    port: Annotated[int, typer.Option(help="Port to listen on.")] = 9999,
    host: Annotated[str, typer.Option(help="Address to listen on.")] = "127.0.0.1",
    seed: Annotated[int, typer.Option(help="Reuse the seed with the same spec and package versions to generate the same rows.")] = 0,
) -> None:
    """Start the local API and dashboard with a spec or the built-in demo."""
    if spec_path is None:
        from datathor.spec import loads
        from datathor.spec.starter import starter_spec

        spec = loads(json.dumps(starter_spec()))
    else:
        spec = load_or_exit(spec_path)
    for warning in spec.warnings:
        typer.secho(f"warning: {warning}", fg=typer.colors.YELLOW, err=True)

    import uvicorn

    from datathor.generate import generate
    from datathor.server import build_app
    from datathor.server.ui import UI_PREFIX

    dataset = generate(spec, seed=seed)
    server = build_app(spec, dataset)

    address = f"[{host}]" if ":" in host else host
    base = f"http://{address}:{port}"
    total = sum(len(rows) for rows in dataset.rows.values())
    typer.echo(f"Serving {spec.name} with seed {seed}, {count_label(total, 'row')} across {count_label(len(spec.entities), 'entity', 'entities')}")
    typer.echo(f"API        {base}{spec.base_path}")
    typer.echo(f"Dashboard  {base}{UI_PREFIX}")
    uvicorn.run(server, host=host, port=port, log_level="warning")
