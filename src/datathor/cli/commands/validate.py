from __future__ import annotations

from pathlib import Path

import click

from datathor.cli.help import Command
from datathor.cli.output import EXIT_BAD_INPUT, count_label, load_or_exit


@click.command(cls=Command, epilog="datathor validate spec.json --strict")
@click.argument("spec_path", type=click.Path(path_type=Path), help="Path to the JSON spec.")
@click.option("--strict", is_flag=True, help="Exit with status 1 if the spec has warnings.")
def validate(spec_path: Path, *, strict: bool) -> None:
    """Check a spec and report errors by JSON path."""
    spec = load_or_exit(spec_path)
    warnings = spec.warnings
    failed = strict and bool(warnings)
    status = "failed" if failed else "ok"
    counts = (
        count_label(len(spec.entities), "entity", "entities"),
        count_label(len(spec.endpoints), "endpoint"),
        count_label(spec.reference_count, "reference"),
        count_label(len(warnings), "warning"),
    )
    click.echo(f"{status}: {', '.join(counts)}")
    for warning in warnings:
        click.secho(f"warning: {warning}", fg="yellow")
    if failed:
        raise click.exceptions.Exit(EXIT_BAD_INPUT)
