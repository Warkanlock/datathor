from __future__ import annotations

import csv
import hashlib
import json
import re
import zipfile
from html import unescape
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient
from markdown_it import MarkdownIt

from datathor.cli import app
from datathor.generate import generate
from datathor.server import build_app
from datathor.server.faults import FaultMode
from datathor.spec import loads
from datathor.spec.infer import infer_spec
from datathor.spec.models import PaginationStyle
from datathor.spec.starter import starter_spec
from tools.qa.publish_docs import ROOT, playground_data, stage_site, stage_wiki


def test_pages_stages_only_the_public_assets_and_the_real_example(tmp_path: Path) -> None:
    stage_site(tmp_path)
    assert {path.name for path in tmp_path.iterdir()} == {
        "index.html",
        "walkthrough.html",
        "style.css",
        "tester.css",
        "privacy.html",
        "404.html",
        "assets-license.txt",
        "icons.svg",
        "geist.woff2",
        "geist-mono.woff2",
        "datathor.svg",
        "datathor.png",
        "tasks.py",
        "task-0001.png",
        "task-0002.png",
        "task-0003.png",
        "site.js",
        "playground-data.js",
        "playground.js",
        "common.js",
        "guides.css",
        "guides.js",
        "examples.js",
        "spec-lint.js",
        "response-spec.js",
        "response-builder.js",
        "guides",
        "minimal.json",
        "catalog.json",
        "shipments.json",
        "measurements.csv",
        "pagination-styles.json",
        "retry.zip",
    }
    assert (tmp_path / "minimal.json").read_bytes() == (ROOT / "examples/minimal.json").read_bytes()
    for filename in ("index.html", "walkthrough.html"):
        page = (tmp_path / filename).read_text(encoding="utf-8")
        assert "{{" not in page
        for target in re.findall(r'(?:src|href)="\./([^"]+)"', page):
            url = urlsplit(target)
            path = tmp_path / url.path
            assert path.is_file(), target
            if url.fragment:
                assert f'id="{url.fragment}"' in path.read_text(encoding="utf-8")
        for fragment in re.findall(r'href="#([^"]+)"', page):
            assert page.count(f'id="{fragment}"') == 1
        assets = ["style.css", "tester.css", "site.js"]
        if filename == "index.html":
            assets.extend(["spec-lint.js", "response-spec.js", "response-builder.js"])
        else:
            assets.extend(["playground-data.js", "playground.js", "tasks.py", "task-0001.png", "task-0002.png", "task-0003.png"])
        for asset in assets:
            version = hashlib.sha256((tmp_path / asset).read_bytes()).hexdigest()[:12]
            assert f'{asset}?v={version}"' in page


