from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.server import build_app
from datathor.server.faults import FaultStore
from datathor.spec import Spec, load, loads
from datathor.spec.starter import STARTER_SPEC

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = REPO / "examples"

DOCUMENTED = (
    ("wiki/Point-a-Connector-at-the-Mock.md", "examples/connectors/library.json"),
    ("wiki/Build-a-Tracker-Mock.md", "examples/connectors/tracker.json"),
    ("README.md", None),
    ("wiki/Install-and-Run.md", None),
    ("wiki/Authenticate-a-Client.md", None),
)

CURL_PATH = re.compile(r"curl [^\n]*?'localhost:\d+(/[^'?]*)")
CONTROL_PLANE = "/_datathor"


@pytest.mark.parametrize(("prose_file", "spec_path"), DOCUMENTED)
def test_every_documented_file_and_spec_still_exists(prose_file: str, spec_path: str | None):
    # A rename must not leave this table pointing at a file that is gone, or the checks
    # below silently stop covering the prose they name.
    assert (REPO / prose_file).is_file(), f"{prose_file} is in DOCUMENTED but does not exist"
    if spec_path is not None:
        assert (REPO / spec_path).is_file(), f"{spec_path} is in DOCUMENTED but does not exist"


def _spec(spec_path: str | None) -> Spec:
    return loads(json.dumps(STARTER_SPEC)) if spec_path is None else load(REPO / spec_path)


def _token(client: TestClient, spec: Spec) -> dict[str, str]:
    token_path = spec.auth.token_path
    if not token_path:
        return {}
    body = client.post(token_path, json={"grant_type": "client_credentials"}).json()
    return {"Authorization": f"Bearer {body['access_token']}"}


@pytest.mark.parametrize(("prose_file", "spec_path"), DOCUMENTED)
def test_every_documented_curl_reaches_a_real_route(prose_file: str, spec_path: str | None):
    prose = (REPO / prose_file).read_text(encoding="utf-8")
    spec = _spec(spec_path)
    client = TestClient(build_app(spec, generate(spec, seed=42), FaultStore()))
    headers = _token(client, spec)
    base = spec.base_path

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
def test_every_documented_curl_carries_the_token_when_the_spec_has_auth(prose_file: str, spec_path: str | None):
    # Stronger than the status check: a bearer_static spec accepts any token, so a missing
    # header would pass above while still teaching a reader the wrong call.
    spec = _spec(spec_path)
    if spec.auth.token_path is None:
        pytest.skip("this spec declares no handshake")
    prose = (REPO / prose_file).read_text(encoding="utf-8")
    base = spec.base_path

    for block in re.findall(r"```bash\n(.*?)```", prose, re.DOTALL):
        # Join continuation lines, so a call split over two lines reads as one command.
        flat = block.replace("\\\n", " ")
        for line in flat.splitlines():
            if "curl" not in line or f"localhost:9999{base}" not in line:
                continue
            if "/token" in line or CONTROL_PLANE in line:
                continue
            assert "Authorization" in line, f"{prose_file} shows a guarded call with no token:\n  {line.strip()}"


def test_the_readme_and_install_guide_show_the_first_starter_task() -> None:
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    snippet = re.findall(r"```json\n(.*?)\n```", readme, re.DOTALL)[0]
    spec = loads(snippet)
    assert json.loads(snippet) == STARTER_SPEC
    assert not spec.warnings
    dataset = generate(spec, seed=42)
    task = dataset.of("task")[0]
    expected = {key: task[key] for key in ("taskId", "projectId", "priority")}
    assert json.dumps(expected) in readme
    guide = (REPO / "wiki/Install-and-Run.md").read_text(encoding="utf-8")
    assert expected in [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", guide, re.DOTALL)]
    assert dataset.find("project", "id", task["projectId"]) is not None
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
