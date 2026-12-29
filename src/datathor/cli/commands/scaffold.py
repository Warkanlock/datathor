from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from datathor.cli.output import write_json


def init(
    name: Annotated[str, typer.Option(help="Set the name of the starter spec.")] = "demo",
    collection: Annotated[str | None, typer.Option(help="Create a single collection with this route name and no authentication.")] = None,
    out_path: Annotated[Path | None, typer.Option("--out", help="Write the spec to this file instead of standard output.")] = None,
) -> None:
    """Write a JSON spec for a custom collection or the project and task demo."""
    from datathor.spec.starter import starter_spec

    try:
        body = starter_spec(name, collection)
    except ValueError as exc:
        raise typer.BadParameter(str(exc), param_hint="--collection") from exc
    write_json(json.dumps(body, indent=2) + "\n", out_path, f"a starter spec for {name}")
