from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from datathor.cli.output import checked_outputs, load_or_exit


def generate_fixtures(
    spec_path: Annotated[Path, typer.Argument(help="Path to the JSON spec.")],
    out_dir: Annotated[Path, typer.Option("--out", help="Directory for the fixture files.")] = Path("fixtures"),
    seed: Annotated[int, typer.Option(help="Reuse the seed with the same spec and package versions to generate the same rows.")] = 0,
) -> None:
    """Save the generated rows as JSON fixtures, one file per entity."""
    spec = load_or_exit(spec_path)

    from rich.console import Console
    from rich.table import Table

    from datathor.generate import generate

    targets = {entity.name: out_dir / f"{entity.name}.json" for entity in spec.entities}
    with checked_outputs(targets.values(), source=spec_path):
        dataset = generate(spec, seed=seed)
        out_dir.mkdir(parents=True, exist_ok=True)

        table = Table("entity", "rows", "file")
        for name, target in targets.items():
            rows = dataset.of(name)
            target.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
            table.add_row(name, str(len(rows)), str(target))
    Console().print(table)
