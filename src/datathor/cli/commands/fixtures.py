from __future__ import annotations

import json
from pathlib import Path

import click

from datathor.cli.help import Command
from datathor.cli.output import checked_outputs, load_or_exit


@click.command("generate", cls=Command, epilog="datathor generate spec.json --seed 42")
@click.argument("spec_path", type=click.Path(path_type=Path), help="Path to the JSON spec.")
@click.option("--out", "out_dir", type=click.Path(path_type=Path), default=Path("fixtures"), help="Fixture directory.")
@click.option("--seed", default=0, help="Seed for generated records.")
def generate_fixtures(spec_path: Path, out_dir: Path, seed: int) -> None:
    """Save one JSON fixture per entity."""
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
