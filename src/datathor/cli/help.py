from __future__ import annotations

import os
import shutil
import sys
from typing import TYPE_CHECKING

import click

from datathor import __version__

if TYPE_CHECKING:
    from collections.abc import Iterable

ORANGE = (246, 107, 56)
INK = (24, 24, 24)
STACK_WIDTH = 64


class HelpFormatter(click.HelpFormatter):
    def __init__(self, ctx: click.Context) -> None:
        columns = ctx.terminal_width or shutil.get_terminal_size().columns
        super().__init__(width=min(columns, ctx.max_content_width or 88))
        terminal = ctx.color if ctx.color is not None else sys.stdout.isatty()
        self.color = terminal and not os.getenv("NO_COLOR") and os.getenv("TERM") != "dumb"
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
        if not self.color or (sys.stdout.encoding or "").lower() != "utf-8" or gap < 2:
            self.write_text(f"{name}  {version}")
            return
        self.write(mark + name + " " * gap + click.style(version, dim=True) + "\n")
        tab = len(click.unstyle(mark + brand))
        self.write(click.style("━" * tab, fg=self.accent) + click.style("─" * (self.width - tab), dim=True) + "\n")

    def write_heading(self, heading: str) -> None:
        self.write(click.style(heading.upper(), fg=self.accent, bold=True) + "\n")

    def write_dl(self, rows: Iterable[tuple[str, str]], col_max: int = 30, col_spacing: int = 2) -> None:
        entries: list[tuple[str, str]] = []
        for key, description in rows:
            label, space, kind = key.partition(" ")
            term = click.style(label, bold=True) + (click.style(space + kind, dim=True) if kind else "")
            text, marker, value = description.partition("  [default: ")
            default = click.style(marker + value, dim=True) if marker else ""
            if self.width >= STACK_WIDTH:
                entries.append((term, text + default))
            else:
                self.write_text(term + default)
                with self.indentation():
                    self.write_text(text)
        if entries:
            super().write_dl(entries, col_max, col_spacing)

    def getvalue(self) -> str:
        value = super().getvalue()
        return value if self.color else click.unstyle(value)


class Command(click.Command):
    def get_help(self, ctx: click.Context) -> str:
        formatter = HelpFormatter(ctx)
        formatter.header(ctx.info_name if ctx.parent else None)
        if self.help:
            formatter.write_text(self.help)
        with formatter.section("Usage"):
            formatter.write_text(" ".join([ctx.command_path, *self.collect_usage_pieces(ctx)]))
        self.format_arguments(ctx, formatter)
        self.format_options(ctx, formatter)
        if self.epilog:
            examples = self.epilog.splitlines()
            with formatter.section("Examples" if len(examples) > 1 else "Example"):
                for example in examples:
                    formatter.write_text(example)
        return formatter.getvalue().rstrip()


class Group(click.Group, Command):
    def format_options(self, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        with formatter.section("Quickstart"):
            formatter.write_text("uvx datathor serve --seed 42")
        with formatter.section("Commands"):
            formatter.write_dl((name, cmd.get_short_help_str(limit=len(cmd.help or ""))) for name, cmd in self.commands.items() if not cmd.hidden)
        click.Command.format_options(self, ctx, formatter)
