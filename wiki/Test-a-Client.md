# Test a client

If your client accepts a custom HTTP transport, run it in the same process as the mock.
Start a local server if your client needs a URL or you want to test a dropped connection.

## Run a test in one process

Use a [project checkout](Change-datathor.md). Run these commands from the repository root.

```bash
uv sync --dev --locked
uv run datathor init --name billing --out spec.json
uv run datathor validate spec.json --strict
```

Save this example as `test_billing.py` beside `spec.json`. It reads the first invoice page
and compares the complete records with the generated data.

```python
from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import load


def test_first_invoice_page():
    spec = load("spec.json")
    dataset = generate(spec, seed=42)
    with TestClient(build_app(spec, dataset)) as client:
        response = client.post("/oauth/token", json={"grant_type": "client_credentials"})
        response.raise_for_status()
        token = response.json()["access_token"]
        response = client.get(
            "/api/v1/invoices",
            headers={"Authorization": f"Bearer {token}"},
            params={"page-size": 2},
        )
        response.raise_for_status()
        page = response.json()
        assert page["items"] == dataset.of("invoice")[:2]
        assert page["pageInfo"]["nextPageCursor"]
```

Run the test.

```bash
uv run pytest -q test_billing.py
```

Expect one passing test. To test your client, give it the test transport and replace the direct requests with its calls.
Use the generated dataset for the expected rows. Create a new app for each test to isolate tokens and faults.

## Run a client over HTTP

1. Start `datathor serve spec.json --port 9999 --seed 42`.
2. Poll `http://127.0.0.1:9999/_datathor/api/summary` until it returns `200`.
3. Set the client's base URL to `http://127.0.0.1:9999` before the client starts.
4. Configure the token path and data routes from the spec.
5. Run the tests. Clear pending faults between tests that share a server.
6. Stop the server when the suite exits, including after a test failure.

The [continuous integration recipe](https://github.com/Warkanlock/datathor/blob/main/docs/recipes/ci.md)
includes a Bash script, a GitHub Actions job, and a pytest fixture for fault cleanup.
Give parallel jobs separate ports.

## Use static records

Generate fixture files to test how your client parses records.

```bash
uv run datathor generate spec.json --out tests/fixtures --seed 42
```

The starter spec produces `vendor.json` and `invoice.json`. Each file contains an array.
An invoice's `vendorId` refers to an ID in `vendor.json`.

To test authentication, pagination, or retry behavior, use the running app.
[The invoice sync example](Test-an-Invoice-Sync.md) checks a retry after a rate limit on page two.
