from __future__ import annotations

import os
import stat
from contextlib import contextmanager
from typing import TYPE_CHECKING

import click

from datathor.cli.errors import display_text, show_error, show_input_error

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from pathlib import Path

    from datathor.spec.models import Spec

EXIT_BAD_INPUT = 1


def count_label(count: int, singular: str, plural: str | None = None) -> str:
    label = singular if count == 1 else (plural or singular + "s")
    return f"{count} {label}"


def load_or_exit(spec_path: Path) -> Spec:
    """Load a spec, or print every problem and exit non-zero."""
    from datathor.spec import SpecError, load

    try:
        return load(spec_path)
    except SpecError as exc:
        show_input_error(spec_path, exc)
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc


@contextmanager
def checked_outputs(targets: Iterable[Path], *, source: Path | int | None = None) -> Iterator[None]:
    """Check the entire batch before replacing the first file."""
    try:
        for target in targets:
            try:
                info = target.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                show_error(f"Cannot write {target}.", hint="Choose a regular output file without links.")
                raise click.exceptions.Exit(EXIT_BAD_INPUT)
            if source is not None and os.path.samestat(info, os.stat(source)):  # noqa: PTH116 - Source can be a descriptor.
                show_error(f"Output matches the input file {target}.", hint="Choose a different output path.")
                raise click.exceptions.Exit(EXIT_BAD_INPUT)
        yield
    except OSError as exc:
        show_error(f"Cannot write {exc.filename or 'output'}.", hint=exc.strerror or str(exc))
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc


def write_json(text: str, out_path: Path | None, made: str, *, source: Path | int | None = None) -> None:
    """Write a JSON document to a file or to standard output."""
    if out_path is None:
        print(text, end="")
        return
    with checked_outputs([out_path], source=source):
        out_path.write_text(text, encoding="utf-8")
    click.echo(f"wrote {display_text(str(out_path))}: {made}")
