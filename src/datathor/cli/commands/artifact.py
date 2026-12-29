from __future__ import annotations

import json
from pathlib import Path

import click

from datathor.cli.errors import show_input_error
from datathor.cli.help import Command
from datathor.cli.output import EXIT_BAD_INPUT, count_label, write_json


@click.command("import", cls=Command, epilog="datathor import entities.json")
@click.argument("artifact_path", type=click.Path(path_type=Path), help="JSON file with an entities list.")
@click.option("--name", help="Defaults to the file name without the extension or a trailing -entities or _entities.")
@click.option("--out", "out_path", type=click.Path(path_type=Path), help="Write the draft to a file.")
def import_artifact(artifact_path: Path, name: str | None, out_path: Path | None) -> None:
    """
    Draft a spec from a JSON entity list.

    Without --out, datathor writes JSON to standard output.
    It reports gaps and suggested routes on standard error.
    """
    from datathor.importers import ArtifactError, import_entities

    try:
        result = import_entities(artifact_path, name=name)
    except ArtifactError as exc:
        show_input_error(artifact_path, exc)
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc

    entities = result.spec["entities"]
    fields = sum(len(entity["fields"]) for entity in entities)
    summary = f"{count_label(len(entities), 'entity', 'entities')}, {count_label(fields, 'field')}, 0 endpoints"
    write_json(json.dumps(result.spec, indent=2) + "\n", out_path, summary, source=artifact_path)

    click.secho(f"{len(result.gaps)} gaps to review", bold=True, err=True)
    for gap in result.gaps:
        click.echo(f"gap {gap.path} {gap.what}: {gap.why}", err=True)

    if result.suggested_endpoints:
        click.secho("suggested endpoints", bold=True, err=True)
        for suggestion in result.suggested_endpoints:
            click.echo(suggestion, err=True)
