from __future__ import annotations

import click

from datathor.cli.commands import artifact, fixtures, infer, save, saved, scaffold, serve, validate, version
from datathor.cli.help import Group

__all__ = ["app"]


@click.group(
    name="datathor",
    cls=Group,
    commands=[serve.serve, saved.list_specs, scaffold.init, infer.infer, save.save, artifact.import_artifact, validate.validate, fixtures.generate_fixtures, version.version],
    context_settings={"show_default": True},
    invoke_without_command=True,
    subcommand_metavar="COMMAND [ARGS]...",
)
@click.pass_context
def app(ctx: click.Context) -> None:
    """Run a local mock API from JSON. Choose when requests fail."""
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit(2)
