from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from datathor.cli.output import EXIT_BAD_INPUT, count_label, load_or_exit


def validate(
    spec_path: Annotated[Path, typer.Argument(help="Path to the JSON spec.")],
    strict: Annotated[bool, typer.Option("--strict", help="Exit with status 1 if the spec has warnings.")] = False,
) -> None:
    """Check a spec and report the JSON path of each problem."""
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
    typer.echo(f"{status}: {', '.join(counts)}")
    for warning in warnings:
        typer.secho(f"warning: {warning}", fg=typer.colors.YELLOW)
    if failed:
        raise typer.Exit(EXIT_BAD_INPUT)
