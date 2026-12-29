from __future__ import annotations

import click

from datathor.cli.commands import artifact, fixtures, scaffold, serve, validate, version

__all__ = ["app"]


@click.group(
    name="datathor",
    commands=[validate.validate, serve.serve, fixtures.generate_fixtures, artifact.import_artifact, scaffold.init, version.version],
    context_settings={"show_default": True},
    invoke_without_command=True,
    subcommand_metavar="COMMAND [ARGS]...",
)
@click.pass_context
def app(ctx: click.Context) -> None:
    """Run a local mock server from a JSON spec. Test integrations with repeatable data and errors you control."""
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit(2)
