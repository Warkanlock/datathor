from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from datathor.client import PageRequest, walk_pages
from datathor.generate.dataset import Dataset, Row
from datathor.server.app import build_app
from datathor.server.faults import FaultStore
from datathor.server.paths import get_path
from datathor.spec.loader import load, loads
from datathor.spec.models import Endpoint, Spec  # noqa: TC001 — pytest resolves fixture annotations at runtime

PAYMENT_COUNT = 47
PAGE_SIZE = 10
STATES = ("PENDING", "SETTLED", "FAILED")
EXAMPLES = Path(__file__).resolve().parents[2] / "examples"

# The walk must stop because the body says so. This ceiling only proves it does: a walk
# that reaches it has looped, which is the failure a real client hits.
PAGE_CEILING = 40


def payment_rows(count: int = PAYMENT_COUNT) -> list[Row]:
    """Rows shaped like the `payment` entity in `examples/pagination-styles.json`."""
    return [
        {
            "id": f"pay-{index:04d}",
            "amount": f"{10 + index}.50",
            "currency": "EUR",
            "paidAt": f"2026-01-{(index % 28) + 1:02d}T00:00:00Z",
            "state": STATES[index % len(STATES)],
        }
        for index in range(count)
    ]


def dataset_of(rows: list[Row], entity: str = "payment", seed: int = 1) -> Dataset:
    return Dataset(seed=seed, rows={entity: rows})


def spec_of(body: dict[str, Any]) -> Spec:
    """Validate a spec body written inline in a test, through the real loader."""
    return loads(json.dumps(body))


def client_for(spec: Spec, rows: list[Row] | None = None, faults: FaultStore | None = None, entity: str = "payment") -> TestClient:
    dataset = dataset_of(payment_rows() if rows is None else rows, entity=entity)
    return TestClient(build_app(spec, dataset, faults))


def payment_spec(endpoint: dict[str, Any], count: int = PAYMENT_COUNT, **extra: Any) -> Spec:
    """A one-endpoint spec over the `payment` entity, with no auth in the way."""
    body: dict[str, Any] = {
        "datathor": "1",
        "name": "single",
        "entities": [
            {
                "name": "payment",
                "id_field": "id",
                "count": count,
                "fields": {"id": "string", "state": {"enum": list(STATES), "unconfirmed": True}, "currency": "currency_code"},
            }
        ],
        "endpoints": [endpoint],
    }
    body.update(extra)
    return spec_of(body)


def endpoint_named(spec: Spec, path: str) -> Endpoint:
    for endpoint in spec.endpoints:
        if endpoint.path == path:
            return endpoint
    raise KeyError(path)


def items_of(endpoint: Endpoint, body: Any) -> list[Row]:
    return body if endpoint.envelope.bare_array else get_path(body, endpoint.envelope.items, [])


def walk(client: TestClient, spec: Spec, endpoint: Endpoint, size: int | None = None) -> tuple[list[Row], int]:
    """
    Follow every page, through the walker the package ships.

    This is an adapter over one seam, not a second implementation: `walk_pages` owns the style
    dispatch, and this supplies the `get`. The other adapter is `tools/qa/walk_pages.py`, over a
    socket. Two adapters, one interface.
    """

    def get(request: PageRequest) -> Any:
        # httpx replaces the query when `params` is given, so an absolute next_url passes None.
        response = client.get(request.url, params=request.params or None)
        assert response.status_code == 200, response.text
        return response.json()

    collected: list[Row] = []
    pages = 0
    for page in walk_pages(spec, endpoint, get, size=size, ceiling=PAGE_CEILING):
        collected.extend(page.rows)
        pages = page.number
    return collected, pages


@pytest.fixture
def styles_spec() -> Spec:
    return load(EXAMPLES / "pagination-styles.json")


@pytest.fixture
def rows() -> list[Row]:
    return payment_rows()


@pytest.fixture
def faults() -> FaultStore:
    return FaultStore()


@pytest.fixture
def styles_client(styles_spec: Spec, rows: list[Row], faults: FaultStore) -> TestClient:
    """A client over the example spec, with the static bearer token every call needs."""
    client = TestClient(build_app(styles_spec, dataset_of(rows), faults))
    client.headers.update({"Authorization": "Bearer test-token"})
    return client
