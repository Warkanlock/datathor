from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from datathor.cli.output import EXIT_BAD_INPUT, count_label, err, write_json
from datathor.importers import ArtifactError, import_entities


def import_artifact(
    artifact_path: Annotated[Path, typer.Argument(help="JSON file with an entities list.")],
    name: Annotated[str | None, typer.Option(help="Defaults to the file name without the extension or a trailing -entities or _entities.")] = None,
    out_path: Annotated[Path | None, typer.Option("--out", help="Write the spec skeleton to this file.")] = None,
) -> None:
    """
    Create a spec skeleton from an entity list.

    Without --out, datathor writes JSON to standard output.
    It reports gaps and suggested routes on standard error.
    """
    try:
        result = import_entities(artifact_path, name=name)
    except ArtifactError as exc:
        err.print(str(exc), style="red", markup=False)
        raise typer.Exit(EXIT_BAD_INPUT) from exc

    entities = result.spec["entities"]
    fields = sum(len(entity["fields"]) for entity in entities)
    summary = f"{count_label(len(entities), 'entity', 'entities')}, {count_label(fields, 'field')}, 0 endpoints"
    write_json(json.dumps(result.spec, indent=2) + "\n", out_path, summary, source=artifact_path)

    err.print(f"[bold]{len(result.gaps)} gaps to review[/bold]")
    for gap in result.gaps:
        err.print(f"gap {gap.path} {gap.what}: {gap.why}", markup=False)

    if result.suggested_endpoints:
        err.print("[bold]suggested endpoints[/bold]")
        for suggestion in result.suggested_endpoints:
            err.print(suggestion, markup=False)