def test_landing_shares_consistent_metadata_and_preview(tmp_path: Path) -> None:
    stage_site(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    meta = dict(re.findall(r'<meta (?:name|property)="([^"]+)" content="([^"]+)">', html))
    assert meta["description"] == meta["og:description"] == meta["twitter:description"]
    assert meta["og:title"] == meta["twitter:title"] == re.search(r"<title>([^<]+)</title>", html)[1]
    assert meta["og:image:alt"] == meta["twitter:image:alt"]
    assert meta["twitter:card"] == "summary_large_image"
    image = (tmp_path / "datathor.png").read_bytes()
    assert image == (ROOT / "site/datathor.png").read_bytes()
    assert image.startswith(b"\x89PNG\r\n\x1a\n")
    assert (int.from_bytes(image[16:20]), int.from_bytes(image[20:24])) == (1200, 630)
    version = hashlib.sha256(image).hexdigest()[:12]
    assert meta["og:image"] == meta["twitter:image"] == f"https://blog.ignaciobrasca.com/datathor/datathor.png?v={version}"


def test_landing_lists_every_pagination_and_fault_mode(tmp_path: Path) -> None:
    stage_site(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert set(re.findall(r'<li data-mode="([^"]+)">', html)) == set(FaultMode)
    modes = html.split('aria-label="Pagination modes">')[1].split("</ul>")[0]
    labels = {style: style.replace("_", " ").capitalize() for style in PaginationStyle}
    labels.update({PaginationStyle.PAGE: "Page number", PaginationStyle.LAST_ITEM_ID: "Last item ID", PaginationStyle.NEXT_URL: "Next URL"})
    assert re.findall(r"<li>([^<]+)</li>", modes) == list(labels.values())
    footer = html.split("<footer", 1)[1].split("</footer>", 1)[0]
    assert 'href="https://github.com/Warkanlock/datathor"' in footer
    assert 'href="https://github.com/Warkanlock"' not in footer
    assert all(term not in html for term in ("--seed", "127.0.0.1", "task-0001", "client-code", "measurements.csv"))


def test_landing_example_models_delivery_before_access(tmp_path: Path) -> None:
    stage_site(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    sample = json.loads(unescape(re.search(r'<textarea id="sample-response"[^>]*>(.*?)</textarea>', html, re.DOTALL)[1]))
    assert "task" not in html.lower()
    assert sample[0]["deliveredAt"]
    assert sample[1]["deliveredAt"] is None
    spec, warnings = infer_spec(sample, path="/shipments")
    assert not warnings
    assert spec == json.loads((tmp_path / "shipments.json").read_text(encoding="utf-8"))
    assert spec["entities"][0]["fields"]["deliveredAt"] == {"type": "iso_datetime", "nullable": True}


def test_landing_fallback_serves_records(tmp_path: Path) -> None:
    stage_site(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'href="./shipments.json" download' in html
    spec = loads((tmp_path / "shipments.json").read_text(encoding="utf-8"))
    assert not spec.warnings
    with TestClient(build_app(spec, generate(spec, seed=0))) as client:
        items = client.get("/shipments").raise_for_status().json()
    assert len(items) == 10
    assert {row["deliveredAt"] is None for row in items} == {True, False}


def test_walkthrough_contains_the_runnable_example(tmp_path: Path) -> None:
    stage_site(tmp_path)
    with zipfile.ZipFile(tmp_path / "retry.zip") as archive:
        assert set(archive.namelist()) == {"retry.py", "connectors/tracker.json", "LICENSE"}
        for name in ("retry.py", "connectors/tracker.json"):
            assert archive.read(name) == (ROOT / "examples" / name).read_bytes()


def test_shipment_replay_retries_the_second_page(tmp_path: Path) -> None:
    stage_site(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    scenarios = json.loads(unescape(re.search(r"data-scenarios='([^']+)'", html)[1]))
    assert {status: [(event["status"], event["rows"]) for event in trace] for status, trace in scenarios.items()} == {
        "200": [(200, 10), (200, 10), (200, 5)],
        "429": [(200, 10), (429, 0), (200, 10), (200, 5)],
        "503": [(200, 10), (503, 0), (200, 10), (200, 5)],
    }


def test_playground_data_is_current() -> None:
    assert (ROOT / "site/playground-data.js").read_bytes() == playground_data(), "Run uv run --locked python tools/qa/publish_docs.py playground site/playground-data.js"


def test_playground_pages_match_the_starter_api(tmp_path: Path) -> None:
    stage_site(tmp_path)
    script = (tmp_path / "playground-data.js").read_text(encoding="utf-8")
    samples = json.loads(script.removeprefix("window.datathorPages = ").removesuffix(";\n"))
    fields = {"tasks": ("taskId", "projectId", "priority"), "projects": ("id", "region", "status")}
    assert samples.keys() == fields.keys()
    spec = loads(CliRunner().invoke(app, ["init", "--name", "demo"]).stdout)
    with TestClient(build_app(spec, generate(spec, seed=42))) as client:
        token = client.post("/oauth/token", json={"grant_type": "client_credentials"}).raise_for_status().json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        for collection, columns in fields.items():
            pages = samples[collection]
            assert len(pages) == (67 if collection == "tasks" else 9)
            params = {"page-size": "3"}
            for index, page in enumerate(pages, start=1):
                body = client.get(f"/api/v1/{collection}", params=params).raise_for_status().json()
                body["items"] = [{key: row[key] for key in columns} for row in body["items"]]
                assert page == body
                cursor = body["pageInfo"]["nextPageCursor"]
                assert (cursor is None) == (index == len(pages))
                params["page-cursor"] = cursor

    projects = [project["id"] for page in samples["projects"] for project in page["items"]]
    tasks = [task for page in samples["tasks"] for task in page["items"]]
    assert len(set(projects)) == len(projects) == 25
    assert len({task["taskId"] for task in tasks}) == len(tasks) == 200
    assert {task["projectId"] for task in tasks} <= set(projects)

    html = (tmp_path / "walkthrough.html").read_text(encoding="utf-8")
    fallback = re.findall(r'<tbody data-collection="([^"]+)">(.*?)</tbody>', html, re.DOTALL)
    assert sorted(name for name, _ in fallback) == sorted(fields)
    for collection, table in fallback:
        rows = [re.findall(r"<td>(.*?)</td>", row, re.DOTALL) for row in re.findall(r"<tr>(.*?)</tr>", table, re.DOTALL)]
        assert len(rows) == 3
        assert rows == [[str(item[key]) for key in fields[collection]] for item in samples[collection][0]["items"]]


def test_the_chart_matches_the_measured_times_and_scale(tmp_path: Path) -> None:
    stage_site(tmp_path)
    html = (tmp_path / "walkthrough.html").read_text(encoding="utf-8")
    with (tmp_path / "measurements.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    meters = re.findall(r'<meter [^>]*max="([\d.]+)" value="([\d.]+)"', html)
    assert len(meters) == len(rows) == 5
    assert len({scale for scale, _ in meters}) == 1
    assert float(meters[0][0]) >= max(float(row["max_ms"]) for row in rows)
    assert [float(value) for _, value in meters] == [float(row["median_ms"]) for row in rows]
    for row in rows:
        assert row["workload"] in html
        assert f'{row["median_ms"]} ms' in html
        assert f'{row["min_ms"]} to {row["max_ms"]} ms' in html


def test_wiki_stages_navigation_and_resolves_every_page(tmp_path: Path) -> None:
    stage_wiki(tmp_path)
    assert not (tmp_path / "README.md").exists()
    assert (tmp_path / "_Sidebar.md").is_file()
    for page in tmp_path.glob("*.md"):
        content = page.read_text(encoding="utf-8")
        for target in re.findall(r"\]\((?!https?:)([^)]+)\)", content):
            assert (tmp_path / f"{target}.md").exists(), (page, target)


def test_wiki_sync_replaces_managed_pages_and_preserves_other_files(tmp_path: Path) -> None:
    stage_wiki(tmp_path)
    expected = {page.name: page.read_bytes() for page in tmp_path.iterdir()}
    (tmp_path / "Pagination.md").rename(tmp_path / "Old-name.md")
    (tmp_path / "_Sidebar.md").write_text("old navigation")
    (tmp_path / "Notes.md").write_text("unrelated page")
    expected["Notes.md"] = b"unrelated page"

    for _ in range(2):
        stage_wiki(tmp_path, prune=True)
        assert {page.name: page.read_bytes() for page in tmp_path.iterdir()} == expected


def test_wiki_sync_refuses_to_write_through_a_link(tmp_path: Path) -> None:
    notes = tmp_path / "Notes.md"
    notes.write_text("unrelated page")
    (tmp_path / "Home.md").symlink_to(notes)
    with pytest.raises(ValueError, match="symbolic link"):
        stage_wiki(tmp_path, prune=True)
    assert notes.read_text() == "unrelated page"


def test_public_guides_have_working_navigation_and_no_unlisted_files(tmp_path: Path) -> None:
    stage_site(tmp_path)
    pages = tmp_path / "guides"
    expected = {p.with_suffix(".html").name for p in (ROOT / "wiki").glob("*.md") if p.stem not in {"_Sidebar", "Home", "README"}}
    expected.add("index.html")
    assert {page.name for page in pages.iterdir()} == expected
    for page in pages.iterdir():
        body = page.read_text(encoding="utf-8")
        assert body.count("<h1>") == 1
        assert ' style="' not in body
        assert body.count('aria-current="page"') == 1
        assert f'href="{page.name}" aria-current="page"' in body
        for target in re.findall(r'(?:src|href)="(?!https?:|#)([^"]+)"', body):
            assert (pages / urlsplit(target).path).is_file(), (page.name, target)
        for fragment in re.findall(r'href="#([^"]+)"', body):
            assert body.count(f'id="{fragment}"') == 1, (page.name, fragment)
        for asset in ("style.css", "guides.css", "common.js", "guides.js", "spec-lint.js", "examples.js"):
            version = hashlib.sha256((tmp_path / asset).read_bytes()).hexdigest()[:12]
            assert f'{asset}?v={version}"' in body
    home = (pages / "index.html").read_text(encoding="utf-8")
    assert "<table>" in home
    assert 'href="Pagination.html"' in home.split("<article")[1]
    assert 'href="./guides/index.html"' in (tmp_path / "index.html").read_text(encoding="utf-8")


def test_walkthrough_highlights_without_changing_the_commands(tmp_path: Path) -> None:
    stage_site(tmp_path)
    template = (ROOT / "site/walkthrough.html").read_text(encoding="utf-8")
    body = (tmp_path / "walkthrough.html").read_text(encoding="utf-8")
    commands = re.findall(r"<pre[^>]*><code>(.*?)</code></pre>", template, re.DOTALL)
    rendered = re.findall(r'<pre[^>]*><code class="language-bash">(.*?)</code></pre>', body, re.DOTALL)
    assert len(commands) == len(rendered) == 3
    for original, block in zip(commands, rendered, strict=True):
        assert 'class="nb"' in block
        assert 'class="na"' in block
        assert unescape(re.sub("<[^>]*>", "", block)) == unescape(original)
    assert 'class="nt"' in rendered[2]


def test_public_pages_do_not_link_to_a_visitors_local_server(tmp_path: Path) -> None:
    stage_site(tmp_path)
    for page in tmp_path.rglob("*.html"):
        for link in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', page.read_text(encoding="utf-8")):
            assert urlsplit(link).hostname not in {"localhost", "127.0.0.1", "::1"}, (page.name, link)


def test_the_dashboard_matches_the_downloaded_client(tmp_path: Path) -> None:
    stage_site(tmp_path)
    body = (tmp_path / "walkthrough.html").read_text(encoding="utf-8")
    client = (tmp_path / "tasks.py").read_bytes()
    assert client == (ROOT / "site/tasks.py").read_bytes()
    highlighted = re.search(r'<code class="language-python">(.*?)</code>', body, re.DOTALL)[1]
    assert unescape(re.sub(r"<[^>]+>", "", highlighted)) == client.decode().removesuffix("\n")
    assert 'class="kn"' in highlighted

    labels = re.findall(r'<input type="radio" name="task".*?<b>(.*?)</b><span>(.*?)</span><small>Priority (\d+)</small>', body)
    spec = loads(json.dumps(starter_spec()))
    rows = generate(spec, seed=42).of("task")[:3]
    assert labels == [(row["taskId"], row["projectId"], str(row["priority"])) for row in rows]
    for row in rows:
        task = row["taskId"]
        assert f'alt="Datathor returned {task} from {row["projectId"]} with priority {row["priority"]} and status {row["status"]}."' in body
        image = (tmp_path / f"{task}.png").read_bytes()
        assert image.startswith(b"\x89PNG\r\n\x1a\n")
        assert (int.from_bytes(image[16:20]), int.from_bytes(image[20:24])) == (960, 555)


def test_readme_links_and_images_resolve_outside_github() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    html = MarkdownIt().render(readme)
    for target in re.findall(r'(?:href|src)="([^"]+)"', html):
        assert urlsplit(target).hostname, target


def test_public_install_commands_use_pypi(tmp_path: Path) -> None:
    from datathor import __version__ as version

    stage_site(tmp_path)
    project = "https://pypi.org/project/datathor/"
    launch = "uvx datathor serve --seed 42"
    install = "uv tool install datathor"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"]({project})" in readme
    assert [line for line in readme.splitlines() if line.startswith(("uvx ", "uv tool install "))] == [
        launch,
        'uvx datathor infer response.json --path /devices --save "Device inventory" --seed 42',
        'uvx datathor serve --saved "Device inventory"',
        install,
    ]
    walkthrough = (tmp_path / "walkthrough.html").read_text(encoding="utf-8")
    assert f'href="https://github.com/Warkanlock/datathor/releases/tag/v{version}"' in walkthrough
    for page in ("index.html", "guides/index.html", "guides/Install-and-Run.html"):
        html = (tmp_path / page).read_text(encoding="utf-8")
        assert f'href="{project}"' in html
        snippets = re.findall(r'<code class="language-bash">(.*?)</code>', html, re.DOTALL)
        assert '<span class="nb">uvx</span>' in snippets[0]
        commands = [unescape(re.sub(r"<[^>]+>", "", snippet)) for snippet in snippets]
        if page == "index.html":
            assert commands == ["uvx datathor serve"]
            assert 'href="https://github.com/Warkanlock/datathor/releases"' in html
            continue
        assert f'href="https://github.com/Warkanlock/datathor/releases/tag/v{version}"' in html
        assert commands[0] == launch
        if page == "guides/Install-and-Run.html":
            assert f"<code>uvx datathor=={version} serve --seed 42</code>" in html
        assert [line for command in commands for line in command.splitlines() if line.startswith("uv tool install ")] == [install]


def test_published_cursor_example_retries_page_two_and_matches_the_fixture(tmp_path: Path) -> None:
    stage_site(tmp_path)
    html = (tmp_path / "guides/Pagination.html").read_text(encoding="utf-8")
    commands = unescape(re.sub(r"</?span[^>]*>|<wbr>", "", html))
    commands = re.sub(r"\\\n\s*", "", commands)
    assert "datathor serve pagination-styles.json --seed 42 --port 9998" in commands
    assert re.search(r"datathor generate pagination-styles\.json --seed 42 --out \S+", commands)
    fault = json.loads(re.search(r"-d '([^']+)'", commands.split('id="retry-page-two"')[1])[1])

    path = tmp_path / "pagination-styles.json"
    spec = loads(path.read_text(encoding="utf-8"))
    events = []
    params = {"limit": "10"}
    with TestClient(build_app(spec, generate(spec, seed=42))) as client:
        assert client.post("/_datathor/api/faults", json=fault).status_code == 201
        client.headers["Authorization"] = "Bearer demo"
        for page, size in enumerate((10, 10, 10, 10, 7), start=1):
            response = client.get("/v2/events/cursor", params=params)
            if page == 2:
                assert response.status_code == 429
                assert response.headers["Retry-After"] == "1"
                response = client.get("/v2/events/cursor", params=params)
            body = response.raise_for_status().json()
            assert len(body["items"]) == size
            events.extend(body["items"])
            params["cursor"] = body["pageInfo"]["nextPageCursor"]
        assert params["cursor"] is None

    fixture = tmp_path / "fixtures"
    result = CliRunner().invoke(app, ["generate", str(path), "--seed", "42", "--out", str(fixture)])
    assert result.exit_code == 0, result.output
    assert events == json.loads((fixture / "event.json").read_text(encoding="utf-8"))


def test_search_links_to_real_sections(tmp_path: Path) -> None:
    stage_site(tmp_path)
    pages = tmp_path / "guides"
    home = (pages / "index.html").read_text(encoding="utf-8")
    index = json.loads(unescape(re.search(r"data-index='([^']+)'", home)[1]))
    assert {filename for filename, _, _ in index} == {path.name for path in pages.iterdir()}
    for filename, _, sections in index:
        body = (pages / filename).read_text(encoding="utf-8")
        assert sections[0][0] == ""
        for anchor, title, _ in sections[1:]:
            assert title
            assert body.count(f'id="{anchor}"') == 1


def test_highlighted_examples_match_markdown_and_keep_html_inert(tmp_path: Path) -> None:
    from tools.qa.publish_docs import render_code

    stage_site(tmp_path)
    for page in (tmp_path / "guides").iterdir():
        source = ROOT / "wiki" / ("Home.md" if page.name == "index.html" else f"{page.stem}.md")
        examples = re.findall(r"```\w+\n(.*?)\n```", source.read_text(encoding="utf-8"), re.DOTALL)
        blocks = re.findall(r"<pre[^>]*><code[^>]*>(.*?)</code></pre>", page.read_text(encoding="utf-8"), re.DOTALL)
        assert [unescape(re.sub("<[^>]*>", "", block)) for block in blocks] == examples, page
    assert "<img" not in render_code('{"title":"<img src=x>"}', "json", "Home")


def test_quickstart_response_matches_the_downloadable_spec(tmp_path: Path) -> None:
    stage_site(tmp_path)
    body = (tmp_path / "guides/index.html").read_text(encoding="utf-8")
    assert body.count('data-kind="spec"') == 1
    blocks = re.findall(r'<code class="language-json">(.*?)</code>', body, re.DOTALL)
    source, response = [unescape(re.sub("<[^>]*>", "", block)) for block in blocks]
    spec = loads(source)
    assert not spec.warnings
    with TestClient(build_app(spec, generate(spec, seed=42))) as client:
        assert client.get("/devices").raise_for_status().json() == json.loads(response)
