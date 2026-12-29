from __future__ import annotations

import typer

from datathor import __version__


def version() -> None:
    """Print the version."""
    typer.echo(__version__)
