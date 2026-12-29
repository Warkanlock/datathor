from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import load

REPO = Path(__file__).resolve().parents[1]
SPEC = REPO / "examples" / "connectors" / "ledger.json"
WIKI = REPO / "wiki"
TUTORIAL = WIKI / "Build-a-Ledger-Mock.md"
SEED = 42
FIRST_ID = "0000000000000000000000001"

# _Sidebar is navigation and README is the push procedure, so neither is a wiki page.
NOT_A_PAGE = {"_Sidebar.md", "README.md"}


@pytest.fixture(scope="module")
def client() -> TestClient:
    spec = load(SPEC)
    return TestClient(build_app(spec, generate(spec, seed=SEED)))


@pytest.fixture(scope="module")
def auth(client: TestClient) -> dict[str, str]:
    token = client.post("/connect/token", json={"grant_type": "client_credentials"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def prose() -> str:
    return TUTORIAL.read_text(encoding="utf-8")


def test_the_tutorial_quotes_the_real_row_count(prose: str):
    dataset = generate(load(SPEC), seed=SEED)
    total = sum(len(rows) for rows in dataset.rows.values())
    assert f"seed {SEED}, {total} rows across {len(dataset.rows)} entities" in prose


def test_the_tutorial_quotes_the_real_validate_line(prose: str):
    spec = load(SPEC)
    references = sum(len(entity.refs) for entity in spec.entities)
    assert f"ok: {len(spec.entities)} entities, {len(spec.endpoints)} endpoints, {references} references, 0 warnings" in prose


def test_the_first_invoice_matches_every_value_the_tutorial_prints(client: TestClient, auth: dict[str, str], prose: str):
    invoice = client.get("/api/v1/invoices", params={"page-size": 1}, headers=auth).json()["items"][0]
    assert invoice["id"] == FIRST_ID
    for key in ("id", "invoiceNumber", "status"):
        assert f'"{key}": "{invoice[key]}"' in prose, f"{key} drifted to {invoice[key]!r}"
    assert f'"amount": "{invoice["totalAmount"]["amount"]}"' in prose
    assert f'"currency": "{invoice["totalAmount"]["currency"]}"' in prose
    assert f'"lines": {len(invoice["lines"])}' in prose


def test_the_invoice_payer_reference_resolves_as_documented(client: TestClient, auth: dict[str, str], prose: str) -> None:
    invoice = client.get("/api/v1/invoices", params={"page-size": 1}, headers=auth).json()["items"][0]
    parents = client.get("/api/v1/payer-entities", params={"page-size": 100}, headers=auth).json()["items"]
    assert any(row["id"] == invoice["payerEntityId"] for row in parents)
    assert "# true" in prose.splitlines()


def test_the_first_line_matches_every_value_the_tutorial_prints(client: TestClient, auth: dict[str, str], prose: str):
    line = client.get(f"/api/v1/invoices/{FIRST_ID}/lines", params={"page-size": 2}, headers=auth).json()["items"][0]
    for key in ("quantity", "unitPrice", "totalAmount"):
        assert f'"{key}": "{line[key]}"' in prose, f"{key} drifted to {line[key]!r}"


def test_the_filter_counts_the_tutorial_prints_are_real(client: TestClient, auth: dict[str, str], prose: str):
    everything = client.get("/api/v1/invoices", params={"page-size": 200}, headers=auth).json()["items"]
    narrowed = client.get("/api/v1/invoices", params={"page-size": 200, "updatedDate": "2024-01-01T00:00:00Z"}, headers=auth).json()["items"]
    # The point of the example is that the comparison narrows. Equal counts would prove nothing.
    assert 0 < len(narrowed) < len(everything)
    printed = [int(found) for found in re.findall(r"^# (\d+)$", prose, re.MULTILINE)]
    assert len(everything) in printed, f"the total drifted to {len(everything)}"
    assert len(narrowed) in printed, f"the narrowed count drifted to {len(narrowed)}"


def test_an_id_field_renders_as_an_id_and_never_as_a_word(client: TestClient, auth: dict[str, str]):
    # A plain string field can generate a word where a reference needs a UUID or a 25-digit ID.
    invoice = client.get("/api/v1/invoices", params={"page-size": 1}, headers=auth).json()["items"][0]
    line = client.get(f"/api/v1/invoices/{FIRST_ID}/lines", params={"page-size": 1}, headers=auth).json()["items"][0]
    shapes = (
        re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
        re.compile(r"^\d{25}$"),
    )
    for holder, key in ((invoice, "payeeId"), (invoice, "apAccountId"), (line, "taxCodeId"), (line, "expenseAccountId")):
        value = holder[key]
        assert value is None or any(shape.match(value) for shape in shapes), f"{key} is {value!r}, which does not read as an id"


def test_an_unknown_parent_gives_404_as_the_tutorial_claims(client: TestClient, auth: dict[str, str]):
    assert client.get("/api/v1/invoices/nope-9999/lines", headers=auth).status_code == 404


def test_an_invented_token_is_refused_as_the_tutorial_claims(client: TestClient):
    assert client.get("/api/v1/invoices", headers={"Authorization": "Bearer made-up"}).status_code == 401


def test_the_handshake_states_the_expiry_the_tutorial_prints(client: TestClient, prose: str):
    body = client.post("/connect/token", json={}).json()
    assert f'"expires_in": {body["expires_in"]}' in prose
    assert body["token_type"] == "Bearer"


def test_the_tutorial_links_only_wiki_pages_that_exist(prose: str):
    for target in re.findall(r"\]\((?!https?:)([A-Za-z0-9-]+)\.md\)", prose):
        assert (WIKI / f"{target}.md").is_file(), f"the tutorial links [{target}], which is not a wiki page"


def test_every_wiki_link_resolves_to_a_page():
    for page in sorted(WIKI.glob("*.md")):
        body = page.read_text(encoding="utf-8")
        for target in re.findall(r"\]\((?!https?:)([A-Za-z0-9-]+)\.md\)", body):
            assert (WIKI / f"{target}.md").is_file(), f"{page.name} links [{target}], which is not a wiki page"


def test_every_wiki_page_is_reachable_from_the_sidebar_or_home():
    navigation = (WIKI / "_Sidebar.md").read_text(encoding="utf-8") + (WIKI / "Home.md").read_text(encoding="utf-8")
    linked = set(re.findall(r"\]\((?!https?:)([A-Za-z0-9-]+)\.md\)", navigation))
    for page in sorted(WIKI.glob("*.md")):
        if page.name in NOT_A_PAGE or page.stem == "Home":
            continue
        assert page.stem in linked, f"{page.name} is not linked from the sidebar or Home, so nobody finds it"


def test_every_page_name_reads_as_a_task_or_a_technical_name():
    """
    ASD-STE100 asks for active voice and one meaning for one word.

    So a page name is a command the reader can act on, unless the subject has a settled
    technical name. STE allows Technical Names, and `Pagination` is one: renaming it to
    `Serve pages` obeyed the letter of the active-voice rule and made the page harder to
    find, which is the opposite of the point.

    What stays banned: an abbreviation, because a reader has to expand it; a gerund, because
    it names an activity instead of an action; and a vague noun, because it says nothing.

    `spec` is not on that list. STE also asks for one term for one idea across a repository,
    and this one names the module `datathor.spec`, the model `Spec` and the file `spec.json`.
    Writing `Specification` on the page alone would break the stronger rule.
    """
    abbreviations = {"auth", "ci", "docs", "config", "repo", "env"}
    vague = {"notes", "misc", "other", "reference", "info", "stuff", "plane"}
    technical_names = {"pagination"}

    for page in sorted(WIKI.glob("*.md")):
        if page.name in NOT_A_PAGE or page.stem == "Home":
            continue
        words = [word.lower() for word in page.stem.split("-")]
        assert not abbreviations.intersection(words), f"{page.name} carries an abbreviation: {sorted(abbreviations.intersection(words))}"
        assert not vague.intersection(words), f"{page.name} carries a vague noun: {sorted(vague.intersection(words))}"
        assert not any(word.endswith("ing") for word in words), f"{page.name} uses a gerund; write the imperative"
        # A single-word name has to be a technical name, or it is naming a subsystem.
        if len(words) == 1:
            assert words[0] in technical_names, f"{page.name} is one noun and not a known technical name; write a task"


def test_no_prose_or_test_references_a_path_that_moved():
    dead = ("examples/importer", 'examples" / "importer', "importer/entities.json")
    searched = [*REPO.glob("*.md"), *(REPO / "wiki").glob("*.md"), *(REPO / "tests").rglob("*.py"), *(REPO / "docs").rglob("*.md"), *(REPO / "examples").rglob("*.md")]
    for path in searched:
        # This file holds the dead paths as literals, and CHANGELOG records shipped
        # releases, where an old path is the truth.
        if path.name in {Path(__file__).name, "CHANGELOG.md"}:
            continue
        body = path.read_text(encoding="utf-8")
        for needle in dead:
            assert needle not in body, f"{path.relative_to(REPO)} still references {needle!r}"


def test_every_example_spec_the_prose_names_exists():
    for path in [*REPO.glob("*.md"), *(REPO / "wiki").glob("*.md"), *(REPO / "docs").rglob("*.md"), *(REPO / "examples").rglob("*.md")]:
        # CHANGELOG entries describe past releases, so they name paths as they were then.
        if path.name == "CHANGELOG.md":
            continue
        body = path.read_text(encoding="utf-8")
        for named in set(re.findall(r"examples/[A-Za-z0-9_/-]+\.json", body)):
            assert (REPO / named).is_file(), f"{path.relative_to(REPO)} names {named}, which does not exist"


def test_every_page_heading_matches_its_name():
    for page in sorted(WIKI.glob("*.md")):
        if page.name in NOT_A_PAGE:
            continue
        heading = page.read_text(encoding="utf-8").splitlines()[0]
        assert heading.startswith("# "), f"{page.name} does not open with a level-one heading"
        # Home is the landing page and carries the product name, not a task.
        if page.stem == "Home":
            continue
        words = {word.lower().rstrip(",") for word in heading.removeprefix("# ").split()}
        first = page.stem.split("-")[0].lower()
        assert first in words, f"{page.name} has heading {heading!r}, which does not start from the page name"


def test_the_spec_page_documents_every_key_of_every_shape():
    """
    A reader who meets an undocumented key has to read the models to use the format.

    The page carried 58 of 67 keys, and the nine it missed were reachable only from the
    Pagination and Authenticate-a-Client pages. That is fine as depth and wrong as a reference:
    somebody writing a spec should not have to guess which page holds `page_base`.
    """
    from datathor.spec import models

    page = (WIKI / "Write-a-Spec.md").read_text(encoding="utf-8")
    shapes = (
        models.Spec,
        models.Entity,
        models.Endpoint,
        models.Envelope,
        models.Pagination,
        models.Auth,
        models.ScalarField,
        models.EnumField,
        models.DecimalField,
        models.IntegerRangeField,
        models.RefField,
        models.EmbedField,
        models.ListField,
        models.ObjectField,
    )
    missing = [f"{shape.__name__}.{name}" for shape in shapes for name in shape.model_fields if name != "kind" and name not in page]
    assert not missing, f"Write-a-Spec.md documents no {missing}"


def test_the_spec_page_states_the_real_defaults():
    from datathor.spec import models

    page = (WIKI / "Write-a-Spec.md").read_text(encoding="utf-8")
    # A wrong default is worse than none: a reader trusts it and omits the key.
    for shape, key, default in (
        (models.Pagination, "default_size", "100"),
        (models.Pagination, "max_size", "1000"),
        (models.Pagination, "page_base", "1"),
        (models.Auth, "expires_in", "1800"),
        (models.Auth, "unauthorized_status", "401"),
        (models.Entity, "count", "10"),
    ):
        assert str(shape.model_fields[key].default) == default, f"{shape.__name__}.{key} default moved to {shape.model_fields[key].default}"
        assert f"`{default}`" in page, f"the page does not state {default} for {key}"


def test_the_spec_page_shows_a_complete_spec_that_loads():
    from datathor.spec import loads

    page = (WIKI / "Write-a-Spec.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```json\n(\{.*?\n\})\n```", page, re.DOTALL)
    whole = [block for block in blocks if '"entities"' in block and '"endpoints"' in block]
    assert whole, "the page shows no complete spec"

    # The headline example has to serve. It once elided entities and endpoints as `...`, so a
    # reader never saw a spec they could paste and run.
    spec = loads(whole[0])
    assert "..." not in whole[0], "the whole-shape example elides a section"
    assert spec.warnings == (), spec.warnings
    assert len(spec.entities) >= 3
    assert any(endpoint.from_embed for endpoint in spec.endpoints), "the example shows no sub-collection"
