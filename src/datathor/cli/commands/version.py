from __future__ import annotations

import click

from datathor import __version__
from datathor.cli.help import Command


@click.command(cls=Command)
def version() -> None:
    """Print the installed version."""
    click.echo(__version__)
