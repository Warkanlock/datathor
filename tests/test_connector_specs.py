from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.paths import get_path
from datathor.server import build_app
from datathor.spec import EnumField, ObjectField, PaginationStyle, RefField, load

if TYPE_CHECKING:
    from collections.abc import Iterator

    from datathor.spec import FieldSpec, Spec

CONNECTORS = Path(__file__).resolve().parents[1] / "examples" / "connectors"
SEED = 42
EXAMPLES = ("tracker", "monitoring", "directory", "library")


def spec_for(example: str) -> Spec:
    return load(CONNECTORS / f"{example}.json")


def client_for(example: str) -> TestClient:
    spec = spec_for(example)
    client = TestClient(build_app(spec, generate(spec, seed=SEED)))
    assert spec.auth.token_path
    body = client.post(spec.auth.token_path, json={"grant_type": "client_credentials"}).json()
    client.headers["Authorization"] = f"{spec.auth.scheme} {body[spec.auth.token_field]}"
    return client


@pytest.mark.parametrize("example", EXAMPLES)
def test_every_connector_spec_loads_with_no_warning(example: str) -> None:
    spec = spec_for(example)
    assert spec.name == example
    assert spec.warnings == ()


@pytest.mark.parametrize("example", EXAMPLES)
def test_every_collection_route_answers_and_returns_rows(example: str) -> None:
    spec = spec_for(example)
    client = client_for(example)
    for endpoint in spec.endpoints:
        if endpoint.single or endpoint.path_params:
            continue
        response = client.request(endpoint.method, spec.base_path + endpoint.path, json={} if endpoint.method == "POST" else None)
        assert response.status_code == 200, f"{endpoint.method} {endpoint.path}: {response.text[:200]}"
        rows = get_path(response.json(), endpoint.envelope.items)
        assert isinstance(rows, list), endpoint.path
        assert rows, endpoint.path


def test_monitoring_mixes_cursors_and_page_numbers() -> None:
    styles = {endpoint.path: endpoint.pagination.style for endpoint in spec_for("monitoring").endpoints if not endpoint.single}
    assert styles["/services"] is PaginationStyle.CURSOR
    assert styles["/jobs"] is PaginationStyle.CURSOR
    assert styles["/events"] is PaginationStyle.PAGE
    assert styles["/agents"] is PaginationStyle.PAGE
    assert styles["/rules"] is PaginationStyle.PAGE


def test_monitoring_counts_page_numbers_from_zero() -> None:
    client = client_for("monitoring")
    for path in ("/events", "/agents", "/rules"):
        first_two = client.get(f"/api/v1{path}", params={"page_size": 2}).json()["items"]
        assert len(first_two) == 2
        for number, row in enumerate(first_two):
            page = client.get(f"/api/v1{path}", params={"page_size": 1, "page_num": number}).json()
            assert page["items"] == [row], path


def test_monitoring_serves_metrics_as_a_bare_array() -> None:
    body = client_for("monitoring").get("/api/v1/metrics/current").json()
    assert isinstance(body, list)
    assert body
    assert "latency_ms" in body[0]


def test_monitoring_allows_larger_pages_for_events() -> None:
    spec = spec_for("monitoring")
    sizes = {endpoint.path: endpoint.pagination.max_size for endpoint in spec.endpoints if not endpoint.single and endpoint.pagination.style is not PaginationStyle.NONE}
    assert sizes["/events"] == 1000
    assert all(size == 100 for path, size in sizes.items() if path != "/events"), sizes


def test_directory_wraps_a_single_record_in_the_same_data_key_as_a_collection() -> None:
    client = client_for("directory")
    collection = client.get("/v1/organizations", params={"limit": 1}).json()
    assert isinstance(collection["data"], list)
    first = collection["data"][0]
    assert client.get(f"/v1/organizations/{first['id']}").json() == {"data": first}


def test_directory_accepts_only_post_on_search_routes() -> None:
    client = client_for("directory")
    for path in ("/v0/roles:search", "/v1/teams:search", "/v1/events:search"):
        assert client.post(path, json={}).status_code == 200
        assert client.get(path).status_code == 405


def test_directory_paginates_organizations_but_returns_all_tag_groups_at_once() -> None:
    client = client_for("directory")
    organizations = client.get("/v1/organizations", params={"limit": 1}).json()
    assert organizations["pagination"]["endCursor"]
    groups = client.get("/v0/tag-groups", params={"limit": 1}).json()
    assert len(groups["data"]) == 5
    assert "pagination" not in groups


