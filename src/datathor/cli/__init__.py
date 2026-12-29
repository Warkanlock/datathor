from __future__ import annotations

import typer

from datathor.cli.commands import artifact, fixtures, scaffold, serve, validate, version

app = typer.Typer(
    name="datathor",
    help="Run a local mock server from a JSON spec. Test integrations with repeatable data and errors you control.",
    no_args_is_help=True,
    add_completion=False,
)

app.command()(validate.validate)
app.command()(serve.serve)
app.command("generate")(fixtures.generate_fixtures)
# "import" is a Python keyword, so the module and the function carry another name.
app.command("import")(artifact.import_artifact)
app.command("init")(scaffold.init)
app.command()(version.version)

__all__ = ["app"]
