from __future__ import annotations

import json
from dataclasses import asdict
from typing import TYPE_CHECKING

import click

from datathor.cli.errors import show_error
from datathor.cli.help import Command
from datathor.cli.output import EXIT_BAD_INPUT, count_label
from datathor.cli.terminal import TerminalFormatter, command_line

if TYPE_CHECKING:
    from datathor.server.library import SavedSpec


def _listing(entries: list[SavedSpec]) -> str:
    from rich.cells import cell_len

    out = TerminalFormatter(click.get_current_context())
    if out.branded:
        out.header("list")
    if not entries:
        out.write_text("No saved specs. Create one from a sample response.")
        out.write(command_line(["infer", "response.json", "--save", "Demo"]))
        return out.getvalue().rstrip()

    # Keep full names available for copy and paste, including spaces and wide characters.
    name_width = max(len("Name"), *(cell_len(entry.name) for entry in entries))
    seed_width = max(len("Seed"), *(len(str(entry.seed)) for entry in entries))
    heading = f"{'Name':<{name_width}}  {'Seed':>{seed_width}}  Endpoints"
    if len(heading) <= out.width:
        out.write(out.heading(heading) + "\n")
        for entry in entries:
            gap = " " * (name_width - cell_len(entry.name))
            out.write(f"{click.style(entry.name, bold=True)}{gap}  {entry.seed:>{seed_width}}  {entry.endpoints:>9}\n")
    else:
        for entry in entries:
            out.write(click.style(entry.name, bold=True) + "\n")
            out.write(f"  Seed {entry.seed}  {count_label(entry.endpoints, 'endpoint')}\n")
    if out.branded:
        out.write_paragraph()
        out.write(out.heading("Run") + "  " + command_line(["serve", "--saved", entries[0].name]))
    return out.getvalue().rstrip()


@click.command("list", cls=Command, epilog='datathor list --json\ndatathor serve --saved "Task board"')
@click.option("--json", "as_json", is_flag=True, help="Print a JSON array of saved spec metadata.")
def list_specs(*, as_json: bool) -> None:
    """List specs in the local library."""
    from datathor.server import library

    try:
        entries = library.list_specs()
    except library.LibraryError as exc:
        show_error(str(exc))
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc
    if as_json:
        click.echo(json.dumps([asdict(entry) for entry in entries]))
    else:
        click.echo(_listing(entries))
