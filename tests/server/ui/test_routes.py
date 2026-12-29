from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.server import build_app
from datathor.server.faults import FaultStore
from datathor.spec import load, loads

EXAMPLES = Path(__file__).resolve().parents[3] / "examples"


@pytest.fixture
def client() -> TestClient:
    spec = load(EXAMPLES / "minimal.json")
    return TestClient(build_app(spec, generate(spec, seed=42), FaultStore()))


def test_index_serves_the_page(client: TestClient):
    response = client.get("/_datathor")
    assert response.status_code == 200
    assert "data<span>thor</span>" in response.text


def test_index_needs_no_build_step(client: TestClient):
    body = client.get("/_datathor").text
    assert "node_modules" not in body
    assert 'src="http' not in body


def test_the_page_runs_the_handshake_before_calling_a_guarded_route(client: TestClient):
    # Call answered 401 on every spec with auth, which is nearly every real vendor. The
    # page has to fetch a token from auth.token_path first.
    body = client.get("/_datathor").text
    assert "authHeaders" in body
    assert "auth.token_path" in body
    assert "grant_type" in body


def test_a_wide_table_scrolls_instead_of_the_page(client: TestClient):
    # A page that scrolls sideways on a phone hides the right edge of every other panel.
    body = client.get("/_datathor").text
    assert "scroll-x" in body
    assert body.count('class="scroll-x"') >= 3


def test_summary_lists_every_entity_with_its_row_count(client: TestClient):
    body = client.get("/_datathor/api/summary").json()
    assert body["name"] == "demo"
    assert body["pid"] == os.getpid()
    assert body["seed"] == 42
    names = {entity["name"]: entity for entity in body["entities"]}
    assert set(names) == {"vendor", "invoice", "invoice_line"}
    assert names["vendor"]["rows"] == 25
    assert names["invoice"]["rows"] == 200
    assert names["invoice_line"]["rows"] == 0
    assert names["invoice_line"]["embedded_only"] is True
    assert names["invoice"]["depends_on"] == ["vendor", "invoice_line"]


def test_summary_lists_every_endpoint_with_its_paging_style(client: TestClient):
    body = client.get("/_datathor/api/summary").json()
    urls = {endpoint["url"]: endpoint for endpoint in body["endpoints"]}
    assert "/api/v1/invoices" in urls
    assert urls["/api/v1/invoices"]["style"] == "cursor"
    assert urls["/api/v1/invoices"]["cursor_path"] == "pageInfo.nextPageCursor"
    assert urls["/api/v1/invoices/{invoiceId}"]["single"] is True


def test_summary_reports_the_auth_handshake(client: TestClient):
    auth = client.get("/_datathor/api/summary").json()["auth"]
    assert auth["kind"] == "client_credentials"
    assert auth["token_path"] == "/oauth/token"
    assert auth["expires_in"] == 1800


def test_records_returns_a_bounded_window(client: TestClient):
    body = client.get("/_datathor/api/records/invoice").json()
    assert body["total"] == 200
    assert len(body["rows"]) <= 50
    assert body["rows"][0]["invoiceId"].startswith("inv-")


def test_records_honours_the_offset(client: TestClient):
    first = client.get("/_datathor/api/records/invoice", params={"limit": 2}).json()
    second = client.get("/_datathor/api/records/invoice", params={"limit": 2, "offset": 2}).json()
    assert first["rows"][0] != second["rows"][0]
    assert second["offset"] == 2


def test_records_caps_a_large_limit(client: TestClient):
    body = client.get("/_datathor/api/records/invoice", params={"limit": 5000}).json()
    assert len(body["rows"]) <= 50


def test_records_on_an_unknown_entity_gives_404(client: TestClient):
    response = client.get("/_datathor/api/records/ghost")
    assert response.status_code == 404
    assert "unknown entity 'ghost'" in response.json()["error"]


def test_validate_accepts_a_good_spec(client: TestClient):
    body = (EXAMPLES / "minimal.json").read_text(encoding="utf-8")
    response = client.post("/_datathor/api/validate", content=body)
    assert response.status_code == 200
    assert response.json() == {"ok": True, "name": "demo", "entities": 3, "endpoints": 4, "references": 1, "warnings": []}


def test_validate_returns_the_problem_and_its_json_path(client: TestClient):
    body = json.loads((EXAMPLES / "minimal.json").read_text(encoding="utf-8"))
    body["entities"][0]["fields"]["name"] = "not_a_type"
    response = client.post("/_datathor/api/validate", content=json.dumps(body))
    assert response.status_code == 422
    assert response.json()["problems"][0]["path"] == "entities.0.fields.name.type"


