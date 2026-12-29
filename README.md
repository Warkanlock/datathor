<div align="center">

<img src="site/datathor.svg" width="76" height="76" alt="">

# datathor

**Test how your client recovers when a paginated request fails.**

[Interactive guide](https://blog.ignaciobrasca.com/datathor/) · [Quickstart](#quickstart) · [Examples](examples/) · [Guides](https://blog.ignaciobrasca.com/datathor/guides/) · [Benchmarks](docs/benchmarks.md)

</div>

A client can receive HTTP 200 on every page and still lose records. A retry can drop a filter or advance a cursor twice.
Use datathor to trigger those cases on your machine and compare every returned row.

A short JSON spec defines the routes, authentication, and response shapes. A seed gives each test the same starting data.
Run the mock over HTTP for any client or in memory with Python. The control panel runs on the same port.

## Use cases

| What you need to test | Start here | What to check |
|---|---|---|
| Test an existing client without changing its code | [Connect over HTTP](wiki/Point-a-Connector-at-the-Mock.md) | Fail the second request and compare the full result with a generated fixture. |
| Resume an invoice sync after a rate limit | [Retry page two](wiki/Test-an-Invoice-Sync.md) | A retry keeps the cutoff and cursor. Exactly 24 of 120 invoices arrive. |
| Join invoices to vendors and lines | [Minimal spec](examples/minimal.json) | Each vendor exists. The lines route returns the children in the invoice. |
| Support different page formats in one client | [Seven pagination styles](examples/pagination-styles.json) | Compare ordered IDs across all 47 payments. |
| Distinguish a dropped connection from a refusal | [Fault guide](wiki/Make-the-API-Fail.md) | A broken response body and a `401` take separate error paths. |
| Test in CI without a sandbox | [CI recipe](docs/recipes/ci.md) | Wait for readiness. Start each job with a separate mock. |

Each process holds its dataset in memory. The control plane accepts local requests without credentials.
Keep the default loopback address. Use synthetic data.

## Quickstart

Use Python 3.11 or newer and [uv](https://docs.astral.sh/uv/). The HTTP examples use curl and jq.
Run these commands in a new directory.

```bash
uv tool install https://github.com/Warkanlock/datathor/releases/download/v0.2.0/datathor-0.2.0-py3-none-any.whl
```

```bash
datathor init --name demo --out demo.json
datathor validate demo.json --strict
datathor serve demo.json --port 9999 --seed 42
```

```
serving demo on http://127.0.0.1:9999   ui: http://127.0.0.1:9999/_datathor
```

Open [the local UI](http://127.0.0.1:9999/_datathor) or run these commands in a second terminal.
The starter spec requires a token.

```bash
TOKEN=$(curl -s -X POST localhost:9999/oauth/token \
  -H 'content-type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -r .access_token)

curl -s 'localhost:9999/api/v1/invoices?page-size=2' -H "Authorization: Bearer $TOKEN" \
  | jq '.items[0] | {invoiceId, vendorId, amount}'
# {"invoiceId": "inv-0001", "vendorId": "vendor-0003", "amount": "4515.42"}

curl -s 'localhost:9999/api/v1/vendors?page-size=100' -H "Authorization: Bearer $TOKEN" \
  | jq 'any(.items[]; .id == "vendor-0003")'
# true
```

The token response states `expires_in`. The mock records issued tokens until you clear the registry or restart the server.
Use a `401` fault to test a refresh.

Pin your dependency versions when you save fixtures. Keep the same spec and seed to repeat a run.

### Fail page two in your own client

Point the client at `http://127.0.0.1:9999`. Use `/oauth/token` for authentication and `/api/v1/invoices` for the collection.
Start with a page size of ten. Schedule the failure before you run the client.

```bash
curl -X POST localhost:9999/_datathor/api/faults \
  -H 'content-type: application/json' \
  -d '{"path":"/invoices","status":429,"retry_after":1,"after":1}'
```

The first invoice request succeeds. The second returns `429`. The client must wait one second and retry the same cursor.
Verify that all 200 invoices arrive once. The [HTTP guide](wiki/Point-a-Connector-at-the-Mock.md) shows how to compare the output with an independent fixture.

The `after` count skips matching requests that pass authentication. It counts calls, so a probe on the same route also counts.
Use a separate mock for each concurrent test.

Set a response body to test how your client handles a specific error code.

```bash
curl -X POST localhost:9999/_datathor/api/faults \
  -H 'content-type: application/json' \
  -d '{"path":"/invoices","status":400,"body":{"error_code":"INVALID_REQUEST"}}'
```

The modes are `status`, `truncate` (a short page that keeps the paging keys), `slow`, and
`close`. `close` answers `200` and then aborts the body, so the client raises a transport
error. A client must not read it as a `401`, because the two leave different state.

## Replay an invoice sync

Run the [Python example](examples/retry.py) from a checkout, or [download it with the spec](https://blog.ignaciobrasca.com/datathor/retry.zip).

```bash
uv sync --dev --locked
uv run --locked python examples/retry.py
uv run --locked pytest -q tests/client/test_invoice_sync.py
```

The test loads the [Ledger example](examples/connectors/ledger.json) in memory and signs in.
It requests invoices updated since January 1, 2024. The mock returns `200 → 429 → 200 → 200`.
The test compares every row with the expected records in order. [Follow the retry](wiki/Test-an-Invoice-Sync.md).

## Benchmarks

Measure dataset generation, filtered reads, and validation with the [benchmark script](tools/qa/benchmark.py).

```bash
uv run --locked python tools/qa/benchmark.py --repeat 9
```

[Method and results](docs/benchmarks.md) · [CSV](site/measurements.csv) · [Design decisions](docs/review.md)

## Architecture

```mermaid
flowchart TD
  A["Optional entities artifact"] --> B["Import skeleton"]
  B --> C["JSON spec with routes"]
  C --> D["Validate spec"]
  D --> E["Generate seeded dataset"]
  E --> F["Build local app"]
  D --> F
  F --> G["Mock routes"]
  F --> H["Control plane"]
  G --> I["Client follows pages"]
```

Generation runs once per app. Requests share the resulting rows. The UI controls faults in the same process.
[Read the module map and invariants](ARCHITECTURE.md).

## The spec

This complete spec matches `datathor init --name demo`. Save it as `demo.json` to run the quickstart.

```json
{
  "datathor": "1",
  "name": "demo",
  "base_path": "/api/v1",
  "auth": { "kind": "client_credentials", "token_path": "/oauth/token", "expires_in": 1800 },
  "entities": [
    {
      "name": "vendor",
      "id_field": "id",
      "id_format": "slug:vendor",
      "count": 25,
      "fields": {
        "id": "string", "name": "company_name", "email": "email",
        "country": "country_code", "status": { "enum": ["ACTIVE", "INACTIVE"], "unconfirmed": true }
      }
    },
    {
      "name": "invoice",
      "id_field": "invoiceId",
      "id_format": "slug:inv",
      "count": 200,
      "fields": {
        "invoiceId": "string", "vendorId": { "ref": "vendor.id" },
        "amount": { "decimal": 2, "min": 10, "max": 5000 },
        "currency": "currency_code", "issuedAt": "iso_datetime"
      }
    }
  ],
  "endpoints": [
    { "path": "/vendors", "entity": "vendor",
      "envelope": { "items": "items", "cursor": "pageInfo.nextPageCursor", "total": "totalCount" },
      "pagination": { "style": "cursor", "param": "page-cursor", "size_param": "page-size", "default_size": 100 } },
    { "path": "/invoices", "entity": "invoice",
      "envelope": { "items": "items", "cursor": "pageInfo.nextPageCursor" },
      "pagination": { "style": "cursor", "param": "page-cursor", "size_param": "page-size" } },
    { "path": "/invoices/{invoiceId}", "entity": "invoice", "single": true }
  ]
}
```

The [minimal example](examples/minimal.json) adds embedded invoice lines and a sub-collection route.
See [Write a spec](wiki/Write-a-Spec.md) for field options and defaults.

## Commands

| Command | What it does |
|---|---|
| `datathor init --out spec.json` | Write a starter spec with vendors and invoices. |
| `datathor validate spec.json --strict` | Exit with code 1 on errors or warnings. Omit `--strict` to allow warnings. |
| `datathor serve spec.json --seed 42` | Start the API and control panel on `127.0.0.1:9999`. |
| `datathor generate spec.json --seed 42 --out fixtures` | Write a JSON file for each entity. Use a dedicated directory. |
| `datathor import entities.json --out draft.json` | Convert an entity list to a spec. Review the gaps before you add routes. |
| `datathor version` | Print the installed version. |

## Integration guides

- [Use an in-memory client](wiki/Test-a-Client.md) for a Python test without a port.
- [Run a server in CI](docs/recipes/ci.md) to test a client written in any language.
- [Compare the examples](wiki/Compare-Examples.md) and [choose a pagination style](wiki/Pagination.md).
- [Import an entity list](wiki/Import-an-Artifact.md) and [build a Ledger mock](wiki/Build-a-Ledger-Mock.md).
- [Control the mock](wiki/Control-the-Mock.md) to inspect a dataset, save a spec, or inject failures.

## Scope

Use the mock for synthetic, read-only datasets. Authentication simulates a handshake. It does not protect the control panel.
The examples illustrate response shapes. Check your integration contract before choosing one.
Test writes, account permissions, and live schema changes in a separate environment.

[Contribute](CONTRIBUTING.md) · [Security](SECURITY.md) · [Glossary](GLOSSARY.md) · [MIT license](LICENSE)
