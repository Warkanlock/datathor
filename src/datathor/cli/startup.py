from __future__ import annotations

import errno
import logging
from contextlib import suppress
from socket import gaierror
from typing import TYPE_CHECKING

import click
import uvicorn

from datathor.cli.errors import display_text, file_argument, show_error
from datathor.cli.output import count_label
from datathor.cli.terminal import TerminalFormatter
from datathor.server.live import LiveMock, is_loopback
from datathor.server.ui import UI_PREFIX

if TYPE_CHECKING:
    from socket import socket

    from fastapi import FastAPI

    from datathor.generate.dataset import Dataset
    from datathor.spec.models import Spec


def startup_message(ctx: click.Context, spec: Spec, dataset: Dataset, host: str, port: int, *, saved_name: str | None = None) -> str:
    name = display_text(saved_name or spec.name)
    address = f"[{host}]" if ":" in host else host
    base = f"http://{address}:{port}"
    api = base + spec.base_path
    dashboard = base + UI_PREFIX
    rows = count_label(sum(len(records) for records in dataset.rows.values()), "row")
    entities = count_label(len(spec.entities), "entity", "entities")
    formatter = TerminalFormatter(ctx)
    if not formatter.branded:
        return f"Serving {name} with seed {dataset.seed}, {rows} across {entities}\nAPI        {api}\nDashboard  {dashboard}"

    formatter.header("serve")
    signal = click.style("●", fg=(32, 133, 88) if formatter.truecolor else "green")
    status = f"{signal} Serving {click.style(name, bold=True)}"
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


def _report_bind_error(record: logging.LogRecord) -> bool:
    # Uvicorn logs the OSError and exits before the caller can catch it.
    error = record.msg
    if not isinstance(error, OSError):
        return True
    ctx = click.get_current_context(silent=True)
    if ctx is None or ctx.info_name != "serve":
        return True
    params = ctx.params
    host, port = params["host"], params["port"]
    if error.errno == errno.EADDRINUSE:
        title = f"Port {port} is already in use on {host}."
    elif error.errno in (errno.EACCES, errno.EPERM):
        title = f"Permission denied for port {port} on {host}."
    elif isinstance(error, gaierror) or error.errno == errno.EADDRNOTAVAIL:
        show_error(f"Cannot bind to host {host!r}.", hint="Check the host name or use --host 127.0.0.1 for local access.")
        return False
    else:
        return True

    args = ["serve"]
    if host != "127.0.0.1":
        args.extend(["--host", host])
    if params["saved"] is not None:
        args.extend(["--saved", params["saved"]])
    if params["seed"] is not None:
        args.extend(["--seed", str(params["seed"])])
    args.extend(["--port", "0"])
    if params["spec_path"] is not None:
        args.extend(file_argument(params["spec_path"]))
    show_error(title, action="Use a free port", command=args)
    return False


class DashboardServer(uvicorn.Server):
    async def startup(self, sockets: list[socket] | None = None) -> None:
        logger = logging.getLogger("uvicorn.error")
        logger.addFilter(_report_bind_error)
        try:
            await super().startup(sockets=sockets)
        finally:
            logger.removeFilter(_report_bind_error)
        if self.started:
            port = self.servers[0].sockets[0].getsockname()[1]
            state = self.config.app.state
            saved = getattr(state, "saved", None)
            click.echo(startup_message(click.get_current_context(), state.spec, state.dataset, self.config.host, port, saved_name=saved.name if saved else None))


def run_server(app: FastAPI, host: str, port: int) -> None:
    target = LiveMock(app) if is_loopback(host) else app
    server = DashboardServer(uvicorn.Config(target, host=host, port=port, log_level="warning"))
    with suppress(KeyboardInterrupt):
        server.run()
    if not server.started:
        raise click.exceptions.Exit(1)
