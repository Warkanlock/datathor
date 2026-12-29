from __future__ import annotations

import csv
import json
import re
import zipfile
from pathlib import Path

from tools.qa.publish_docs import ROOT, stage_site, stage_wiki


def test_pages_stages_only_the_public_assets_and_the_real_example(tmp_path: Path) -> None:
    stage_site(tmp_path)
    assert {path.name for path in tmp_path.iterdir()} == {
        "index.html",
        "style.css",
        "datathor.svg",
        "site.js",
        "common.js",
        "guides.css",
        "guides",
        "minimal.json",
        "measurements.csv",
        "pagination-styles.json",
        "retry.zip",
    }
    assert (tmp_path / "minimal.json").read_bytes() == (ROOT / "examples/minimal.json").read_bytes()
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    for target in re.findall(r'(?:src|href)="\./([^"]+)"', html):
        assert (tmp_path / target).is_file()
    for fragment in re.findall(r'href="#([^"]+)"', html):
        assert f'id="{fragment}"' in html


def test_replay_contains_the_runnable_example_and_its_actual_trace(tmp_path: Path) -> None:
    stage_site(tmp_path)
    with zipfile.ZipFile(tmp_path / "retry.zip") as archive:
        assert set(archive.namelist()) == {"retry.py", "connectors/ledger.json", "LICENSE"}
        for name in ("retry.py", "connectors/ledger.json"):
            assert archive.read(name) == (ROOT / "examples" / name).read_bytes()
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    events = json.loads(re.search(r"data-events='([^']+)'", html)[1])
    assert [(event["status"], event["rows"]) for event in events] == [(200, 10), (429, 0), (200, 10), (200, 4)]


def test_the_chart_matches_the_measured_times_and_scale(tmp_path: Path) -> None:
    stage_site(tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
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
            assert (pages / target.split("#")[0]).is_file(), (page.name, target)
    home = (pages / "index.html").read_text(encoding="utf-8")
    assert "<table>" in home
    assert 'href="Pagination.html"' in home.split("<article")[1]
    assert 'href="./guides/index.html"' in (tmp_path / "index.html").read_text(encoding="utf-8")


def test_public_install_commands_use_the_release_wheel(tmp_path: Path) -> None:
    from datathor import __version__ as version

    stage_site(tmp_path)
    wheel = f"https://github.com/Warkanlock/datathor/releases/download/v{version}/datathor-{version}-py3-none-any.whl"
    for page in ("index.html", "guides/index.html", "guides/Install-and-Run.html"):
        html = (tmp_path / page).read_text(encoding="utf-8")
        assert re.findall(r"uv tool install ([^\s<]+)", html) == [wheel]
    home = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert f"uv run --with {wheel} python retry.py" in home
