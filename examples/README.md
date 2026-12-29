# Example specs

Each spec defines a fictional API. Run the task example with seed `42` to reproduce the same synthetic records.
Use Python 3.11 or newer and uv. Run the commands from the repository root.

```bash
uv sync --dev --locked
uv run datathor validate examples/minimal.json --strict
uv run datathor serve examples/minimal.json --port 9999 --seed 42
```

Once the server starts, open the **Dashboard** URL printed in your terminal.
Select a task and check its `projectId` against the `project` rows.
The `comments` array and `/api/v1/tasks/{taskId}/comments` contain the same records.

## Pick a spec

| File | What to test |
|---|---|
| [`minimal.json`](minimal.json) | References, nested comments, and a cursor under `pageInfo` |
| [`pagination-styles.json`](pagination-styles.json) | Seven ways to read the same events |
| [`tracker.json`](connectors/tracker.json) | Task filters, nested comments, and retries |
| [`monitoring.json`](connectors/monitoring.json) | Jobs by cursor, events by page number, and metrics in a bare array |
| [`directory.json`](connectors/directory.json) | Search requests over `POST` and single records under `data` |
| [`library.json`](connectors/library.json) | Refresh tokens and a full URL for the next page of documents |

[`tracker-entities.json`](connectors/tracker-entities.json) is input for `datathor import`.
The [import guide](../wiki/Import-an-Artifact.md) explains how to turn the entity list into a spec and review the gaps.

## Compare page responses

Stop the previous server with Ctrl+C. Start the events example.

```bash
uv run datathor serve examples/pagination-styles.json --port 9999 --seed 42
```

Use curl and jq in another terminal. Each request reads five events.

```bash
curl -fsS 'localhost:9999/v2/events/cursor?limit=5' -H 'Authorization: Bearer demo' | jq '.pageInfo'
curl -fsS 'localhost:9999/v2/events/offset?startIndex=1&count=5' -H 'Authorization: Bearer demo' | jq 'keys'
curl -fsS 'localhost:9999/v2/events/next-url?page_size=5' -H 'Authorization: Bearer demo' | jq '.page.next'
```

The first response gives a cursor and the third gives a full URL.
For the offset request, use `startIndex=6` to get the next five events.
See [Pagination](../wiki/Pagination.md) for the next request and stop condition for each style.
