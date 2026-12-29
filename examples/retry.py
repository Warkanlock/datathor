"""Run the invoice sync locally without opening a port."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from fastapi.testclient import TestClient

from datathor.client import PageRequest, walk_rows
from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import load

CUTOFF = "2024-01-01T00:00:00Z"


def replay(fault_status: Literal[429, 503] | None = 429) -> list[dict[str, int]]:
    spec = load(Path(__file__).parent / "connectors" / "ledger.json")
    dataset = generate(spec, seed=42)
    endpoint = next(route for route in spec.endpoints if route.path == "/invoices")
    expected = [row for row in dataset.of("invoice") if row["updatedDate"] >= CUTOFF]
    events: list[dict[str, int]] = []

    with TestClient(build_app(spec, dataset)) as client:
        token = client.post("/connect/token", json={"grant_type": "client_credentials"}).raise_for_status()
        client.headers["Authorization"] = "Bearer " + token.json()["access_token"]

        if fault_status is not None:
            fault = {"path": endpoint.path, "status": fault_status, "retry_after": 0, "after": 1}
            client.post("/_datathor/api/faults", json=fault).raise_for_status()

        def get(request: PageRequest) -> dict:
            params = {**request.params, "updatedDate": CUTOFF}
            response = client.get(request.url, params=params)
            if response.status_code == fault_status and response.headers.get("Retry-After") == "0":
                events.append({"status": response.status_code, "rows": 0})
                response = client.get(request.url, params=params)
            response.raise_for_status()
            body = response.json()
            events.append({"status": response.status_code, "rows": len(body["items"])})
            return body

        received = walk_rows(spec, endpoint, get, size=10)
    statuses = [event["status"] for event in events]
    expected_statuses = [200, 200, 200] if fault_status is None else [200, fault_status, 200, 200]
    if statuses != expected_statuses:
        raise RuntimeError(f"Expected HTTP statuses {expected_statuses}, got {statuses}.")
    if received != expected:
        raise RuntimeError("The client lost, changed, or repeated an invoice.")
    return events


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
