from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from datathor.client import PageRequest, walk_rows
from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import load
from tests.server.conftest import EXAMPLES, endpoint_named

CUTOFF = "2024-01-01T00:00:00Z"


def test_retry_page_two_without_losing_the_invoice_filter() -> None:
    spec = load(EXAMPLES / "connectors" / "ledger.json")
    dataset = generate(spec, seed=42)
    endpoint = endpoint_named(spec, "/invoices")
    expected = [row for row in dataset.of("invoice") if row["updatedDate"] >= CUTOFF]
    statuses: list[int] = []

    with TestClient(build_app(spec, dataset)) as client:
        token = client.post("/connect/token", json={"grant_type": "client_credentials"}).json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"

        def get(request: PageRequest) -> dict[str, Any]:
            params = {**request.params, "updatedDate": CUTOFF}
            response = client.get(request.url, params=params)
            statuses.append(response.status_code)
            if response.status_code == 429:
                assert response.headers["Retry-After"] == "0"
                assert params["page-cursor"]
                response = client.get(request.url, params=params)
                statuses.append(response.status_code)
            response.raise_for_status()
            if len(statuses) == 1:
                fault = {"path": endpoint.path, "status": 429, "retry_after": 0, "times": 1}
                assert client.post("/_datathor/api/faults", json=fault).status_code == 201
            return response.json()

        actual = walk_rows(spec, endpoint, get, size=10)

    assert statuses == [200, 429, 200, 200]
    assert len(expected) == 24
    assert actual == expected
