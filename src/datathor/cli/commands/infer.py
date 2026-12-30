from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from datathor.cli.commands.save import save_or_exit, saved_name
from datathor.cli.errors import display_text, file_argument, show_error, show_read_error
from datathor.cli.help import Command
from datathor.cli.output import EXIT_BAD_INPUT, count_label, write_json


def _retry(source: Path) -> list[str]:
    ctx = click.get_current_context()
    args = ["infer"]
    for option in ctx.command.params:
        if isinstance(option, click.Option) and ctx.get_parameter_source(option.name) == click.core.ParameterSource.COMMANDLINE:
            args.append(option.opts[0])
            if not option.is_flag:
                args.append(str(ctx.params[option.name]))
    return [*args, *file_argument(source)]


@click.command(
    "infer",
    cls=Command,
    epilog='datathor infer response.json --path /devices --save "Device inventory"\ndatathor infer response.json --path /tasks --out spec.json\ndatathor infer - --collection data.items',
)
@click.argument("response", type=click.Path(path_type=Path), required=False, help="JSON response file. Use - or pipe a response to read standard input.")
@click.option("--path", default="/records", help="GET path for the mock collection.")
@click.option("--count", type=click.IntRange(1, 1000), default=10, help="Records to generate.")
@click.option("--collection", metavar="KEY", help="Read an array at a dotted path such as data.items.")
@click.option("--whole", is_flag=True, help="Treat the whole object as one record.")
@click.option("--out", "out_path", type=click.Path(path_type=Path), help="Write the spec to a file instead of standard output.")
@click.option("--save", "name", metavar="NAME", callback=saved_name, help="Save the inferred spec in the local library instead of printing JSON.")
@click.option("--seed", type=int, help="Seed for --save. New specs use 0. Replacements keep the saved seed unless you set one.")
@click.option("--replace", is_flag=True, help="Allow --save to replace an existing spec with this name.")
def infer(response: Path | None, path: str, count: int, collection: str | None, whole: bool, out_path: Path | None, name: str | None, seed: int | None, *, replace: bool) -> None:
    """
    Create a mock spec from a sample JSON response.

    Pass an object, an array or a response that contains an array.
    Datathor infers the fields and routes. It writes warnings to standard error.
    """
    from datathor.spec.sample import infer_response

    if name is not None and out_path is not None:
        raise click.UsageError("Choose either --save NAME or --out FILE.")
    if name is None and (seed is not None or replace):
        raise click.UsageError("Use --seed and --replace only with --save NAME.")
    if whole and collection is not None:
        raise click.UsageError("Choose either --whole or --collection.")
    if collection == "":
        raise click.UsageError("Give --collection a field name or use --whole.")
    if response is None and sys.stdin.isatty():
        raise click.UsageError("Pass a response file or pipe JSON to datathor infer.")

    source = None if response == Path("-") else response
    label = str(source) if source else "standard input"
    try:
        spec, warnings = infer_response(source or sys.stdin.buffer, path=path, count=count, collection="" if whole else collection)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        command = _retry(source) if source else ["infer", "--help"]
        show_read_error(label, exc, action="Retry" if source else "Show usage", command=command)
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc
    except ValueError as exc:
        show_error(f"Cannot infer a spec from {label}.", hint=str(exc), action="Show usage", command=["infer", "--help"])
        raise click.exceptions.Exit(EXIT_BAD_INPUT) from exc

    text = json.dumps(spec, indent=2) + "\n"
    if name is not None:
        save_or_exit(name, text.encode("utf-8"), seed=seed, replace=replace)
    else:
        summary = f"{count_label(len(spec['entities']), 'entity', 'entities')}, {count_label(len(spec['endpoints']), 'endpoint')}"
        # A shell can redirect the sample file to standard input (descriptor 0).
        write_json(text, out_path, summary, source=source or 0)
    for warning in warnings:
        click.echo(f"warning: {display_text(warning)}", err=True)
