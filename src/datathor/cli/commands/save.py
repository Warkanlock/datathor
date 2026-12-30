from __future__ import annotations

import sys
from pathlib import Path

import click

from datathor.cli.errors import show_error, show_read_error
from datathor.cli.help import Command
from datathor.cli.output import EXIT_BAD_INPUT, count_label
from datathor.cli.terminal import TerminalFormatter, command_line


def saved_name(_ctx: click.Context, _param: click.Parameter, value: str | None) -> str | None:
    if value is None:
        return None
    from datathor.server.library import label

    try:
        return label(value)
    except ValueError as exc:
        raise click.BadParameter(str(exc)) from exc


def save_or_exit(name: str, body: bytes, *, seed: int | None, replace: bool) -> None:
    from datathor.server import library
    from datathor.server.live import SpecTooLargeError, save_named_spec
    from datathor.spec import SpecError

    try:
        entry = save_named_spec(name, body, seed=seed, replace=replace)
    except SpecTooLargeError as exc:
        show_error("The spec exceeds 1 MiB.", hint="Reduce the spec size before saving it.")
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc
    except SpecError as exc:
        show_error(f"Cannot save {name!r}.", problems=exc.problems)
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc
    except (library.ConflictError, library.MissingSpecError) as exc:
        if replace:
            show_error(f"The saved spec {name!r} changed. Check the latest entry and try again.", action="List saved specs", command=["list"])
        else:
            show_error(f"A spec named {name!r} already exists.", hint="Choose another name or add --replace to update the saved spec.")
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc
    except library.LibraryError as exc:
        show_error(str(exc))
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc

    ctx = click.get_current_context()
    out = TerminalFormatter(ctx)
    if out.branded:
        out.header(ctx.info_name)
    verb = "Saved" if entry.version == 1 else "Replaced"
    out.write(f"{verb} {click.style(entry.name, bold=True)} with seed {entry.seed}, {count_label(entry.endpoints, 'endpoint')}\n")
    out.write(command_line(["serve", "--saved", entry.name]))
    click.echo(out.getvalue())


@click.command(cls=Command, epilog='datathor save "Task board" spec.json --seed 42\ndatathor init | datathor save Demo')
@click.argument("name", callback=saved_name, help="Name in the local spec library.")
@click.argument("spec_path", type=click.Path(path_type=Path), required=False, help="JSON spec file. Use - or pipe a spec to read standard input.")
@click.option("--seed", type=int, help="New specs use 0. Replacements keep the saved seed unless you set one.")
@click.option("--replace", is_flag=True, help="Allow replacement of an existing spec with this name.")
def save(name: str, spec_path: Path | None, seed: int | None, *, replace: bool) -> None:
    """
    Save a JSON spec in the local library.

    For a sample response, use datathor infer response.json --save NAME.
    """
    from datathor.server.live import MAX_SPEC_BYTES

    if spec_path is None and sys.stdin.isatty():
        raise click.UsageError("Pass a spec file or pipe a JSON spec to datathor save.")
    try:
        if spec_path is None or spec_path == Path("-"):
            body = sys.stdin.buffer.read(MAX_SPEC_BYTES + 1)
        else:
            with spec_path.open("rb") as stream:
                body = stream.read(MAX_SPEC_BYTES + 1)
    except OSError as exc:
        show_read_error(str(spec_path or "standard input"), exc, action="Show usage", command=["save", "--help"])
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc
    save_or_exit(name, body, seed=seed, replace=replace)
