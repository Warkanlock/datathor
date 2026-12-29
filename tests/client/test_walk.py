from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from fastapi.testclient import TestClient

from datathor.client import PageRequest, walk_pages, walk_rows
from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import load
from datathor.spec.models import PaginationStyle
from tests.server.conftest import EXAMPLES

if TYPE_CHECKING:
    from datathor.spec.models import Endpoint, Spec

SIZE = 5
TOTAL = 47


@pytest.fixture(scope="module")
def styles() -> Spec:
    return load(EXAMPLES / "pagination-styles.json")


@pytest.fixture(scope="module")
def client(styles: Spec) -> TestClient:
    served = TestClient(build_app(styles, generate(styles, seed=7)))
    served.headers.update({"Authorization": "Bearer walker-test"})
    return served


def getter(client: TestClient, seen: list[str] | None = None, method: str = "GET"):
    def get(request: PageRequest) -> Any:
        if seen is not None:
            seen.append(request.url)
        response = client.request(method, request.url, params=request.params or None, json={} if method == "POST" else None)
        assert response.status_code == 200, f"{request.url} -> {response.status_code}: {response.text[:200]}"
        return response.json()

    return get


def collections(spec: Spec) -> list[Endpoint]:
    return [endpoint for endpoint in spec.endpoints if not endpoint.single and not endpoint.path_params]


def test_the_walker_covers_every_style_the_example_declares(styles: Spec):
    declared = {endpoint.pagination.style for endpoint in collections(styles)}
    assert declared == set(PaginationStyle), sorted(style.value for style in set(PaginationStyle) - declared)


@pytest.mark.parametrize("style", [style.value for style in PaginationStyle])
def test_every_style_delivers_the_whole_collection_exactly_once(styles: Spec, client: TestClient, style: str):
    endpoint = next(candidate for candidate in collections(styles) if candidate.pagination.style.value == style)
    rows = walk_rows(styles, endpoint, getter(client), size=SIZE)
    ids = [row["id"] for row in rows]
    assert len(ids) == TOTAL, f"{style} delivered {len(ids)} rows"
    assert len(set(ids)) == TOTAL, f"{style} duplicated rows"


def test_a_next_route_walk_never_prefixes_the_base_path_twice(styles: Spec, client: TestClient):
    # The body carries a root-relative path that already includes base_path. Prefixing it again
    # is the drift that made a QA run report a broken route.
    endpoint = next(candidate for candidate in collections(styles) if candidate.pagination.style is PaginationStyle.NEXT_ROUTE)
    seen: list[str] = []
    walk_rows(styles, endpoint, getter(client, seen), size=SIZE)
    assert len(seen) > 1, "the walk followed no route"
    for url in seen[1:]:
        assert url.startswith(styles.base_path), url
        assert not url.startswith(styles.base_path * 2), f"base path prefixed twice: {url}"


def test_a_null_next_pointer_stops_the_walk_instead_of_becoming_a_url(styles: Spec, client: TestClient):
    # `get_path(body, "")` returns the whole body, so reading an undeclared or null pointer with
    # an empty path turned the response itself into the next URL, and the walk 404ed on the last
    # page rather than stopping on it.
    for endpoint in collections(styles):
        seen: list[str] = []
        walk_rows(styles, endpoint, getter(client, seen), size=SIZE)
        for url in seen:
            assert "{" not in url, f"{endpoint.pagination.style.value} built a URL from a body: {url[:120]}"
            assert "'" not in url, f"{endpoint.pagination.style.value} built a URL from a body: {url[:120]}"


def test_a_walk_reports_its_limit_before_it_can_finish(styles: Spec, client: TestClient):
    endpoint = next(candidate for candidate in collections(styles) if candidate.pagination.style is PaginationStyle.CURSOR)
    with pytest.raises(RuntimeError, match="limit of 3 pages"):
        list(walk_pages(styles, endpoint, getter(client), size=1, ceiling=3))


def test_pages_arrive_numbered_and_in_order(styles: Spec, client: TestClient):
    endpoint = next(candidate for candidate in collections(styles) if candidate.pagination.style is PaginationStyle.CURSOR)
    numbers = [page.number for page in walk_pages(styles, endpoint, getter(client), size=SIZE)]
    assert numbers == list(range(1, len(numbers) + 1))


def test_a_page_carries_the_body_it_came_from(styles: Spec, client: TestClient):
    endpoint = next(candidate for candidate in collections(styles) if candidate.pagination.style is PaginationStyle.CURSOR)
    first = next(iter(walk_pages(styles, endpoint, getter(client), size=SIZE)))
    # The body is exposed so a caller can assert on the envelope, not only on the rows.
    assert first.body["totalCount"] == TOTAL


@pytest.mark.parametrize("example", ["ledger", "treasury", "expenses", "cards"])
def test_the_walker_reads_every_example_collection(example: str) -> None:
    spec = load(EXAMPLES / "connectors" / f"{example}.json")
    dataset = generate(spec, seed=42)
    served = TestClient(build_app(spec, dataset))
    if spec.auth.token_path:
        body = served.post(spec.auth.token_path, json={"grant_type": "client_credentials"}).json()
        served.headers["Authorization"] = f"{spec.auth.scheme} {body[spec.auth.token_field]}"

    for endpoint in collections(spec):
        rows = walk_rows(spec, endpoint, getter(served, method=endpoint.method), size=SIZE)
        assert rows == dataset.of(endpoint.entity), f"{example} {endpoint.path}"


@pytest.mark.parametrize("style", ["page", "offset"])
@pytest.mark.parametrize(("size_param", "size"), [("limit", 100), ("limit", 0), ("limit", -1), (None, 100), (None, 2)])
def test_walk_uses_the_size_the_endpoint_serves(style: str, size_param: str | None, size: int) -> None:
    from tests.server.conftest import client_for, payment_rows, payment_spec

    paging = {"style": style, "param": "position", "default_size": 4, "max_size": 6, "size_param": size_param, "page_base": 0}
    spec = payment_spec({"path": "/payments", "entity": "payment", "pagination": paging}, count=12)
    rows = payment_rows(12)
    client = client_for(spec, rows)
    pages = list(walk_pages(spec, spec.endpoints[0], getter(client), size=size, ceiling=5))
    assert [row for page in pages for row in page.rows] == rows
    assert [len(page.rows) for page in pages] == ([6, 6, 0] if size_param and size > 0 else [4, 4, 4, 0])


def test_row_walk_can_include_the_final_empty_page_beyond_the_default_limit() -> None:
    from tests.server.conftest import payment_rows, payment_spec

    paging = {"style": "offset", "param": "offset", "size_param": "limit", "page_base": 0}
    spec = payment_spec({"path": "/payments", "entity": "payment", "pagination": paging}, count=200)
    rows = payment_rows(200)

    def get(request: PageRequest) -> dict:
        offset = int(request.params.get("offset", "0"))
        return {"items": rows[offset : offset + 1]}

    assert walk_rows(spec, spec.endpoints[0], get, size=1, ceiling=201) == rows