def test_validate_never_changes_the_running_spec(client: TestClient):
    before = client.get("/_datathor/api/summary").json()
    client.post("/_datathor/api/validate", content='{"datathor": "1", "name": "other", "entities": [{"name": "x", "fields": {"id": "string"}}]}')
    assert client.get("/_datathor/api/summary").json() == before


def test_validate_reports_broken_json(client: TestClient):
    response = client.post("/_datathor/api/validate", content="{not json")
    assert response.status_code == 422
    assert response.json()["problems"]


def test_spec_route_returns_a_body_that_loads_again(client: TestClient):
    body = client.get("/_datathor/api/spec").json()
    response = client.post("/_datathor/api/validate", content=json.dumps(body))
    assert response.status_code == 200


def test_faults_start_empty(client: TestClient):
    assert client.get("/_datathor/api/faults").json() == {"faults": []}


def test_a_fault_can_be_added_listed_and_cleared(client: TestClient):
    added = client.post("/_datathor/api/faults", json={"path": "/invoices", "status": 429, "retry_after": 1, "times": 2})
    assert added.status_code == 201
    assert added.json()["added"]["status"] == 429

    listed = client.get("/_datathor/api/faults").json()["faults"]
    assert len(listed) == 1
    assert listed[0]["times"] == 2

    client.delete("/_datathor/api/faults")
    assert client.get("/_datathor/api/faults").json() == {"faults": []}


