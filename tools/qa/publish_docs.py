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
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WALKTHROUGH_FILES = ("tasks.py", "task-0001.png", "task-0002.png", "task-0003.png")
DASHBOARD_FILES = ("spec-lint.js", "response-spec.js", "response-builder.js")
PUBLIC_FILES = (
    *DASHBOARD_FILES,
    "style.css",
    "common.js",
    "guides.css",
    "guides.js",
    "examples.js",
    "site.js",
    "playground-data.js",
    "playground.js",
    "datathor.svg",
    "datathor.png",
    *WALKTHROUGH_FILES,
    "measurements.csv",
    "tester.css",
    "geist.woff2",
    "geist-mono.woff2",
    "icons.svg",
    "assets-license.txt",
    "404.html",
    "privacy.html",
)
WIKI_MARKER = "<!-- Generated from the datathor wiki directory. Edit the source on main. -->\n"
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


def stage_wiki(output: Path, *, prune: bool = False) -> None:
    """Rewrite source links for the separate GitHub wiki."""
    pages = guide_sources()
    for name, content in pages.items():
        target = output / f"{name}.md"
        if target.is_symlink():
            raise ValueError(f"Cannot publish a guide through a symbolic link: {target.name}")
        rendered = PAGE_LINK.sub(r"](\1)", content)
        target.write_text(WIKI_MARKER + "\n" + rendered, encoding="utf-8")

    if prune:
        for page in output.glob("*.md"):
            if page.stem in pages or page.is_symlink() or not page.is_file():
                continue
            with page.open("rb") as stream:
                managed = stream.readline() == WIKI_MARKER.encode()
            if managed:
                page.unlink()


def asset_path(name: str) -> Path:
    folder = "src/datathor/server/ui/static" if name in DASHBOARD_FILES else "site"
    return ROOT / folder / name


def asset_version(name: str) -> str:
    return hashlib.sha256(asset_path(name).read_bytes()).hexdigest()[:12]


def icon(name: str) -> str:
    return f'<svg class="icon" aria-hidden="true"><use href="../icons.svg#{name}"></use></svg>'


def highlight_code(source: str, language: str) -> str:
    from pygments import format as format_tokens
    from pygments import lex
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import get_lexer_by_name
    from pygments.token import Name, String, Text

    def tokens() -> Iterator[tuple[object, str]]:
        for kind, value in lex(source, get_lexer_by_name(language, stripnl=False)):
            # Bash treats external commands, flags and URLs as plain words.
            if language == "bash" and kind is Text:
                if value in {"uv", "uvx", "datathor", "curl", "jq", "python"}:
                    kind = Name.Builtin
                elif re.fullmatch(r"--?[a-zA-Z][\w-]*", value):
                    kind = Name.Attribute
                elif value.startswith(("http://", "https://")) or value.endswith((".json", ".py")):
                    kind = String
            if language == "bash" and kind is String.Single and value.startswith("'{\"") and value.endswith("}'"):
                yield kind, "'"
                yield from lex(value[1:-1], get_lexer_by_name("json", ensurenl=False))
                yield kind, "'"
            else:
                yield kind, value

    return format_tokens(tokens(), HtmlFormatter(nowrap=True)).removesuffix("\n")


def command_lines(code: str) -> str:
    return "\n".join(f'<span class="cmd-line">{line}</span>' for line in code.split("\n"))


def highlight_commands(template: str) -> str:
    def block(match: re.Match[str]) -> str:
        code = highlight_code(html.unescape(match[2]), "bash")
        # Let a long URL wrap at path boundaries without adding characters to the shell command.
        code = re.sub(r"(?<=[\w.])/(?=[\w.-])|,(?=</span>)", r"\g<0><wbr>", code)
        return f'{match[1]}<code class="language-bash">{command_lines(code)}</code></pre>'

    source = (ROOT / "site/tasks.py").read_text(encoding="utf-8")
    highlighted = highlight_code(source, "python")
    client = command_lines(re.sub(r'(?<=\w)/(?=\w)|(?<=</span>)(?=<span class="s2">)', r"\g<0><wbr>", highlighted))
    template = re.sub(r"<!-- client:start -->.*?<!-- client:end -->", lambda _: f'<code class="language-python">{client}</code>', template, flags=re.DOTALL)
    return re.sub(r"(<pre\b[^>]*>)<code>(.*?)</code></pre>", block, template, flags=re.DOTALL)


