from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.table import Table

from datathor.cli.output import EXIT_BAD_INPUT, err, load_or_exit, out


def generate_fixtures(
    spec_path: Annotated[Path, typer.Argument(help="Path to the spec file.")],
    out_dir: Annotated[Path, typer.Option("--out", help="Directory to write one JSON file per entity.")] = Path("fixtures"),
    seed: Annotated[int, typer.Option(help="Seed for the generated data.")] = 0,
) -> None:
    """Write the generated rows as static files, for a repository that commits fixtures."""
    from datathor.generate import generate

    spec = load_or_exit(spec_path)
    targets = {entity.name: out_dir / f"{entity.name}.json" for entity in spec.entities}
    for target in targets.values():
        if target.is_symlink():
            err.print(f"Cannot write a fixture through the symbolic link {target}", markup=False)
            raise typer.Exit(EXIT_BAD_INPUT)
    dataset = generate(spec, seed=seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    table = Table("entity", "rows", "file")
    for name, target in targets.items():
        rows = dataset.of(name)
        target.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        table.add_row(name, str(len(rows)), str(target))
    out.print(table)