def test_directory_uses_multiple_api_versions() -> None:
    spec = spec_for("directory")
    assert spec.base_path == ""
    versions = {endpoint.path.split("/")[1] for endpoint in spec.endpoints}
    assert {"v0", "v1", "v2", "v3"} <= versions


def test_directory_reports_event_duration_in_milliseconds() -> None:
    event = client_for("directory").post("/v1/events:search", params={"limit": 1}, json={}).json()["data"][0]
    timing = event["timing"]
    assert isinstance(timing["durationMs"], int), timing
    assert timing["durationMs"] >= 100


def test_tracker_uses_kebab_case_page_parameters_and_a_nested_cursor() -> None:
    for endpoint in spec_for("tracker").endpoints:
        if endpoint.single or endpoint.pagination.style is PaginationStyle.NONE:
            continue
        assert endpoint.pagination.param == "page-cursor", endpoint.path
        assert endpoint.pagination.size_param == "page-size", endpoint.path
        assert endpoint.envelope.cursor == "pageInfo.nextPageCursor", endpoint.path


def test_tracker_serves_25_digit_numeric_ids() -> None:
    task = client_for("tracker").get("/api/v1/tasks", params={"page-size": 1}).json()["items"][0]
    assert task["id"].isdigit(), task["id"]
    assert len(task["id"]) == 25, task["id"]


def test_tracker_serves_the_comments_and_workflows_linked_from_tasks_and_runs() -> None:
    client = client_for("tracker")
    task = client.get("/api/v1/tasks", params={"page-size": 1}).json()["items"][0]
    assert task["comments"]
    assert client.get(f"/api/v1/tasks/{task['id']}/comments").json()["items"] == task["comments"]
    runs = client.get("/api/v1/runs").json()["items"]
    workflow_id = next(run["workflowId"] for run in runs if run["workflowId"])
    assert client.get(f"/api/v1/workflows/{workflow_id}").json()["id"] == workflow_id


def test_library_carries_a_full_url_for_the_next_page() -> None:
    client = client_for("library")
    body = client.get("/developer/v1/documents", params={"page_size": 3}).json()
    following = body["page"]["next"]
    assert following.startswith("http"), following
    assert "start=" in following
    assert client.get(following).json()["data"][0]["id"] == "doc-0004"


def test_library_returns_a_refresh_token_in_the_handshake() -> None:
    spec = spec_for("library")
    client = TestClient(build_app(spec, generate(spec, seed=SEED)))
    body = client.post("/developer/v1/token", json={"grant_type": "client_credentials"}).json()
    assert body["refresh_token"]
    assert body["refresh_token"] != body["access_token"]


def field_paths(fields: dict[str, FieldSpec], prefix: str = "") -> Iterator[tuple[str, FieldSpec]]:
    for name, field in fields.items():
        path = prefix + name
        if isinstance(field, ObjectField):
            yield from field_paths(field.fields, path + ".")
        else:
            yield path, field


@pytest.mark.parametrize("example", EXAMPLES)
def test_every_example_marks_all_its_enums_unconfirmed(example: str) -> None:
    spec = spec_for(example)
    paths = {f"{entity.name}.{path}" for entity in spec.entities for path, field in field_paths(entity.fields) if isinstance(field, EnumField)}
    assert paths
    assert set(spec.unconfirmed_enums) == paths


def test_the_readme_explains_unconfirmed_enums() -> None:
    readme = (CONNECTORS / "README.md").read_text(encoding="utf-8")
    assert "unconfirmed" in readme


@pytest.mark.parametrize("example", EXAMPLES)
def test_every_reference_in_a_connector_spec_resolves(example: str) -> None:
    spec = spec_for(example)
    dataset = generate(spec, seed=SEED)
    for entity in spec.entities:
        for path, field in field_paths(entity.fields):
            if not isinstance(field, RefField):
                continue
            pool = {row[field.field] for row in dataset.of(field.entity)}
            for row in dataset.of(entity.name):
                value = get_path(row, path)
                if value is not None:
                    assert value in pool, f"{example}: {entity.name}.{path} points at {value!r}, which no {field.entity} row holds"


@pytest.mark.parametrize("example", EXAMPLES)
def test_the_readme_names_every_connector_spec(example: str) -> None:
    readme = (CONNECTORS / "README.md").read_text(encoding="utf-8")
    assert f"{example}.json" in readme
