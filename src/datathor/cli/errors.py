from __future__ import annotations

import json
import os
import shlex
from typing import TYPE_CHECKING

import click

from datathor.cli.terminal import TerminalFormatter

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from datathor.importers import ArtifactError
    from datathor.spec import SpecError


def file_argument(path: Path) -> list[str]:
    value = str(path)
    return ["--", value] if value.startswith("-") else [value]


def _command(args: Sequence[str]) -> str:
    if os.getenv("UV_RUN_RECURSION_DEPTH"):
        prefix = ["uv", "run"]
    elif os.getenv("UV"):
        prefix = ["uvx"]
    else:
        prefix = []
    return shlex.join([*prefix, "datathor", *args])


def display_text(text: str) -> str:
    if text.isprintable():
        return text
    return "".join(ch if ch.isprintable() else ascii(ch)[1:-1] for ch in text)


def show_error(
    title: str,
    *,
    hint: str = "",
    problems: Sequence[tuple[str, str]] = (),
    action: str = "",
    command: Sequence[str] = (),
    ctx: click.Context | None = None,
) -> None:
    ctx = ctx or click.get_current_context()
    out = TerminalFormatter(ctx, err=True)
    if out.branded:
        out.header(ctx.info_name if ctx.parent else None)
    badge = click.style("ERROR", fg="bright_red", bold=True)
    title = display_text(title)
    if len("ERROR  ") + len(title) > out.width:
        out.write_text(badge)
        out.write_text(click.style(title, bold=True))
    else:
        out.write_text(f"{badge}  {click.style(title, bold=True)}")
    if hint:
        out.write_text(display_text(hint))
    if problems:
        out.write_paragraph()
        for path, message in problems:
            if path and path != "<root>":
                out.write(click.style(display_text(path), bold=True) + "\n")
            with out.indentation():
                out.write_text(display_text(message))
    if command and all(arg.isprintable() for arg in command):
        out.write_paragraph()
        out.write_text(out.heading(action))
        out.write("  " + _command(command) + "\n")
    click.echo(out.getvalue().rstrip(), err=True)


def _json_fix(error: json.JSONDecodeError) -> str:
    token = error.doc[error.pos : error.pos + 1]
    if error.msg.startswith("Illegal trailing comma") or (token in ("}", "]") and error.doc[: error.pos].rstrip().endswith(",")):
        return "Remove the trailing comma."
    if not error.doc.strip():
        return "The file is empty. Add a JSON object."
    if not token and error.msg.startswith("Expecting"):
        return "The file ends early. Check for a missing value, closing brace or bracket."
    fixes = {
        "Expecting property name enclosed in double quotes": "Put double quotes around each property name.",
        "Expecting ':' delimiter": "Add a colon after the property name.",
        "Expecting ',' delimiter": "Check for a missing comma between entries.",
        "Expecting value": "Enter a JSON value here. Use double quotes for strings.",
        "Unterminated string starting at": "Close the string that starts here with a double quote.",
        "Extra data": "Keep one JSON object in the file. Remove anything after it.",
    }
    return fixes.get(error.msg, error.msg)


def show_read_error(path: str, cause: OSError | UnicodeDecodeError | json.JSONDecodeError, *, action: str, command: Sequence[str]) -> None:
    if isinstance(cause, FileNotFoundError):
        show_error(f"File not found: {path}", hint="Check the path or use the full file name.")
    elif isinstance(cause, IsADirectoryError):
        show_error(f"{path} is a directory.", hint="Pass the path to a JSON file.")
    elif isinstance(cause, PermissionError):
        show_error(f"Cannot read {path}.", hint="Check that you have permission to read the file.")
    elif isinstance(cause, UnicodeDecodeError):
        show_error(f"Cannot decode {path}.", hint="Save the JSON file as UTF-8.")
    elif isinstance(cause, OSError):
        show_error(f"Cannot read {path}.", hint=cause.strerror or str(cause))
    elif isinstance(cause, json.JSONDecodeError):
        location = f"line {cause.lineno} column {cause.colno}"
        show_error(
            f"Invalid JSON in {path}",
            problems=[(location, _json_fix(cause))],
            action=action,
            command=command,
        )


def show_input_error(path: Path, error: SpecError | ArtifactError) -> None:
    from datathor.spec import SpecError

    cause = error.__cause__
    spec = isinstance(error, SpecError)
    command = ["validate" if spec else "import"]
    if spec and click.get_current_context().params.get("strict"):
        command.append("--strict")
    command.extend(file_argument(path))
    if isinstance(cause, OSError | UnicodeDecodeError | json.JSONDecodeError):
        show_read_error(str(path), cause, action="Check the spec" if spec else "Retry the import", command=command)
    elif isinstance(error, SpecError):
        show_error(f"Invalid spec in {path}", problems=error.problems, action="Check the spec", command=command)
    else:
        show_error(str(error), action="Show usage", command=["import", "--help"])
