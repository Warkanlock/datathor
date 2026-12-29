"""Run the invoice sync locally without opening a port."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from datathor.client import PageRequest, walk_rows
from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import load

CUTOFF = "2024-01-01T00:00:00Z"


def replay() -> list[dict[str, int]]:
    spec = load(Path(__file__).parent / "connectors" / "ledger.json")
    dataset = generate(spec, seed=42)
    endpoint = next(route for route in spec.endpoints if route.path == "/invoices")
    expected = [row for row in dataset.of("invoice") if row["updatedDate"] >= CUTOFF]
    events: list[dict[str, int]] = []

    with TestClient(build_app(spec, dataset)) as client:
        token = client.post("/connect/token", json={"grant_type": "client_credentials"}).raise_for_status()
        client.headers["Authorization"] = "Bearer " + token.json()["access_token"]

        fault = {"path": endpoint.path, "status": 429, "retry_after": 0, "after": 1}
        client.post("/_datathor/api/faults", json=fault).raise_for_status()

        def get(request: PageRequest) -> dict:
            params = {**request.params, "updatedDate": CUTOFF}
            response = client.get(request.url, params=params)
            if response.status_code == 429 and response.headers.get("Retry-After") == "0":
                events.append({"status": 429, "rows": 0})
                response = client.get(request.url, params=params)
            response.raise_for_status()
            body = response.json()
            events.append({"status": response.status_code, "rows": len(body["items"])})
            return body

        received = walk_rows(spec, endpoint, get, size=10)
    if [event["status"] for event in events] != [200, 429, 200, 200]:
        raise RuntimeError("Expected a rate limit on the second request and one successful retry.")
    if received != expected:
        raise RuntimeError("The client lost, changed, or repeated an invoice.")
    return events


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
