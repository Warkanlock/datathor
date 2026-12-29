from __future__ import annotations

from typing import TYPE_CHECKING

import click

from datathor.cli.terminal import TerminalFormatter

if TYPE_CHECKING:
    from collections.abc import Iterable

STACK_WIDTH = 64


class HelpFormatter(TerminalFormatter):
    def write_heading(self, heading: str) -> None:
        self.write(self.heading(heading) + "\n")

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
