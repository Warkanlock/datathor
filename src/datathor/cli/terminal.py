from __future__ import annotations

import os
import shutil
import sys

import click

from datathor import __version__

ORANGE = (246, 107, 56)
INK = (24, 24, 24)


class TerminalFormatter(click.HelpFormatter):
    def __init__(self, ctx: click.Context, *, err: bool = False) -> None:
        columns = ctx.terminal_width or shutil.get_terminal_size().columns
        super().__init__(width=min(columns, ctx.max_content_width or 88))
        stream = sys.stderr if err else sys.stdout
        terminal = ctx.color if ctx.color is not None else stream.isatty()
        self.color = terminal and not os.getenv("NO_COLOR") and os.getenv("TERM") != "dumb"
        self.branded = self.color and (stream.encoding or "").lower() == "utf-8"
        self.truecolor = os.getenv("COLORTERM", "").lower() in {"truecolor", "24bit"}
        self.accent = ORANGE if self.truecolor else 202

    def header(self, command: str | None) -> None:
        brand = click.style("datathor", bold=True)
        name = brand
        if command:
            name += click.style(" / ", dim=True) + click.style(command, bold=True)
        version = f"v{__version__}"
        mark = click.style(" ϟ ", bg=self.accent, fg=INK if self.truecolor else "black", bold=True) + " "
        gap = self.width - len(click.unstyle(mark + name)) - len(version)
        if not self.branded or gap < 2:
            self.write_text(f"{name}  {version}")
            return
        self.write(mark + name + " " * gap + click.style(version, dim=True) + "\n")
        tab = len(click.unstyle(mark + brand))
        self.write(click.style("━" * tab, fg=self.accent) + click.style("─" * (self.width - tab), dim=True) + "\n")

    def heading(self, label: str) -> str:
        return click.style(label.upper(), fg=self.accent, bold=True)

    def getvalue(self) -> str:
        value = super().getvalue()
        return value if self.color else click.unstyle(value)
