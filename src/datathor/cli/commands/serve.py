from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from datathor.cli.output import err, load_or_exit, out


def serve(
    spec_path: Annotated[Path, typer.Argument(help="Path to the spec file.")],
    port: Annotated[int, typer.Option(help="Port to listen on.")] = 9999,
    host: Annotated[str, typer.Option(help="Address to bind.")] = "127.0.0.1",
    seed: Annotated[int, typer.Option(help="Seed for the generated data. The same seed gives the same rows.")] = 0,
) -> None:
    """Boot the mock API and the web UI on one port."""
    import uvicorn

    from datathor.generate import generate
    from datathor.server import build_app

    spec = load_or_exit(spec_path)
    for warning in spec.warnings:
        err.print(f"[yellow]warning:[/yellow] {warning}")

    dataset = generate(spec, seed=seed)
    server = build_app(spec, dataset)

    base = f"http://{host}:{port}"
    out.print(f"serving [bold]{spec.name}[/bold] on {base}   ui: {base}/_datathor")
    out.print(f"seed {seed}, {sum(len(rows) for rows in dataset.rows.values())} rows across {len(spec.entities)} entities")
    uvicorn.run(server, host=host, port=port, log_level="warning")
