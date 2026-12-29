from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from datathor.cli.output import count_label, err, load_or_exit, out


def serve(
    spec_path: Annotated[Path, typer.Argument(help="Path to the JSON spec.")],
    port: Annotated[int, typer.Option(help="Port to listen on.")] = 9999,
    host: Annotated[str, typer.Option(help="Address to listen on.")] = "127.0.0.1",
    seed: Annotated[int, typer.Option(help="Reuse the seed with the same spec and package versions to generate the same rows.")] = 0,
) -> None:
    """Run the local mock API and web UI on the same port."""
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
    total = sum(len(rows) for rows in dataset.rows.values())
    out.print(f"seed {seed}, {count_label(total, 'row')} across {count_label(len(spec.entities), 'entity', 'entities')}")
    uvicorn.run(server, host=host, port=port, log_level="warning")
