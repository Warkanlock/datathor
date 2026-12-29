from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from datathor.cli.output import EXIT_BAD_INPUT, load_or_exit, out


def validate(
    spec_path: Annotated[Path, typer.Argument(help="Path to the spec file.")],
    strict: Annotated[bool, typer.Option("--strict", help="Exit with status 1 if the spec has warnings.")] = False,
) -> None:
    """Check a spec. Report the JSON path of every problem."""
    spec = load_or_exit(spec_path)
    warnings = spec.warnings
    failed = strict and bool(warnings)
    status = "failed" if failed else "ok"
    out.print(f"{status}: {len(spec.entities)} entities, {len(spec.endpoints)} endpoints, {spec.reference_count} references, {len(warnings)} warnings")
    for warning in warnings:
        out.print(f"[yellow]warning:[/yellow] {warning}")
    if failed:
        raise typer.Exit(EXIT_BAD_INPUT)
