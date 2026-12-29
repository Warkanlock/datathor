<div align="center">

<img src="site/datathor.svg" width="76" height="76" alt="">

# datathor

**Mock the API. Choose when it fails.**

[Interactive guide](https://blog.ignaciobrasca.com/datathor/) · [Quickstart](#quickstart) · [Examples](examples/) · [Documentation](https://blog.ignaciobrasca.com/datathor/guides/) · [Benchmarks](docs/benchmarks.md)

</div>

Datathor runs a local mock API from JSON. Reproduce pagination, rate limits and retries with seeded data, a Python CLI and a web dashboard.

## Quickstart

Run the built-in demo with [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.11 or newer. You can start in any directory without a checkout or a spec file.

```bash
uvx https://github.com/Warkanlock/datathor/releases/download/v0.4.0/datathor-0.4.0-py3-none-any.whl serve --seed 42
```

```text
Serving demo with seed 42, 225 rows across 2 entities
API        http://127.0.0.1:9999/api/v1
Dashboard  http://127.0.0.1:9999/_datathor
```

Once the server starts, open the **Dashboard** URL printed in your terminal. In **Endpoints**, select `GET /api/v1/tasks`, set **Page size** to `3` and choose **Send**.
The first page starts with `task-0001`. Choose **Next page** to see `task-0004`.
[Follow the same request from a Python client](https://blog.ignaciobrasca.com/datathor/#examples).

The demo holds 200 tasks and 25 projects in memory. Keep the default loopback address.
Anyone who can reach the dashboard can read the records and schedule faults.

### Read a task from the terminal

Leave the server running. In a second terminal, use curl and jq to get a token and look up the first task’s project.

```bash
TOKEN=$(curl -s -X POST localhost:9999/oauth/token \
  -H 'content-type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -r .access_token)

curl -s 'localhost:9999/api/v1/tasks?page-size=2' -H "Authorization: Bearer $TOKEN" \
  | jq '.items[0] | {taskId, projectId, priority}'
# {"taskId": "task-0001", "projectId": "project-0020", "priority": 5}

curl -s 'localhost:9999/api/v1/projects?page-size=100' -H "Authorization: Bearer $TOKEN" \
  | jq 'any(.items[]; .id == "project-0020")'
# true
```

The token response includes `expires_in`. The mock records issued tokens until you clear the registry or restart the server.
Use a `401` fault to test a refresh.

Pin your dependency versions when you save fixtures. Keep the same spec and seed to repeat a run.

### Fail page two in your own client

Point the client at `http://127.0.0.1:9999`. Use `/oauth/token` for authentication and `/api/v1/tasks` for the collection.
Start with a page size of ten. Schedule the failure before you run the client.

```bash
curl -X POST localhost:9999/_datathor/api/faults \
  -H 'content-type: application/json' \
  -d '{"path":"/tasks","status":429,"retry_after":1,"after":1}'
```

The first task request succeeds. The second returns `429`. The client must wait one second and retry the same cursor.
Verify that all 200 tasks arrive once. The [HTTP guide](wiki/Point-a-Connector-at-the-Mock.md) shows how to compare the output with an independent fixture.

The mock skips the first `after` matching requests that pass authentication. A probe on the same route counts too.
Use a separate mock for each concurrent test.

Set a response body to test how your client handles a specific error code.

```bash
curl -X POST localhost:9999/_datathor/api/faults \
  -H 'content-type: application/json' \
  -d '{"path":"/tasks","status":400,"body":{"error_code":"INVALID_REQUEST"}}'
```

Use `status` to return an HTTP error, `slow` to delay a response or `truncate` to shorten a page and keep its pagination keys.
To test a broken connection, choose `close`. The mock sends `200` and interrupts the response body.

## Install the CLI and edit the API

Stop the demo with `Ctrl+C`. To keep the `datathor` command on your PATH, install the release with uv.

```bash
uv tool install https://github.com/Warkanlock/datathor/releases/download/v0.4.0/datathor-0.4.0-py3-none-any.whl
```

Run `datathor serve --seed 42` to restart the demo. To change the fields or routes, save the starter spec in a new directory and edit `demo.json` before validation.

```bash
datathor init --name demo --out demo.json
datathor validate demo.json --strict
datathor serve demo.json --port 9999 --seed 42
```

For a single collection, stop the running server and choose a name.

```bash
datathor init --collection devices --out devices.json
datathor serve devices.json --seed 42
```

Read `/api/v1/devices` or `/api/v1/devices/{id}` without a token. Edit `devices.json` and restart the server to change the response.

## Use cases

| What you need to test | Start here | What to check |
|---|---|---|
| Test an existing client without changing its code | [Connect over HTTP](wiki/Point-a-Connector-at-the-Mock.md) | Fail the second request and compare the full result with a generated fixture. |
| Resume a task sync after a rate limit | [Retry page two](wiki/Test-a-Task-Sync.md) | The retry keeps the cutoff and cursor. All 28 matching tasks arrive once. |
| Join tasks to projects and comments | [Minimal spec](examples/minimal.json) | Every task refers to a project. Its embedded comments match the comments endpoint. |
| Support different page formats in one client | [Seven pagination styles](examples/pagination-styles.json) | Compare ordered IDs across all 47 events. |
| Distinguish a dropped connection from a refusal | [Fault guide](wiki/Make-the-API-Fail.md) | A broken response body and a `401` take separate error paths. |
| Test in CI without a sandbox | [CI recipe](docs/recipes/ci.md) | Wait for readiness. Start each job with a separate mock. |

## Check a retry against the original data

[Follow the curl example](https://blog.ignaciobrasca.com/datathor/guides/Pagination.html#retry-page-two) to trigger a `429` on page two of a 47-event feed.
Use `datathor generate` with the same seed to check for missing, repeated or out-of-order events.

### Replay a task sync in memory

Run the [Python example](examples/retry.py) from a checkout, or [download it with the spec](https://blog.ignaciobrasca.com/datathor/retry.zip).

```bash
uv sync --dev --locked
uv run --locked python examples/retry.py
uv run --locked pytest -q tests/client/test_task_sync.py
```

The test loads the [Tracker example](examples/connectors/tracker.json) in memory and signs in.
It requests tasks updated since January 1, 2024. The mock returns `200 → 429 → 200 → 200`.
The test compares every row with the expected records in order. [Follow the retry](wiki/Test-a-Task-Sync.md).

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

The built-in demo uses this spec. Run `datathor init --name demo --out demo.json` to save an editable copy.

```json
{
  "datathor": "1",
  "name": "demo",
  "base_path": "/api/v1",
  "auth": { "kind": "client_credentials", "token_path": "/oauth/token", "expires_in": 1800 },
  "entities": [
    {
      "name": "project",
      "id_field": "id",
      "id_format": "slug:project",
      "count": 25,
      "fields": {
        "id": "string", "area": {"enum": ["Search", "Mobile", "Docs", "Storage", "Networking", "Design", "Accessibility"], "unconfirmed": true},
        "ownerEmail": "email",
        "region": "country_code", "status": { "enum": ["ACTIVE", "ARCHIVED"], "unconfirmed": true }
      }
    },
    {
      "name": "task",
      "id_field": "taskId",
      "id_format": "slug:task",
      "count": 200,
      "fields": {
        "taskId": "string", "projectId": { "ref": "project.id" },
        "title": { "enum": ["Update the setup guide", "Fix the search filter", "Review test results", "Add keyboard shortcuts", "Check the mobile layout", "Archive old logs"], "unconfirmed": true },
        "priority": { "integer": true, "min": 1, "max": 5 },
        "status": { "enum": ["OPEN", "IN_PROGRESS", "DONE"], "unconfirmed": true },
        "createdAt": "iso_datetime"
      }
    }
  ],
  "endpoints": [
    { "path": "/projects", "entity": "project",
      "envelope": { "items": "items", "cursor": "pageInfo.nextPageCursor", "total": "totalCount" },
      "pagination": { "style": "cursor", "param": "page-cursor", "size_param": "page-size", "default_size": 100 } },
    { "path": "/tasks", "entity": "task",
      "envelope": { "items": "items", "cursor": "pageInfo.nextPageCursor" },
      "pagination": { "style": "cursor", "param": "page-cursor", "size_param": "page-size" } },
    { "path": "/tasks/{taskId}", "entity": "task", "single": true }
  ]
}
```

The [minimal example](examples/minimal.json) adds embedded comments and a sub-collection route.
[Edit a spec in the browser](https://blog.ignaciobrasca.com/datathor/guides/Write-a-Spec.html) to inspect routes and check common errors.
See [Write a spec](wiki/Write-a-Spec.md) for field options and defaults.

## Commands

| Command | What it does |
|---|---|
| `datathor init --out spec.json` | Write a starter spec with projects and tasks. |
| `datathor init --collection devices` | Write a spec with one collection and a lookup by ID. |
| `datathor validate spec.json --strict` | Exit with code 1 on errors or warnings. Omit `--strict` to allow warnings. |
| `datathor serve --seed 42` | Start the built-in demo and dashboard on `127.0.0.1:9999`. |
| `datathor serve spec.json --seed 42` | Serve the API defined in your JSON spec. |
| `datathor generate spec.json --seed 42 --out fixtures` | Write a JSON file for each entity. Use a dedicated directory. |
| `datathor import entities.json --out draft.json` | Convert an entity list to a spec. Review the gaps before you add routes. |
| `datathor version` | Print the installed version. |

## Integration guides

- [Use an in-memory client](wiki/Test-a-Client.md) for a Python test without a port.
- [Run a server in CI](docs/recipes/ci.md) to test a client written in any language.
- [Compare the examples](wiki/Compare-Examples.md) and [choose a pagination style](wiki/Pagination.md).
- [Import an entity list](wiki/Import-an-Artifact.md) and [build a Tracker mock](wiki/Build-a-Tracker-Mock.md).
- [Control the mock](wiki/Control-the-Mock.md) to inspect a dataset, save a spec, or inject failures.

## Scope

Use the mock for synthetic, read-only datasets. Authentication applies to the mock routes. Anyone who can reach the control panel can read data and change faults.
The examples illustrate response shapes. Check your integration contract before choosing one.
Test writes, account permissions, and live schema changes in a separate environment.

[Contribute](CONTRIBUTING.md) · [Security](SECURITY.md) · [Glossary](GLOSSARY.md) · [MIT license](LICENSE)
