from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
from html import unescape

import pytest
from markdown_it import MarkdownIt

from tools.qa.publish_docs import ROOT, guide_sources


def snippets() -> dict[str, list[tuple[str, str]]]:
    pages = {}
    for filename in ("site/index.html", "site/walkthrough.html"):
        source = (ROOT / filename).read_text(encoding="utf-8")
        blocks = re.findall(r"<pre\b[^>]*>\s*<code>(.*?)</code>\s*</pre>", source, re.DOTALL)
        pages[filename] = [("bash", unescape(block)) for block in blocks]
    markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
    for name, source in guide_sources().items():
        if name != "_Sidebar":
            pages[f"wiki/{name}.md"] = [(token.info, token.content) for token in markdown.parse(source) if token.type == "fence"]
    return pages


PAGES = snippets()


def check(command: list[str], source: str, origin: str) -> None:
    program = shutil.which(command[0])
    assert program, f"Install {command[0]} to check {origin}"
    result = subprocess.run([program, *command[1:]], input=source, capture_output=True, text=True, check=False)  # noqa: S603
    assert result.returncode == 0, f"{origin}\n{result.stdout}{result.stderr}"


def unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj = dict(pairs)
    assert len(obj) == len(pairs), f"Duplicate JSON key in {pairs}"
    return obj


def test_quickstart_adds_a_single_rate_limit() -> None:
    command = shlex.split(PAGES["site/walkthrough.html"][2][1].replace("\\\n", ""))
    data = command[command.index("-d") + 1]
    assert json.loads(data, object_pairs_hook=unique_keys) == {"path": "/tasks", "status": 429, "retry_after": 1, "times": 1}


@pytest.mark.parametrize("page", PAGES)
def test_snippets(page: str) -> None:
    if page == "site/index.html":
        assert PAGES[page] == [("bash", "uvx datathor serve spec.json"), ("bash", "uvx datathor serve catalog.json"), ("bash", "uvx datathor serve")]
    if page == "site/walkthrough.html":
        assert len(PAGES[page]) == 3, "Check all three quickstart commands."
    for number, (language, source) in enumerate(PAGES[page], 1):
        origin = f"{page} block {number}"
        if language == "bash":
            check(["bash", "-n"], source, origin)
        elif language == "python":
            # The task sync excerpt reads variables from the linked Python file.
            options = ["--extend-ignore", "F821"] if page == "wiki/Test-a-Task-Sync.md" else []
            check(["ruff", "check", "--stdin-filename", "tests/test_snippet.py", *options, "-"], source, origin)
        elif language == "json":
            json.dumps(json.loads(source, object_pairs_hook=unique_keys), allow_nan=False)


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="Pages requires ShellCheck")
@pytest.mark.parametrize("page", PAGES)
def test_shellcheck(page: str) -> None:
    # Commands on the same page can share variables across code blocks.
    commands = [source for language, source in PAGES[page] if language == "bash"]
    if commands:
        check(["shellcheck", "--shell=bash", "-"], "\n".join(commands), page)
