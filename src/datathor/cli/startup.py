from __future__ import annotations

from contextlib import suppress
from typing import TYPE_CHECKING

import click
import uvicorn

from datathor.cli.output import count_label
from datathor.cli.terminal import TerminalFormatter
from datathor.server.ui import UI_PREFIX

if TYPE_CHECKING:
    from socket import socket

    from fastapi import FastAPI

    from datathor.generate.dataset import Dataset
    from datathor.spec.models import Spec


def startup_message(ctx: click.Context, spec: Spec, dataset: Dataset, host: str, port: int) -> str:
    address = f"[{host}]" if ":" in host else host
    base = f"http://{address}:{port}"
    api = base + spec.base_path
    dashboard = base + UI_PREFIX
    rows = count_label(sum(len(records) for records in dataset.rows.values()), "row")
    entities = count_label(len(spec.entities), "entity", "entities")
    formatter = TerminalFormatter(ctx)
    if not formatter.branded:
        return f"Serving {spec.name} with seed {dataset.seed}, {rows} across {entities}\nAPI        {api}\nDashboard  {dashboard}"

    formatter.header("serve")
    signal = click.style("●", fg=(32, 133, 88) if formatter.truecolor else "green")
    status = f"{signal} Serving {click.style(spec.name, bold=True)}"
    separator = click.style(" · ", dim=True)
    details = separator.join((f"Seed {dataset.seed}", rows, entities))
    summary = status + separator + details
    if len(click.unstyle(summary)) <= formatter.width:
        formatter.write_text(summary)
    else:
        formatter.write_text(status)
        with formatter.indentation():
            formatter.write_text(details)

    formatter.write_paragraph()
    links = (("Dashboard", dashboard), ("API base", api))
    column = max(len(label) for label, _ in links) + 2
    stacked = column + max(len(api), len(dashboard)) > formatter.width
    for label, url in links:
        gap = "\n  " if stacked else " " * (column - len(label))
        formatter.write(formatter.heading(label) + gap + click.style(url, underline=True) + "\n")
    formatter.write_paragraph()
    formatter.write(click.style("Ctrl+C", bold=True) + click.style(" to stop", dim=True))
    return formatter.getvalue()


class DashboardServer(uvicorn.Server):
    async def startup(self, sockets: list[socket] | None = None) -> None:
        await super().startup(sockets=sockets)
        if self.started:
            port = self.servers[0].sockets[0].getsockname()[1]
            state = self.config.app.state
            click.echo(startup_message(click.get_current_context(), state.spec, state.dataset, self.config.host, port))


def run_server(app: FastAPI, host: str, port: int) -> None:
    server = DashboardServer(uvicorn.Config(app, host=host, port=port, log_level="warning"))
    with suppress(KeyboardInterrupt):
        server.run()
    if not server.started:
        raise click.exceptions.Exit(1)
