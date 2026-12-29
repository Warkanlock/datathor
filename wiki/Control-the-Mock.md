# Control the mock

Inspect generated records, send a request or validate an edited spec while the mock runs.

Run the [starter spec](Install-and-Run.md) on port `9999`. Open [the local control panel](http://127.0.0.1:9999/_datathor).

| Tab | Use it to |
|---|---|
| Overview | Check the active spec, seed and row counts. |
| Records | Preview the generated rows for one entity. |
| Endpoints | Send a request and inspect its response. |
| Faults | [Fail a request](Make-the-API-Fail.md) or clear pending faults. |
| Spec | Load the current spec or validate a draft before restarting. |

The server reserves `/_datathor` for the control panel and its API.
Anyone who can reach this port can inspect data and add faults.
Keep the default host `127.0.0.1` and use a separate server per test job.

## Check the running server

In a second terminal, check the seed and the active routes.

```bash
BASE=http://127.0.0.1:9999/_datathor/api
curl -fsS "$BASE/summary" \
  | jq '{name, seed, pid, routes: [.endpoints[].url], warnings}'
```

A `200` response means the dataset is ready. Compare `pid` with the process ID of the server you started.
This check catches another server that already uses the port.
[The continuous integration recipe](https://github.com/Warkanlock/datathor/blob/main/docs/recipes/ci.md)
shows how to poll this route with a timeout.

## Preview records

Use the entity name `task` to request two rows. The data route uses the plural `/tasks`.

```bash
curl -fsS "$BASE/records/task?offset=0&limit=2" \
  | jq '{entity, total, offset, ids: [.rows[].taskId]}'
```

The result shows the total row count and the two requested IDs.

```json
{
  "entity": "task",
  "total": 200,
  "offset": 0,
  "ids": ["task-0001", "task-0002"]
}
```

Set `offset=2` for the next two records. The control API reads the dataset directly.
Send requests to `/api/v1/tasks` to test authentication, filters and pagination.

## Save and check a spec

Export the active spec to a new file. The export preserves bare and wrapped responses for single records.

```bash
curl -fsS "$BASE/spec" -o draft.json
datathor validate draft.json
```

Edit `draft.json`, then send it to the validation endpoint. Omit the curl `-f` flag to keep error details.

```bash
curl -sS "$BASE/validate" -H 'Content-Type: application/json' \
  --data-binary @draft.json | jq
```

The unchanged starter spec returns this result.

```json
{
  "ok": true,
  "name": "demo",
  "entities": 2,
  "endpoints": 3,
  "references": 1,
  "warnings": []
}
```

An invalid spec returns `422`. Read `problems[].path` to find the field and `problems[].message` to see the error.
For example, `entities.0.count` points to the row count of the first entity. Set it to a nonnegative integer.

Validation leaves the running dataset unchanged. Stop the server and run `datathor serve draft.json --port 9999 --seed 42` to apply the changes.

## Control API

If the control API returns `403` in a browser, check the origin. Use the same scheme, host and port as the mock.

| Route | Result |
|---|---|
| `GET /_datathor` | Open the control panel. |
| `GET /_datathor/api/summary` | Read the seed, entity counts, endpoints, authentication settings, and warnings. |
| `GET /_datathor/api/records/{entity}` | Read up to 50 rows with `limit` and `offset`. |
| `GET /_datathor/api/spec` | Export the current spec as JSON. |
| `POST /_datathor/api/validate` | Check a JSON spec. |
| `GET /_datathor/api/faults` | List pending faults and their remaining uses. |
| `POST /_datathor/api/faults` | [Add a fault](Make-the-API-Fail.md). |
| `DELETE /_datathor/api/faults` | Clear all pending faults on this server. |
