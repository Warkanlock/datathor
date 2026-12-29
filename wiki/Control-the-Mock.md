# Control the mock

Run the [starter spec](Install-and-Run.md). Open [the local control panel](http://127.0.0.1:9999/_datathor)
to inspect generated rows, call a route, or add a fault.

The server reserves `/_datathor` for the control panel and its API.
Anyone who can reach this port can inspect data and add faults.
Keep the default host `127.0.0.1` and use a separate server per test job.

## Inspect the running server

In a second terminal, check the seed and the active routes.

```bash
BASE=http://127.0.0.1:9999/_datathor/api
curl -fsS "$BASE/summary" | jq '{name, seed, endpoints, warnings}'
```

A `200` response means the dataset is ready. The full response also includes `pid`.
Compare it with the process ID of the server you started.
[The continuous integration recipe](https://github.com/Warkanlock/datathor/blob/main/docs/recipes/ci.md)
shows how to poll this route with a timeout.

Read the first two generated invoices. This endpoint uses the entity name, `invoice`.

```bash
curl -fsS "$BASE/records/invoice?offset=0&limit=2" | jq '{total, rows}'
```

The control API reads the dataset directly. To test authentication, filters, and pagination,
send requests to the data route, `/api/v1/invoices`.

## Save and check a spec

Export the active spec to a new file. The export preserves bare and wrapped responses for single records.

```bash
curl -fsS "$BASE/spec" -o draft.json
datathor validate draft.json
```

Edit `draft.json`, then send it to the validation endpoint.

```bash
curl -sS "$BASE/validate" -H 'Content-Type: application/json' --data-binary @draft.json | jq
```

For a valid spec, the server returns `ok: true` and any warnings.
For an invalid spec, it returns `422` with the path to each problem.
Validation leaves the running spec and data unchanged. Restart the server with the edited file to use the new spec.

## Control API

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
