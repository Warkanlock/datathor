from __future__ import annotations

import json
from pathlib import Path

import click

from datathor.cli.help import Command
from datathor.cli.output import write_json


@click.command(cls=Command, epilog="datathor init --out spec.json\ndatathor init --collection devices")
@click.option("--name", default="demo", help="Name the starter spec.")
@click.option("--collection", help="Create one collection without authentication.")
@click.option("--out", "out_path", type=click.Path(path_type=Path), help="Write JSON to a file instead of standard output.")
def init(name: str, collection: str | None, out_path: Path | None) -> None:
    """Write a JSON spec for the demo or a custom collection."""
    from datathor.spec.starter import starter_spec

    try:
        body = starter_spec(name, collection)
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint="--collection") from exc
    write_json(json.dumps(body, indent=2) + "\n", out_path, f"a starter spec for {name}")
