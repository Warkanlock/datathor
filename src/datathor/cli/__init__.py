from __future__ import annotations

import typer

from datathor.cli.commands import artifact, fixtures, scaffold, serve, validate, version

app = typer.Typer(
    name="datathor",
    help="Define a mock API in JSON, generate seeded data and test how your client handles pagination and retries.",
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
