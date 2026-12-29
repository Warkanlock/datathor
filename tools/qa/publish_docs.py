from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import re
import shutil
import zipfile
from pathlib import Path
from runpy import run_path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC_FILES = (
    "style.css",
    "common.js",
    "guides.css",
    "site.js",
    "datathor.svg",
    "datathor.png",
    "measurements.csv",
    "tester.css",
    "geist.woff2",
    "geist-mono.woff2",
    "icons.svg",
    "assets-license.txt",
    "404.html",
    "privacy.html",
)
PAGE_LINK = re.compile(r"\]\(([\w-]+)\.md\)")


def guide_sources() -> dict[str, str]:
    """Only publish pages listed in the sidebar."""
    root = ROOT / "wiki"
    sidebar = (root / "_Sidebar.md").read_text(encoding="utf-8")
    names = set(PAGE_LINK.findall(sidebar))
    if "Home" not in names or names & {"README", "_Sidebar"}:
        raise ValueError("the sidebar must list Home and public guides only")
    pages = {name: (root / f"{name}.md").read_text(encoding="utf-8") for name in sorted(names)}
    for name, content in pages.items():
        if missing := set(PAGE_LINK.findall(content)) - names:
            raise ValueError(f"{name} links to unlisted guides: {sorted(missing)}")
    return {"_Sidebar": sidebar, **pages}


def stage_wiki(output: Path) -> None:
    """Rewrite source links for the separate GitHub wiki."""
    for name, content in guide_sources().items():
        (output / f"{name}.md").write_text(PAGE_LINK.sub(r"](\1)", content), encoding="utf-8")


def stage_guides(output: Path) -> None:
    from markdown_it import MarkdownIt

    output.mkdir()
    pages = guide_sources()
    filenames = {name: "index.html" if name == "Home" else f"{name}.html" for name in pages}
    markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
    template = (ROOT / "site/guide.html").read_text(encoding="utf-8")

    def render(source: str) -> str:
        return markdown.render(PAGE_LINK.sub(lambda match: f"]({filenames[match[1]]})", source))

    navigation = render(pages.pop("_Sidebar"))
    for name, source in pages.items():
        filename = filenames[name]
        link = f'href="{filename}"'
        page = template.format(
            title=html.escape(source.splitlines()[0].removeprefix("# ")),
            navigation=navigation.replace(link, f'{link} aria-current="page"'),
            article=render(source),
            source=f"{name}.md",
        )
        (output / filename).write_text(page, encoding="utf-8")


def starter_samples() -> dict[str, dict[int, list[dict[str, object]]]]:
    """Preview three rows per collection and seed from the starter API."""
    from datathor.generate import generate
    from datathor.spec import loads
    from datathor.spec.starter import starter_spec

    spec = loads(json.dumps(starter_spec()))
    fields = {"task": ("taskId", "projectId", "priority"), "project": ("id", "region", "status")}
    routes = {route.path.lstrip("/"): route.entity for route in spec.endpoints if not route.single}
    samples: dict[str, dict[int, list[dict[str, object]]]] = {route: {} for route in routes}
    for seed in (42, 17, 89):
        dataset = generate(spec, seed=seed)
        for route, entity in routes.items():
            columns = fields[entity]
            samples[route][seed] = [{key: row[key] for key in columns} for row in dataset.of(entity)[:3]]
    return samples


def json_attribute(value: object) -> str:
    """Encode JSON for a single quoted HTML attribute."""
    return html.escape(json.dumps(value, separators=(",", ":")), quote=False).replace("'", "&#39;")


def stage_site(output: Path) -> None:
    """Build the guide, its assets and the downloadable example."""
    stage_guides(output / "guides")
    for name in PUBLIC_FILES:
        shutil.copyfile(ROOT / "site" / name, output / name)
    examples = ROOT / "examples"
    for name in ("minimal.json", "pagination-styles.json"):
        shutil.copyfile(examples / name, output / name)

    with zipfile.ZipFile(output / "retry.zip", "w") as archive:
        for path in [examples / "retry.py", examples / "connectors/tracker.json", ROOT / "LICENSE"]:
            name = str(path.relative_to(examples)) if path.is_relative_to(examples) else path.name
            archive.writestr(zipfile.ZipInfo(name), path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)

    replay = run_path(str(examples / "retry.py"))["replay"]
    scenarios = {200: replay(None), 429: replay(), 503: replay(503)}
    template = (ROOT / "site/index.html").read_text(encoding="utf-8")
    with (output / "measurements.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    scale = max(float(row["max_ms"]) for row in rows) or 1.0
    chart = []
    for row in rows:
        label = html.escape(row["workload"])
        low, median, high = (float(row[key]) for key in ("min_ms", "median_ms", "max_ms"))
        if not 0 <= low <= median <= high or not math.isfinite(high):
            raise ValueError(f"Invalid times for {label}")
        chart.append(
            f'<div><b>{label}</b><span><meter aria-label="{label} in milliseconds" min="0" max="{scale}" value="{median}"></meter>{median:.2f} ms</span>'
            f"<small>{low:.2f} to {high:.2f} ms</small></div>"
        )
    samples = starter_samples()
    preview = "".join("<tr>" + "".join(f"<td>{html.escape(str(value))}</td>" for value in record.values()) + "</tr>" for record in samples["tasks"][42])

    def asset_version(name: str) -> str:
        return hashlib.sha256((output / name).read_bytes()).hexdigest()[:12]

    page = (
        template.replace("{{STYLE_VERSION}}", asset_version("style.css"))
        .replace("{{TESTER_VERSION}}", asset_version("tester.css"))
        .replace("{{SCRIPT_VERSION}}", asset_version("site.js"))
        .replace("{{IMAGE_VERSION}}", asset_version("datathor.png"))
        .replace("{{EVENTS}}", json_attribute(scenarios[429]))
        .replace("{{SCENARIOS}}", json_attribute(scenarios))
        .replace("{{SAMPLES}}", json_attribute(samples))
        .replace("{{SAMPLE_ROWS}}", preview)
        .replace("{{MEASUREMENTS}}", "\n".join(chart))
    )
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
