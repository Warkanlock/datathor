from __future__ import annotations

import argparse
import csv
import html
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_FILES = ("style.css", "site.js", "datathor.svg", "measurements.csv")
PAGE_LINK = re.compile(r"\]\(([\w-]+)\.md\)")


def stage_wiki(output: Path) -> None:
    """Rewrite source links for the separate GitHub wiki."""
    pages = {path.stem: path for path in (ROOT / "wiki").glob("*.md") if path.name != "README.md"}
    if not {"Home", "_Sidebar"} <= pages.keys():
        raise ValueError("the wiki needs a home page and a sidebar")
    for source in pages.values():
        content = source.read_text(encoding="utf-8")
        for target in PAGE_LINK.findall(content):
            if target not in pages:
                raise ValueError(f"{source.name} links to a missing page: {target}")
        (output / source.name).write_text(PAGE_LINK.sub(r"](\1)", content), encoding="utf-8")


def stage_site(output: Path) -> None:
    """Publish only the landing page, its assets and the downloadable example."""
    for name in PUBLIC_FILES:
        shutil.copyfile(ROOT / "site" / name, output / name)
    examples = ROOT / "examples"
    for name in ("minimal.json", "pagination-styles.json"):
        shutil.copyfile(examples / name, output / name)

    with zipfile.ZipFile(output / "retry.zip", "w") as archive:
        for path in [examples / "retry.py", examples / "connectors/ledger.json", ROOT / "LICENSE"]:
            name = str(path.relative_to(examples)) if path.is_relative_to(examples) else path.name
            archive.writestr(zipfile.ZipInfo(name), path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)

    trace = subprocess.check_output([sys.executable, str(examples / "retry.py")], text=True)
    template = (ROOT / "site/index.html").read_text(encoding="utf-8")
    with (output / "measurements.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    chart = []
    for row in rows:
        label = html.escape(row["workload"])
        low, median, high = (float(row[key]) for key in ("min_ms", "median_ms", "max_ms"))
        if not 0 <= low <= median <= high <= 100:
            raise ValueError(f"Invalid times or chart scale for {label}")
        chart.append(
            f'<div><b>{label}</b><span><meter aria-label="{label} in milliseconds" min="0" max="100" value="{median}"></meter>{median:.2f} ms</span>'
            f"<small>{low:.2f} to {high:.2f} ms</small></div>"
        )
    page = template.replace("{{EVENTS}}", json.dumps(json.loads(trace))).replace("{{MEASUREMENTS}}", "\n".join(chart))
    (output / "index.html").write_text(page, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare Pages or wiki files in a new directory.")
    parser.add_argument("target", choices=("site", "wiki"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir()
    if args.target == "site":
        stage_site(args.output)
    else:
        stage_wiki(args.output)


if __name__ == "__main__":
    main()
