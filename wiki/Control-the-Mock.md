# Control the mock

After [installing datathor](Install-and-Run.md), run `datathor serve --seed 42` for the built-in demo
or `datathor serve spec.json --seed 42` for your own spec. Once the server starts, open the **Dashboard** URL printed in your terminal.

The server reserves `/_datathor` for the control panel and its API.
Anyone who can reach this port can inspect data and add faults.
Keep the default host `127.0.0.1` and use a separate server per test job.

## Send a request

The dashboard opens on **Endpoints**. Search by path, entity name or HTTP method.
If the search finds no matches, clear it to see all routes.
If the spec has no endpoints, open **Records** to inspect the generated data.

1. Select a route on the left. In the demo, choose `GET /api/v1/tasks`. For a route with a path parameter, enter an ID from **Records**.
2. Set **Page size** if the route supports it. The dashboard starts with up to three rows. Use **Query string** for filters defined by your spec.
3. Choose **Send**. The dashboard handles authentication and shows the JSON under **Response**.
4. Choose **Next page** or **Previous** to request another page. In the demo, a page size of three takes you from `task-0001` on the first page to `task-0004` on the second.

Open **cURL** and choose **Copy** before or after sending to run the same request in a terminal.
The demo command uses `jq` to read the token.

To retry a page, choose **Add fault**. The dashboard fills in the current endpoint.
Add a single `429` with **Retry-After (s)** set to `1`. Return to **Endpoints** and choose **Send**.
After the `429`, wait one second and choose **Send** again to repeat the same URL.
Open **Faults** to inspect or clear [pending faults](Make-the-API-Fail.md).

## Check the running server

Check the seed in the header. **Overview** shows entity counts, authentication settings and warnings.
In a second terminal, check the seed and the active routes with the control API.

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

In **Records**, select an entity and switch between **Table** and **JSON** to see up to 25 rows per page.
To request just two rows from the control API, use the entity name `task`. The data route uses the plural `/tasks`.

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

## Build a spec from a response

1. Open **Spec → From JSON**. Paste a response from your API docs or keep the example.
2. Set the GET path and record count. Use **Read from** to choose a list inside the response.
3. Review the preview. Choose **Edit spec** to adjust the fields or **Run spec** to start the mock.
4. In **Endpoints**, choose **Send** for the first request. With the example, `GET /devices` returns ten devices under `items`.

The sample stays in your browser tab. **Run spec** sends the generated spec to the local server.
Every client on this port now uses the new routes. The seed stays the same. Check the base URL in the header before you update your client.

## Save and switch specs

1. Open **Spec → Saved** and choose **Save current** to keep the running mock.
2. Enter a name such as `Device inventory` and choose **Save**. Use 1 to 80 printable characters. Names must be unique regardless of case.
3. In **From JSON** or **Editor**, choose **Save** to store another spec without changing the running mock.
4. Open **Saved** to compare names, seeds and endpoint counts. Choose **Run** to switch mocks on the same port.

Datathor generates fresh records with the saved seed.
After you stop the server, use `datathor list` to find saved names.
Run `datathor serve --saved "Device inventory"` to start that mock directly.

Choose **Edit** to open a copy in the editor. Save under a new name or confirm replacement of the existing entry.
To remove an entry, choose **Delete** and confirm. Changing or deleting a saved spec leaves the active mock running.

Dashboard saves use the active seed. To keep a saved seed when editing, run that entry first.
To [save a spec from the terminal](Install-and-Run.md), run `datathor save "Device copy" spec.json`.
The library excludes the sample, generated records, issued tokens and pending faults.
The first save creates `~/.datathor/specs.sqlite3`. The same user can access saved specs from other working directories and ports.
To use a separate library, set `DATATHOR_HOME` to the same directory for the dashboard and CLI.

## Restore the original mock

Choose **Restore** in the header. The button shows `demo`, the original spec name for a file, or the saved name for `--saved`.
Each temporary mock starts with its own records and no tokens or pending faults.
Restoring the original mock brings back its records, tokens and pending faults.

## Limits

To save or switch specs in the dashboard, start `datathor serve` on a loopback address such as `127.0.0.1`.
Anyone with dashboard access on that port can read or change the library. Keep secrets out of specs.

The CLI and dashboard can save a UTF-8 spec up to 1 MiB with at least one endpoint.
The estimated maximum must fit within 250,000 values, including list items and fields in embedded records.
Limit entity names and slug prefixes to 1,024 characters each. Set numeric ID widths to 1,024 digits or fewer.

For a larger spec, download the file and run this command in the download directory.

```bash
datathor serve spec.json --port 0
```

Use the new API base URL from the terminal. You can also [build a spec in the CLI](Import-an-Artifact.md).

## Check and export a spec

In **Spec → Editor**, choose **Load current spec** or paste a draft.
Choose **Validate spec** to check the draft without changing the running API. After validation, choose **Download spec.json** to export a file.
**Run spec** checks the draft and starts the mock. If validation or generation fails, the current mock stays active.

To save the active spec to a new file, use the control API. The export preserves bare and wrapped responses for single records.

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

## Control API

If the control API returns `403`, check that the dashboard uses the same scheme, host and port as the mock.

For `run`, `restore` and all `specs` routes, set `X-Datathor-Revision` to `runtime.revision` from the latest summary.
For writes to these routes, send `Content-Type: application/json` and an `Origin` header that matches the local server.
The browser supplies `Origin` automatically. After a `409`, check the active mock and refresh the saved list before retrying.

| Route | Result |
|---|---|
| `GET /_datathor` | Open the control panel. |
| `GET /_datathor/api/summary` | Read the seed, entity counts, endpoints, authentication settings, and warnings. |
| `GET /_datathor/api/records/{entity}` | Read up to 50 rows with `limit` and `offset`. |
| `GET /_datathor/api/spec` | Export the current spec as JSON. |
| `POST /_datathor/api/validate` | Check a JSON spec. |
| `POST /_datathor/api/run` | Send the spec as JSON to switch mocks. |
| `POST /_datathor/api/restore` | Send `{}` to resume the original mock. |
| `GET /_datathor/api/faults` | List pending faults and their remaining uses. |
| `POST /_datathor/api/faults` | [Add a fault](Make-the-API-Fail.md). |
| `DELETE /_datathor/api/faults` | Clear all pending faults on this server. |

### Saved specs API

Use the `id` and `version` from the latest list of saved specs. For a draft, send `spec` as a string containing JSON.
Omit `spec` to save the running mock. Both options use the active seed.
For example, post `{"name":"Devices"}` to `/_datathor/api/specs` to save the active mock.
To run version 1 of this entry, post `{"version":1}` to its `run` route.

| Route | Result |
|---|---|
| `GET /_datathor/api/specs` | Read the `specs` array. Each entry has `id`, `name`, `version`, `seed`, `endpoints` and `updated`. |
| `POST /_datathor/api/specs` | Send `name` and an optional `spec` to create an entry. |
| `GET /_datathor/api/specs/{id}` | Read the entry with its `spec` text. |
| `PUT /_datathor/api/specs/{id}` | Send `version`, `name` and an optional `spec` to replace the entry. |
| `DELETE /_datathor/api/specs/{id}` | Send `version` to delete the entry. |
| `POST /_datathor/api/specs/{id}/run` | Send `version` to run the spec with its saved seed. |