def render_code(source: str, language: str, page: str) -> str:
    from datathor.spec import loads

    label = {"bash": "Terminal", "python": "Python", "json": "JSON", "text": "Output"}[language]
    symbol = "brackets-curly" if language == "json" else "terminal"
    kind = language
    if language == "json":
        sample = json.loads(source)
        if isinstance(sample, dict) and isinstance(sample.get("entities"), list) and "name" in sample:
            spec = loads(source)
            if spec.warnings:
                raise ValueError(f"{page}: {spec.warnings}")
            label = {"Home": "devices.json", "Import-an-Artifact": "catalog.json"}.get(page, "spec.json")
            kind = "spec"

    code = highlight_code(source, language)
    return (
        f'<figure class="snippet" data-kind="{kind}"><figcaption>'
        f'<span class="file">{icon(symbol)}{label}</span>'
        '<span class="actions"></span></figcaption>'
        f'<pre tabindex="0"><code class="language-{language}">{code}</code></pre></figure>\n'
    )


def render_article(source: str, name: str) -> tuple[str, str, list[list[str]]]:
    from markdown_it import MarkdownIt

    markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = markdown.parse(source)
    toc = []
    sections: list[list[str]] = []
    anchors: set[str] = set()
    for i, token in enumerate(tokens):
        if token.type == "fence":
            token.type = "html_block"
            token.content = render_code(token.content, token.info or "text", name)
        elif token.type == "heading_open":
            title = tokens[i + 1].content.replace("`", "")
            anchor = ""
            if token.tag != "h1":
                slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "section"
                anchor = slug
                suffix = 1
                while anchor in anchors:
                    suffix += 1
                    anchor = f"{slug}-{suffix}"
                anchors.add(anchor)
                token.attrSet("id", anchor)
                if token.tag == "h2":
                    toc.append(f'<a href="#{anchor}">{html.escape(title)}</a>')
            sections.append([anchor, title, ""])
        elif token.type == "inline" and sections:
            sections[-1][2] += " " + token.content
    # Keep the searchable terms, without copying the article or code into every page.
    for section in sections:
        section[2] = " ".join(sorted(set(re.findall(r"[\w.-]{3,}", section[2].lower()))))
    return markdown.renderer.render(tokens, markdown.options, {}), "".join(toc), sections


GUIDE_ICONS = {
    "Home": "lightning",
    "Install-and-Run": "terminal-window",
    "Compare-Examples": "cube",
    "Build-a-Tracker-Mock": "git-branch",
    "Write-a-Spec": "brackets-curly",
    "Pagination": "list",
    "Authenticate-a-Client": "key",
    "Import-an-Artifact": "download-simple",
    "Point-a-Connector-at-the-Mock": "shuffle",
    "Control-the-Mock": "sliders-horizontal",
    "Make-the-API-Fail": "warning",
    "Test-a-Task-Sync": "arrow-clockwise",
    "Test-a-Client": "check",
    "Change-datathor": "git-branch",
    "Measure-Performance": "gauge",
}


def guide_navigation(sidebar: str, filenames: dict[str, str]) -> tuple[str, dict[str, tuple[str, str]]]:
    links = []
    pages = {}
    group = ""
    for line in sidebar.splitlines():
        if line.startswith("**"):
            group = line.strip("*")
            links.append(f"<strong>{html.escape(group)}</strong>")
        elif match := re.fullmatch(r"- \[(.+?)\]\(([\w-]+)\.md\)", line):
            label, name = match.groups()
            pages[name] = (html.escape(group), html.escape(label))
            links.append(f'<a href="{filenames[name]}">{icon(GUIDE_ICONS.get(name, "book-open"))}{html.escape(label)}</a>')
        elif match := re.fullmatch(r"- \[(.+?)\]\((https://[^)]+)\)", line):
            label, url = match.groups()
            links.append(f'<a href="{html.escape(url)}">{icon("arrow-up-right")}{html.escape(label)}</a>')
        elif line:
            raise ValueError(f"Unexpected sidebar item: {line}")
    if pages.keys() != filenames.keys():
        raise ValueError("Each guide needs a sidebar link.")
    return "".join(links), pages


