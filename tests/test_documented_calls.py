from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.server import build_app
from datathor.server.faults import FaultStore
from datathor.spec import load

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = REPO / "examples"

DOCUMENTED = (
    ("wiki/Point-a-Connector-at-the-Mock.md", "examples/connectors/cards.json"),
    ("wiki/Build-a-Ledger-Mock.md", "examples/connectors/ledger.json"),
    ("README.md", "examples/minimal.json"),
    ("wiki/Install-and-Run.md", "examples/minimal.json"),
)

CURL_PATH = re.compile(r"curl [^\n]*?'localhost:\d+(/[^'?]*)")
CONTROL_PLANE = "/_datathor"


@pytest.mark.parametrize(("prose_file", "spec_path"), DOCUMENTED)
def test_every_documented_file_and_spec_still_exists(prose_file: str, spec_path: str):
    # A rename must not leave this table pointing at a file that is gone, or the checks
    # below silently stop covering the prose they name.
    assert (REPO / prose_file).is_file(), f"{prose_file} is in DOCUMENTED but does not exist"
    assert (REPO / spec_path).is_file(), f"{spec_path} is in DOCUMENTED but does not exist"


def _client(spec_path: str) -> TestClient:
    spec = load(REPO / spec_path)
    return TestClient(build_app(spec, generate(spec, seed=42), FaultStore()))


def _token(client: TestClient, spec_path: str) -> dict[str, str]:
    token_path = load(REPO / spec_path).auth.token_path
    if not token_path:
        return {}
    body = client.post(token_path, json={"grant_type": "client_credentials"}).json()
    return {"Authorization": f"Bearer {body['access_token']}"}


@pytest.mark.parametrize(("prose_file", "spec_path"), DOCUMENTED)
def test_every_documented_curl_reaches_a_real_route(prose_file: str, spec_path: str):
    prose = (REPO / prose_file).read_text(encoding="utf-8")
    client = _client(spec_path)
    headers = _token(client, spec_path)
    base = load(REPO / spec_path).base_path

    checked = 0
    for path in CURL_PATH.findall(prose):
        if path.startswith(CONTROL_PLANE) or not path.startswith(base):
            continue
        response = client.get(path, headers=headers)
        assert response.status_code != 404, f"{prose_file} documents GET {path}, which no route serves"
        assert response.status_code != 401, f"{prose_file} documents GET {path} without the token the spec requires"
        checked += 1

    assert checked, f"{prose_file} documents no spec-route curl, so this parametrisation is stale"


@pytest.mark.parametrize(("prose_file", "spec_path"), DOCUMENTED)
def test_every_documented_curl_carries_the_token_when_the_spec_has_auth(prose_file: str, spec_path: str):
    # Stronger than the status check: a bearer_static spec accepts any token, so a missing
    # header would pass above while still teaching a reader the wrong call.
    if load(REPO / spec_path).auth.token_path is None:
        pytest.skip("this spec declares no handshake")
    prose = (REPO / prose_file).read_text(encoding="utf-8")
    base = load(REPO / spec_path).base_path

    for block in re.findall(r"```bash\n(.*?)```", prose, re.DOTALL):
        # Join continuation lines, so a call split over two lines reads as one command.
        flat = block.replace("\\\n", " ")
        for line in flat.splitlines():
            if "curl" not in line or f"localhost:9999{base}" not in line:
                continue
            if "/token" in line or CONTROL_PLANE in line:
                continue
            assert "Authorization" in line, f"{prose_file} shows a guarded call with no token:\n  {line.strip()}"


def test_the_readme_spec_matches_the_starter_and_serves_the_documented_invoice() -> None:
    from datathor.cli.starter import STARTER_SPEC
    from datathor.spec import loads

    readme = (REPO / "README.md").read_text(encoding="utf-8")
    snippet = re.findall(r"```json\n(.*?)\n```", readme, re.DOTALL)[0]
    spec = loads(snippet)
    assert json.loads(snippet) == STARTER_SPEC
    assert not spec.warnings
    dataset = generate(spec, seed=42)
    invoice = dataset.of("invoice")[0]
    expected = {key: invoice[key] for key in ("invoiceId", "vendorId", "amount")}
    assert json.dumps(expected) in readme
    assert dataset.find("vendor", "id", invoice["vendorId"]) is not None
    assert "# true" in readme.splitlines()


def test_the_pagination_guide_uses_the_declared_size_and_auth() -> None:
    from urllib.parse import parse_qs, urlsplit

    from datathor.paths import get_path

    spec = load(EXAMPLES / "pagination-styles.json")
    client = TestClient(build_app(spec, generate(spec, seed=42)))
    for doc in ["examples/README.md", "wiki/Pagination.md"]:
        prose = (REPO / doc).read_text(encoding="utf-8")
        requests = re.findall(r"curl -fsS 'localhost:9999(/v2/[^']*)' -H 'Authorization: ([^']+)'", prose)
        assert len(requests) == 3
        for url, auth in requests:
            target = urlsplit(url)
            endpoint = next(ep for ep in spec.endpoints if spec.base_path + ep.path == target.path)
            assert parse_qs(target.query)[endpoint.pagination.size_param] == ["5"]
            response = client.get(url, headers={"Authorization": auth})
            assert response.status_code == 200
            assert len(get_path(response.json(), endpoint.envelope.items)) == 5
