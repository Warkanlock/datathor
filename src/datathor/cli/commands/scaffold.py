from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from datathor.cli.output import write_json
from datathor.cli.starter import STARTER_SPEC


def init(
    name: Annotated[str, typer.Option(help="Set the name of the starter spec.")] = "demo",
    out_path: Annotated[Path | None, typer.Option("--out", help="Write the spec to this file instead of standard output.")] = None,
) -> None:
    """Write a starter JSON spec with vendor and invoice endpoints."""
    body = json.loads(json.dumps(STARTER_SPEC))
    body["name"] = name
    write_json(json.dumps(body, indent=2) + "\n", out_path, f"a starter spec for {name}")
