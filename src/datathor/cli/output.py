from __future__ import annotations

import stat
from contextlib import contextmanager
from typing import TYPE_CHECKING

import typer
from rich.console import Console

from datathor.spec import SpecError, load

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from pathlib import Path

    from datathor.spec.models import Spec

EXIT_BAD_INPUT = 1

out = Console()
err = Console(stderr=True)


def count_label(count: int, singular: str, plural: str | None = None) -> str:
    label = singular if count == 1 else (plural or singular + "s")
    return f"{count} {label}"


def load_or_exit(spec_path: Path) -> Spec:
    """Load a spec, or print every problem and exit non-zero."""
    try:
        return load(spec_path)
    except SpecError as exc:
        err.print(f"[red]{exc.render()}[/red]")
        raise typer.Exit(EXIT_BAD_INPUT) from exc


@contextmanager
def checked_outputs(targets: Iterable[Path], *, source: Path | None = None) -> Iterator[None]:
    """Check the entire batch before replacing the first file."""
    try:
        for target in targets:
            try:
                info = target.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                err.print(f"Choose a regular output file without links. Cannot write {target}", markup=False, soft_wrap=True)
                raise typer.Exit(EXIT_BAD_INPUT)
            if source is not None and target.samefile(source):
                err.print(f"Output matches the input file {target}. Choose another output path.", markup=False, soft_wrap=True)
                raise typer.Exit(EXIT_BAD_INPUT)
        yield
    except OSError as exc:
        err.print(f"Cannot write {exc.filename or 'output'}. {exc.strerror or exc}", markup=False, soft_wrap=True)
        raise typer.Exit(EXIT_BAD_INPUT) from exc


def write_json(text: str, out_path: Path | None, made: str, *, source: Path | None = None) -> None:
    """
    Write a JSON document to a file, or to standard output when no file is named.

    Use `print` for JSON so Rich cannot wrap lines inside a string.
    """
    if out_path is None:
        print(text, end="")
        return
    with checked_outputs([out_path], source=source):
        out_path.write_text(text, encoding="utf-8")
    out.print(f"wrote {out_path}: {made}", markup=False)