def test_a_fault_added_through_the_ui_fires_on_the_endpoint(client: TestClient):
    token = client.post("/oauth/token", json={"grant_type": "client_credentials"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    client.post("/_datathor/api/faults", json={"path": "/invoices", "status": 429, "retry_after": 1, "times": 1})
    hit = client.get("/api/v1/invoices", headers=headers)
    assert hit.status_code == 429
    assert hit.headers["Retry-After"] == "1"
    assert client.get("/api/v1/invoices", headers=headers).status_code == 200


def test_the_control_plane_needs_no_credentials(client: TestClient):
    # The mock's own auth guards the vendor routes. Guarding the control plane too would
    # lock you out of the tool that sets up the failure you want to test.
    assert client.get("/_datathor/api/summary").status_code == 200
    assert client.get("/api/v1/invoices").status_code == 401


def test_summary_is_the_readiness_signal(client: TestClient):
    # The CI recipe polls this route to learn the server is up. It must answer 200 with a
    # built dataset and no credentials, whatever auth the spec declares.
    body = client.get("/_datathor/api/summary").json()
    assert body["seed"] == 42
    assert sum(entity["rows"] for entity in body["entities"]) > 0


def test_a_fault_with_no_path_is_rejected(client: TestClient):
    response = client.post("/_datathor/api/faults", json={"status": 500})
    assert response.status_code == 400


def test_a_fault_with_an_unknown_mode_is_rejected(client: TestClient):
    response = client.post("/_datathor/api/faults", json={"path": "/invoices", "mode": "explode"})
    assert response.status_code == 400


def test_a_server_built_with_no_fault_store_reports_that(client: TestClient):
    spec = load(EXAMPLES / "minimal.json")
    plain = TestClient(build_app(spec, generate(spec, seed=1)))
    assert plain.get("/_datathor/api/faults").json() == {"faults": []}


def test_a_fault_path_that_no_endpoint_serves_is_rejected(client: TestClient):
    # The path is matched after base_path, so the URL a user just called does not match.
    # Accepting it answered 201 for a fault that could never fire, and the next call answered
    # 200, which reads as the mock ignoring the request.
    response = client.post("/_datathor/api/faults", json={"path": "/api/v1/invoices", "status": 429})
    assert response.status_code == 400
    body = response.json()
    assert "could never fire" in body["error"]
    assert "/api/v1" in body["error"], "the message must name the base path the user included"
    assert "/invoices" in body["known_paths"]
    assert client.get("/_datathor/api/faults").json() == {"faults": []}


def test_a_wildcard_fault_path_is_still_accepted(client: TestClient):
    assert client.post("/_datathor/api/faults", json={"path": "*", "status": 500}).status_code == 201


def test_a_non_integer_status_is_rejected_instead_of_crashing_the_handler(client: TestClient):
    # This used to be accepted, then raise TypeError inside the response writer on the next
    # guarded call: a 500 from the server, blamed on the endpoint rather than on the fault.
    response = client.post("/_datathor/api/faults", json={"path": "/invoices", "status": "not-an-int"})
    assert response.status_code == 400
    assert response.json()["problems"][0]["field"] == "status"

    token = client.post("/oauth/token", json={"grant_type": "client_credentials"}).json()["access_token"]
    assert client.get("/api/v1/invoices", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_a_status_outside_the_http_range_is_rejected(client: TestClient):
    for status in (99, 600):
        assert client.post("/_datathor/api/faults", json={"path": "/invoices", "status": status}).status_code == 400


def test_a_misspelled_fault_field_is_rejected_rather_than_ignored(client: TestClient):
    # Silently dropping `stattus` produced a fault that answered 500, the default, and the user
    # had no way to see why.
    response = client.post("/_datathor/api/faults", json={"path": "/invoices", "stattus": 429})
    assert response.status_code == 400
    assert response.json()["problems"][0]["field"] == "stattus"


def test_times_below_one_is_rejected(client: TestClient):
    # A fault at zero uses removes itself on the first take, so it never fires.
    assert client.post("/_datathor/api/faults", json={"path": "/invoices", "status": 429, "times": 0}).status_code == 400


def test_invalid_utf8_returns_a_client_error_and_keeps_state(client: TestClient) -> None:
    before = client.get("/_datathor/api/spec").json()
    invalid = client.post("/_datathor/api/validate", content=b"\xff")
    assert invalid.status_code == 422
    assert invalid.json()["problems"][0]["path"] == "<root>"
    refused = client.post("/_datathor/api/faults", content=b"\xff")
    assert refused.status_code == 400
    assert "UTF-8" in refused.json()["error"]
    assert client.get("/_datathor/api/faults").json() == {"faults": []}
    assert client.get("/_datathor/api/spec").json() == before


@pytest.mark.parametrize("envelope", [None, {}, {"items": ""}, {"items": "data.invoice", "static": {"data": {"version": 1}}}])
def test_reloading_an_export_preserves_the_single_record_response(envelope: dict | None) -> None:
    endpoint = {"path": "/invoices/{id}", "entity": "invoice", "single": True}
    if envelope is not None:
        endpoint["envelope"] = envelope
    spec = loads(
        json.dumps({"name": "demo", "entities": [{"name": "invoice", "id_format": "slug:inv", "fields": {"id": "string", "amount": {"decimal": 2}}}], "endpoints": [endpoint]})
    )
    with TestClient(build_app(spec, generate(spec, seed=42))) as client:
        before = client.get("/invoices/inv-0001")
        assert before.status_code == 200
        exported = client.get("/_datathor/api/spec")
    restored = loads(exported.text)
    with TestClient(build_app(restored, generate(restored, seed=42))) as client:
        after = client.get("/invoices/inv-0001")
        assert after.status_code == 200
        assert after.json() == before.json()


def test_only_same_origin_browser_requests_can_change_faults(client: TestClient) -> None:
    path = "/_datathor/api/faults"
    rule = {"path": "/invoices", "status": 429}
    other = {"Origin": "https://example.org"}
    assert client.post(path, json=rule, headers=other).status_code == 403
    assert client.get(path).json() == {"faults": []}
    assert client.post(path, json=rule, headers={"Origin": "http://testserver"}).status_code == 201
    assert client.delete(path, headers=other).status_code == 403
    assert len(client.get(path).json()["faults"]) == 1


def test_local_control_panel_only_connects_to_its_own_origin(client: TestClient) -> None:
    policy = client.get("/_datathor").headers["content-security-policy"]
    assert "connect-src 'self'" in policy
    assert "frame-ancestors 'none'" in policy


def test_schedule_a_rate_limit_before_the_client_starts(client: TestClient) -> None:
    url = "/_datathor/api/faults"
    requests = "/api/v1/invoices"
    rule = {"path": "/invoices", "status": 429, "retry_after": 1, "after": 1, "times": 2}
    added = client.post(url, json=rule)
    assert added.status_code == 201
    assert added.json()["added"]["after"] == 1
    assert client.get(requests).status_code == 401
    token = client.post("/oauth/token").json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    assert client.get("/api/v1/vendors").status_code == 200
    assert client.get(requests).status_code == 200
    pending = client.get(url).json()["faults"][0]
    assert (pending["after"], pending["times"]) == (0, 2)
    assert [client.get(requests).status_code for _ in range(3)] == [429, 429, 200]
    assert client.get(url).json() == {"faults": []}


@pytest.mark.parametrize("value", [-1, True, 1.5, "1"])
def test_a_fault_needs_a_nonnegative_integer_offset(client: TestClient, value: object) -> None:
    url = "/_datathor/api/faults"
    response = client.post(url, json={"path": "/invoices", "status": 429, "after": value})
    assert response.status_code == 400
    assert response.json()["problems"][0]["field"] == "after"
    assert client.get(url).json() == {"faults": []}