def stage_guides(output: Path) -> None:
    from datathor import __version__

    output.mkdir()
    pages = guide_sources()
    sidebar = pages.pop("_Sidebar")
    filenames = {name: "index.html" if name == "Home" else f"{name}.html" for name in pages}
    navigation, labels = guide_navigation(sidebar, filenames)
    template = (ROOT / "site/guide.html").read_text(encoding="utf-8")
    for asset in ("style.css", "guides.css", "common.js", "guides.js", "spec-lint.js", "examples.js"):
        template = template.replace(f'../{asset}"', f'../{asset}?v={asset_version(asset)}"')

    articles = {}
    search = []
    for name, (_, label) in labels.items():
        source = PAGE_LINK.sub(lambda match: f"]({filenames[match[1]]})", pages[name])
        article, toc, sections = render_article(source, name)
        articles[name] = (article, toc, sections[0][1])
        search.append([filenames[name], html.unescape(label), sections])

    icons = f"../icons.svg?v={asset_version('icons.svg')}#"
    ordered = list(labels)
    for i, name in enumerate(ordered):
        filename = filenames[name]
        link = f'href="{filename}"'
        article, toc, title = articles[name]
        neighbors = []
        for direction, index in (("Previous", i - 1), ("Next", i + 1)):
            if 0 <= index < len(ordered):
                other = ordered[index]
                neighbors.append(f'<a class="{direction.lower()}" href="{filenames[other]}"><small>{direction}</small>{labels[other][1]}{icon("arrow-right")}</a>')
        page = template.format(
            title=html.escape(title),
            version=__version__,
            navigation=navigation.replace(link, f'{link} aria-current="page"'),
            group=labels[name][0],
            label=labels[name][1],
            article=article,
            toc=toc,
            neighbors="".join(neighbors),
            source=f"{name}.md",
            search=json_attribute(search),
        )
        (output / filename).write_text(page.replace("../icons.svg#", icons), encoding="utf-8")


def playground_data() -> bytes:
    """Build the public three-row pages with the same cursors as the starter API."""
    from datathor.generate import generate
    from datathor.server.pagination import HTTP_OK, build_page
    from datathor.spec import loads
    from datathor.spec.starter import starter_spec

    spec = loads(json.dumps(starter_spec()))
    page_size = 3
    fields = {"task": ("taskId", "projectId", "priority"), "project": ("id", "region", "status")}
    samples: dict[str, list[dict[str, object]]] = {"tasks": [], "projects": []}
    dataset = generate(spec, seed=42)
    for route in spec.endpoints:
        if route.single:
            continue
        pages = samples[route.path.lstrip("/")]
        rows = dataset.of(route.entity)
        params = {"page-size": str(page_size)}
        for _ in range(0, len(rows), page_size):
            page, status = build_page(route, rows, params, spec.base_path + route.path, base_path=spec.base_path, id_field=spec.entity(route.entity).id_field)
            if status != HTTP_OK or not isinstance(page, dict):
                raise ValueError(f"Cannot build the playground page for {route.path}")
            page["items"] = [{key: row[key] for key in fields[route.entity]} for row in page["items"]]
            pages.append(page)
            cursor = page["pageInfo"]["nextPageCursor"]
            if cursor is None:
                break
            params["page-cursor"] = cursor
    payload = json.dumps(samples, separators=(",", ":"))
    return f"window.datathorPages = {payload};\n".encode()


def json_attribute(value: object) -> str:
    """Encode JSON for a single quoted HTML attribute."""
    return html.escape(json.dumps(value, separators=(",", ":")), quote=False).replace("'", "&#39;")


def stage_catalog(output: Path) -> None:
    """Use the completed spec from the import guide for the fallback download."""
    from markdown_it import MarkdownIt

    source = (ROOT / "wiki/Import-an-Artifact.md").read_text(encoding="utf-8")
    examples = (json.loads(token.content) for token in MarkdownIt().parse(source) if token.type == "fence" and token.info == "json")
    (document,) = [example for example in examples if isinstance(example, dict) and example.get("name") == "catalog"]
    catalog = json.dumps(document, indent=2) + "\n"
    (output / "catalog.json").write_text(catalog, encoding="utf-8")


