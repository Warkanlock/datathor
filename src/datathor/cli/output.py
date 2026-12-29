from __future__ import annotations

from typing import TYPE_CHECKING

import typer
from rich.console import Console

from datathor.spec import SpecError, load

if TYPE_CHECKING:
    from pathlib import Path

    from datathor.spec.models import Spec

EXIT_BAD_INPUT = 1

out = Console()
err = Console(stderr=True)


def load_or_exit(spec_path: Path) -> Spec:
    """Load a spec, or print every problem and exit non-zero."""
    try:
        return load(spec_path)
    except SpecError as exc:
        err.print(f"[red]{exc.render()}[/red]")
        raise typer.Exit(EXIT_BAD_INPUT) from exc


def write_json(text: str, out_path: Path | None, made: str) -> None:
    """
    Write a JSON document to a file, or to standard output when no file is named.

    Standard output goes through `print`, not `Console.print`: rich wraps and highlights,
    which corrupts a redirect into a file.
    """
    if out_path is None:
        print(text, end="")
        return
    out_path.write_text(text, encoding="utf-8")
    out.print(f"wrote {out_path}: {made}")
