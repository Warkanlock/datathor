from __future__ import annotations

import json
from pathlib import Path

import click

from datathor.cli.output import write_json


@click.command()
@click.option("--name", default="demo", help="Set the name of the starter spec.")
@click.option("--collection", help="Create a single collection with this route name and no authentication.")
@click.option("--out", "out_path", type=click.Path(path_type=Path), help="Write the spec to this file instead of standard output.")
def init(name: str, collection: str | None, out_path: Path | None) -> None:
    """Write a JSON spec for the demo or a custom collection."""
    from datathor.spec.starter import starter_spec

    try:
        body = starter_spec(name, collection)
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint="--collection") from exc
    write_json(json.dumps(body, indent=2) + "\n", out_path, f"a starter spec for {name}")
