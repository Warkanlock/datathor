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
    assert len(rows) == 5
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