def stage_shipments(output: Path) -> tuple[str, dict[int, list[dict[str, int]]]]:
    """Generate the sample mock, then add page numbers for the hero replay."""
    from fastapi.testclient import TestClient

    from datathor.generate import generate
    from datathor.server import build_app
    from datathor.spec import loads
    from datathor.spec.infer import infer_spec

    sample = """[
  {
    "id": 1,
    "deliveredAt":
      "2026-05-18T14:30:00Z"
  },
  {
    "id": 2,
    "deliveredAt": null
  }
]"""
    mock, _ = infer_spec(json.loads(sample), path="/shipments")
    (output / "shipments.json").write_text(json.dumps(mock, indent=2) + "\n", encoding="utf-8")
    mock["entities"][0]["count"] = 25
    mock["endpoints"][0]["pagination"] = {"style": "page", "param": "page", "page_base": 1, "default_size": 10}
    spec = loads(json.dumps(mock))
    dataset = generate(spec, seed=0)
    scenarios = {}
    with TestClient(build_app(spec, dataset)) as client:
        for status in (200, 429, 503):
            if status != 200:
                fault = {"path": "/shipments", "after": 1, "status": status, "times": 1, "retry_after": 0}
                client.post("/_datathor/api/faults", json=fault).raise_for_status()
            trace = []
            received = []
            for page in (1, 2, 3):
                response = client.get("/shipments", params={"page": page})
                if page == 2 and status != 200:
                    if response.status_code != status:
                        raise ValueError(f"Expected HTTP {status} on page two")
                    trace.append({"status": status, "rows": 0})
                    response = client.get("/shipments", params={"page": page})
                rows = response.raise_for_status().json()
                received.extend(rows)
                trace.append({"status": response.status_code, "rows": len(rows)})
            if received != dataset.of("shipments"):
                raise ValueError("Shipment replay lost or reordered records")
            scenarios[status] = trace
    return sample, scenarios


def stage_site(output: Path) -> None:
    """Build the guide, its assets and the downloadable example."""
    from datathor import __version__

    stage_guides(output / "guides")
    for name in PUBLIC_FILES:
        shutil.copyfile(asset_path(name), output / name)
    examples = ROOT / "examples"
    for name in ("minimal.json", "pagination-styles.json"):
        shutil.copyfile(examples / name, output / name)

    with zipfile.ZipFile(output / "retry.zip", "w") as archive:
        for path in [examples / "retry.py", examples / "connectors/tracker.json", ROOT / "LICENSE"]:
            name = str(path.relative_to(examples)) if path.is_relative_to(examples) else path.name
            archive.writestr(zipfile.ZipInfo(name), path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)

    sample, scenarios = stage_shipments(output)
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
    stage_catalog(output)
    replacements = {
        "{{LINT_VERSION}}": asset_version("spec-lint.js"),
        "{{INFER_VERSION}}": asset_version("response-spec.js"),
        "{{BUILDER_VERSION}}": asset_version("response-builder.js"),
        "{{VERSION}}": __version__,
        "{{STYLE_VERSION}}": asset_version("style.css"),
        "{{TESTER_VERSION}}": asset_version("tester.css"),
        "{{SCRIPT_VERSION}}": asset_version("site.js"),
        "{{PLAYGROUND_VERSION}}": asset_version("playground.js"),
        "{{PAGES_VERSION}}": asset_version("playground-data.js"),
        "{{IMAGE_VERSION}}": asset_version("datathor.png"),
        "{{SHIPMENTS}}": html.escape(sample, quote=False),
        "{{SCENARIOS}}": json_attribute(scenarios),
        "{{MEASUREMENTS}}": "\n".join(chart),
    }
    for filename in ("index.html", "walkthrough.html"):
        page = highlight_commands((ROOT / "site" / filename).read_text(encoding="utf-8"))
        for token, value in replacements.items():
            page = page.replace(token, value)
        for name in WALKTHROUGH_FILES:
            page = page.replace(f'./{name}"', f'./{name}?v={asset_version(name)}"')
        (output / filename).write_text(page, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a Pages or wiki directory, or write the playground data file.")
    parser.add_argument("target", choices=("site", "wiki", "sync-wiki", "playground"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.target == "playground":
        args.output.write_bytes(playground_data())
        return
    if args.target == "sync-wiki":
        if not (args.output / ".git").is_dir():
            parser.error("sync-wiki needs a Git checkout of the wiki.")
        stage_wiki(args.output, prune=True)
        return
    args.output.mkdir()
    if args.target == "site":
        stage_site(args.output)
    else:
        stage_wiki(args.output)


if __name__ == "__main__":
    main()
