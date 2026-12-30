<div align="center">

<img src="https://blog.ignaciobrasca.com/datathor/datathor.svg" width="76" height="76" alt="">

# datathor

**Build your client before you get API access.**

[Try the replay](https://blog.ignaciobrasca.com/datathor/) · [Quickstart](https://blog.ignaciobrasca.com/datathor/walkthrough.html#start) · [Examples](https://github.com/Warkanlock/datathor/tree/main/examples) · [Documentation](https://blog.ignaciobrasca.com/datathor/guides/) · [Benchmarks](https://github.com/Warkanlock/datathor/blob/main/docs/benchmarks.md)

</div>

[Paste a JSON response from the API docs](https://blog.ignaciobrasca.com/datathor/#how) or write the JSON your client expects. datathor builds a local mock API that serves generated records with those fields.

**Trigger failures on demand.** Make the second request return `429` once. Does your client retry the same page or skip records? You can also [delay a response, shorten a page or drop the connection](https://blog.ignaciobrasca.com/datathor/guides/Make-the-API-Fail.html).

## Quickstart

Start the demo with [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.11 or newer. Use the same seed and package versions to reproduce the example data.

```bash
uvx datathor serve --seed 42
```

```text
● Serving demo · Seed 42 · 225 rows · 2 entities

DASHBOARD  http://127.0.0.1:9999/_datathor
API BASE   http://127.0.0.1:9999/api/v1

Ctrl+C to stop
```

Open the **Dashboard** URL in your browser. Use **API base** for your client.
If port 9999 is busy, retry with `--port 0` and use the printed port in the examples below.

The demo holds 200 tasks and 25 projects in memory. Keep the default loopback address.
Anyone who can reach the dashboard can read the records and schedule faults.

### Build a mock from API documentation

Use a JSON example without credentials or personal data. datathor cannot fetch a documentation page or import an OpenAPI file.

1. Open **Spec → From JSON**. Paste `{"items":[{"id":7,"delivered":false}]}` into **Sample response**.
2. Set **Endpoint path** to `/shipments` and **Records** to `5`. Choose **Run spec**.
3. In **Endpoints**, choose **Send**. Check that `items` contains five shipments with an integer `id` and a boolean `delivered` field.

Use the base URL in the dashboard header to request `GET /shipments` from your client.
To keep the mock, open [**Spec → Saved**](https://blog.ignaciobrasca.com/datathor/guides/Control-the-Mock.html#save-and-switch-specs) and choose **Save current**. Name it `Shipments`.

### Trigger a failure on the next request

1. In **Faults**, select `/shipments` and **HTTP status**. Set **Status code** to `429` and **Retry-After (s)** to `1`.
2. Set **Skip first** to `0` and **Apply to next** to `1`. Choose **Add fault**.
3. In **Endpoints**, choose **Send**. The mock returns `429`.
4. Wait one second and choose **Send** again. The same request returns `200` with all five shipments.

### Make page two fail once

Choose **Restore demo** to switch back to the paginated task list.

1. In **Faults**, select `/tasks` and **HTTP status**. Set **Status code** to `429`.
2. Set **Skip first** and **Apply to next** to `1`. Choose **Add fault**.
3. In **Endpoints**, select `GET /api/v1/tasks`. Set **Page size** to `3` and choose **Send**.
4. The first page starts with `task-0001`. Choose **Next page** to get `429`.
5. Wait one second and choose **Send** again. The same request now returns `200` and starts with `task-0004`.

[Follow a request from a Python client](https://blog.ignaciobrasca.com/datathor/walkthrough.html#examples)

### Read a task from the terminal

Leave the demo running. In another terminal, use curl and jq to get a token and look up the first task’s project.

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

### Fail page two in your own client

Point the client at `http://127.0.0.1:9999`. Use `/oauth/token` for authentication and `/api/v1/tasks` for the collection.
Start with a page size of ten. Schedule the failure before you run the client.

```bash
curl -X POST localhost:9999/_datathor/api/faults \
  -H 'content-type: application/json' \
  -d '{"path":"/tasks","status":429,"retry_after":1,"after":1}'
```

The first task request succeeds. The second returns `429`. The client must wait one second and retry the same cursor.
Verify that all 200 tasks arrive once. The [HTTP guide](https://blog.ignaciobrasca.com/datathor/guides/Point-a-Connector-at-the-Mock.html) shows how to compare the output with an independent fixture.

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

## Build a mock from a sample in the terminal

Stop the demo with `Ctrl+C`. Save a response from your API docs as `response.json`. For example, use `{"items":[{"id":7,"online":true}]}`.

```bash
uvx datathor infer response.json --path /devices --save "Device inventory" --seed 42
uvx datathor serve --saved "Device inventory"
```

Request `GET /devices` at the printed API base URL. This sample gives you ten generated devices under `items`.
The local library keeps the spec and seed. To start the mock again, run the second command from any directory.

## Install the CLI and edit the API

Stop the server with `Ctrl+C`. Install the CLI from [PyPI](https://pypi.org/project/datathor/) to run `datathor` from any directory.

```bash
uv tool install datathor
```

### Save an existing spec

Use an existing `spec.json` or create one with `datathor init --out spec.json`.

```bash
datathor save "Task API" spec.json --seed 42
datathor list
datathor serve --saved "Task API"
```

The CLI and [dashboard](https://blog.ignaciobrasca.com/datathor/guides/Control-the-Mock.html#save-and-switch-specs) share one local library.
New CLI saves use seed `0` unless you set `--seed`.
To update a saved spec after editing the file, run `datathor save "Task API" spec.json --replace`.
This keeps the saved seed unless you supply a new one.

### Start from a template

Stop the server first. Save the starter spec in a new directory and edit `demo.json` before validation.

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
| Test an existing client without changing its code | [Connect over HTTP](https://blog.ignaciobrasca.com/datathor/guides/Point-a-Connector-at-the-Mock.html) | Fail the second request and compare the full result with a generated fixture. |
| Resume a task sync after a rate limit | [Retry page two](https://blog.ignaciobrasca.com/datathor/guides/Test-a-Task-Sync.html) | The retry keeps the cutoff and cursor. All 28 matching tasks arrive once. |
| Join tasks to projects and comments | [Minimal spec](https://github.com/Warkanlock/datathor/blob/main/examples/minimal.json) | Every task refers to a project. Its embedded comments match the comments endpoint. |
| Support different page formats in one client | [Seven pagination styles](https://github.com/Warkanlock/datathor/blob/main/examples/pagination-styles.json) | Compare ordered IDs across all 47 events. |
| Distinguish a dropped connection from a refusal | [Fault guide](https://blog.ignaciobrasca.com/datathor/guides/Make-the-API-Fail.html) | A broken response body and a `401` take separate error paths. |
| Test in CI without a sandbox | [CI recipe](https://github.com/Warkanlock/datathor/blob/main/docs/recipes/ci.md) | Wait for readiness. Start each job with a separate mock. |

## Check a retry against the original data

[Follow the curl example](https://blog.ignaciobrasca.com/datathor/guides/Pagination.html#retry-page-two) to trigger a `429` on page two of a 47-event feed.
Use `datathor generate` with the same seed to check for missing, repeated or out-of-order events.

### Replay a task sync in memory

Run the [Python example](https://github.com/Warkanlock/datathor/blob/main/examples/retry.py) from a checkout, or [download it with the spec](https://blog.ignaciobrasca.com/datathor/retry.zip).

```bash
uv sync --dev --locked
uv run --locked python examples/retry.py
uv run --locked pytest -q tests/client/test_task_sync.py
```

The test loads the [Tracker example](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/tracker.json) in memory and signs in.
It requests tasks updated since January 1, 2024. The mock returns `200 → 429 → 200 → 200`.
The test compares every row with the expected records in order. [Follow the retry](https://blog.ignaciobrasca.com/datathor/guides/Test-a-Task-Sync.html).

## Benchmarks

Measure dataset generation, filtered reads, and validation with the [benchmark script](https://github.com/Warkanlock/datathor/blob/main/tools/qa/benchmark.py).

```bash
uv run --locked python tools/qa/benchmark.py --repeat 9
```

[Method and results](https://github.com/Warkanlock/datathor/blob/main/docs/benchmarks.md) · [CSV](https://blog.ignaciobrasca.com/datathor/measurements.csv) · [Design decisions](https://github.com/Warkanlock/datathor/blob/main/docs/review.md)

## Architecture

```mermaid
flowchart TD
  J["Sample JSON response"] -->|Infer| C["JSON spec with routes"]
  A["Entity list"] -->|Import| B["Draft spec"]
  B -->|Add routes| C
  C --> D["Validate spec"]
  D --> E["Generate seeded dataset"]
  E --> F["Build local app"]
  D --> F
  F --> G["Mock routes"]
  F --> H["Control plane"]
  G --> I["Client follows pages"]
```

Generation runs once per app. Requests share the resulting rows. The UI controls faults in the same process.
[Read the module map and invariants](https://github.com/Warkanlock/datathor/blob/main/ARCHITECTURE.md).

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

The [minimal example](https://github.com/Warkanlock/datathor/blob/main/examples/minimal.json) adds embedded comments and a sub-collection route.
[Write a spec](https://blog.ignaciobrasca.com/datathor/guides/Write-a-Spec.html) lists field options and defaults. Use its editor to inspect routes and check for errors.

## Commands

Run `datathor --help` to list the commands. Use `datathor serve --help` for the server options, defaults and examples.

| Command | What it does |
|---|---|
| `datathor init --out spec.json` | Write a starter spec with projects and tasks. |
| `datathor init --collection devices` | Write a spec with one collection and a lookup by ID. |
| `datathor validate spec.json --strict` | Exit with code 1 on errors or warnings. Omit `--strict` to allow warnings. |
| `datathor serve --seed 42` | Start the built-in demo and dashboard on `127.0.0.1:9999`. |
| `datathor serve spec.json --seed 42` | Serve the API defined in your JSON spec. |
| `datathor infer response.json --path /devices --save "Device inventory"` | Save a named mock from a sample response. |
| `datathor save "Task API" spec.json` | Save a spec. Omit the file to pipe in a spec. |
| `datathor list` | List saved specs. Add `--json` for scripts. |
| `datathor serve --saved "Task API"` | Run a saved mock. Add `--seed 17` to change the seed for this run only. |
| `datathor generate spec.json --seed 42 --out fixtures` | Write a JSON file for each entity. Use a dedicated directory. |
| `datathor infer response.json --path /tasks --out spec.json` | Write the inferred spec to a file. |
| `datathor import entities.json --out draft.json` | Convert an entity list to a spec. Review the gaps before you add routes. |
| `datathor version` | Print the installed version. |

## Integration guides

- [Use an in-memory client](https://blog.ignaciobrasca.com/datathor/guides/Test-a-Client.html) for a Python test without a port.
- [Run a server in CI](https://github.com/Warkanlock/datathor/blob/main/docs/recipes/ci.md) to test a client written in any language.
- [Compare the examples](https://blog.ignaciobrasca.com/datathor/guides/Compare-Examples.html) and [choose a pagination style](https://blog.ignaciobrasca.com/datathor/guides/Pagination.html).
- [Import an entity list](https://blog.ignaciobrasca.com/datathor/guides/Import-an-Artifact.html) and [build a Tracker mock](https://blog.ignaciobrasca.com/datathor/guides/Build-a-Tracker-Mock.html).
- [Control the mock](https://blog.ignaciobrasca.com/datathor/guides/Control-the-Mock.html) to run a spec, inspect records or inject failures.

## Scope

Use the mock for synthetic, read-only datasets. Authentication applies to the mock routes. Anyone who can reach the control panel can read data and change faults.
The examples illustrate response shapes. Check your integration contract before choosing one.
Test writes, account permissions, and live schema changes in a separate environment.

[Contribute](https://github.com/Warkanlock/datathor/blob/main/CONTRIBUTING.md) · [Security](https://github.com/Warkanlock/datathor/blob/main/SECURITY.md) · [Glossary](https://github.com/Warkanlock/datathor/blob/main/GLOSSARY.md) · [MIT license](https://github.com/Warkanlock/datathor/blob/main/LICENSE)
