from __future__ import annotations

from datathor import __version__
from datathor.cli.output import out


def version() -> None:
    """Print the version."""
    out.print(__version__)
