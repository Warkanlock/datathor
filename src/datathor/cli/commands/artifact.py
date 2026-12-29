from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from datathor.cli.output import EXIT_BAD_INPUT, count_label, write_json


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
    from datathor.importers import ArtifactError, import_entities

    try:
        result = import_entities(artifact_path, name=name)
    except ArtifactError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(EXIT_BAD_INPUT) from exc

    entities = result.spec["entities"]
    fields = sum(len(entity["fields"]) for entity in entities)
    summary = f"{count_label(len(entities), 'entity', 'entities')}, {count_label(fields, 'field')}, 0 endpoints"
    write_json(json.dumps(result.spec, indent=2) + "\n", out_path, summary, source=artifact_path)

    typer.secho(f"{len(result.gaps)} gaps to review", bold=True, err=True)
    for gap in result.gaps:
        typer.echo(f"gap {gap.path} {gap.what}: {gap.why}", err=True)

    if result.suggested_endpoints:
        typer.secho("suggested endpoints", bold=True, err=True)
        for suggestion in result.suggested_endpoints:
            typer.echo(suggestion, err=True)
