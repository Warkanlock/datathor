from __future__ import annotations

import click

from datathor import __version__


@click.command()
def version() -> None:
    """Print the version."""
    click.echo(__version__)
