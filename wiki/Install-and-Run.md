# Install and run datathor

Run the demo with [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.11 or newer. It serves 200 tasks and 25 projects in memory. You don’t need a checkout or a JSON file.

```bash
uvx datathor serve --seed 42
```

```text
● Serving demo · Seed 42 · 225 rows · 2 entities

DASHBOARD  http://127.0.0.1:9999/_datathor
API BASE   http://127.0.0.1:9999/api/v1

Ctrl+C to stop
```

Open the **Dashboard** URL in your browser. Use **API base** for your client. The **Endpoints** tab handles authentication for you.
Select `GET /api/v1/tasks`, set **Page size** to `3` and choose **Send**. Choose **Next page** to request the next three tasks.

To [run your own mock](Control-the-Mock.md), paste a response in **Spec → From JSON** and choose **Run spec**.
To keep the mock, choose **Save current** in **Spec → Saved**. Choose **Restore demo** to return to the tasks API.

To try the HTTP calls, leave the demo running and skip to step 4.
To work from a spec file, stop the demo with `Ctrl+C` and follow steps 1 through 3.

## 1. Install the command

Install the CLI from [PyPI](https://pypi.org/project/datathor/). To upgrade an existing installation or switch from a GitHub wheel, run `uv tool install --upgrade datathor`.

```bash
uv tool install datathor
datathor version
```

Run `datathor --help` to list the commands. Use `datathor serve --help` to see the server defaults and examples.
Set `NO_COLOR=1` for plain help, startup messages and errors. Redirected output uses plain text automatically.

If your shell cannot find `datathor`, run `uv tool update-shell` and open a new terminal.
To repeat the demo with version `0.4.14`, run `uvx datathor==0.4.14 serve --seed 42`.

## 2. Create and check the spec

In a new directory, save a copy of the demo as `spec.json`. You can edit the fields, routes and token endpoint in this file.

```bash
datathor init --name demo --out spec.json
datathor validate spec.json
```

The validator counts `task.projectId` as one reference to `project.id`.

```text
ok: 2 entities, 3 endpoints, 1 reference, 0 warnings
```

For invalid JSON, check the line and column in the error. For a spec error, follow the field path.
For example, `entities.0.fields.email.type` points to the email field of the first entity.
If the type is `emaill`, change it to `email` and run `datathor validate spec.json` again.

By default, warnings leave the exit status at zero.
Use `datathor validate spec.json --strict` to fail a build on warnings.

## 3. Start the server

```bash
datathor serve spec.json --port 9999 --seed 42
```

If port 9999 is busy, use the retry command in the error message.
It keeps the spec and seed and uses `--port 0` to select a free port.

```bash
datathor serve --seed 42 --port 0 spec.json
```

Replace `9999` in the following requests with the port in the startup output.

Leave this terminal open. In the [dashboard](Control-the-Mock.md), use **Records** to inspect the data as a table or JSON.
The same spec, seed and package versions produce the same rows after a restart.

## 4. Get a token and read a task

Open a second terminal with Bash, curl and jq. Use it for the rest of the requests so the shell retains `$TOKEN`.

```bash
TOKEN=$(curl -fsS localhost:9999/oauth/token \
  -H 'Content-Type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -er '.access_token')

FIRST=$(curl -fsS 'localhost:9999/api/v1/tasks?page-size=2' \
  -H "Authorization: Bearer $TOKEN")
printf '%s\n' "$FIRST" | jq '.items[0] | {taskId, projectId, priority}'
```

With seed `42`, the first task has these values.

```json
{
  "taskId": "task-0001",
  "projectId": "project-0020",
  "priority": 5
}
```

Use the `projectId` from the response to check the reference. The command prints `true` for exactly one match.

```bash
PROJECT=$(printf '%s\n' "$FIRST" | jq -er '.items[0].projectId')
curl -fsS 'localhost:9999/api/v1/projects?page-size=100' \
  -H "Authorization: Bearer $TOKEN" \
  | jq -e --arg id "$PROJECT" '[.items[] | select(.id == $id)] | length == 1'
```

## 5. Trigger a rate limit

Set a fault on `/tasks`. Omit the `/api/v1` prefix when you name a fault path.

```bash
curl -fsS -o /dev/null localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/tasks","status":429,"retry_after":1,"times":2}'

for _ in 1 2 3; do
  curl -sS 'localhost:9999/api/v1/tasks?page-size=2' -H "Authorization: Bearer $TOKEN" \
    -o /dev/null -w '%{http_code}\n'
  sleep 1
done
```

The first two requests return `429` with `Retry-After: 1`. The third succeeds because the mock removes the fault after two uses.

```text
429
429
200
```

If all three requests return `401`, [get a new token](Authenticate-a-Client.md) and repeat only the loop.
The mock counts authenticated requests when it [applies a fault](Make-the-API-Fail.md).

Press `Ctrl+C` in the first terminal to stop the server. When you restart this spec, request a new token.

## Start a saved mock by name

Save a [sample response](Import-an-Artifact.md) as `response.json`. Try `{"items":[{"id":7,"online":true}]}`.

```bash
uvx datathor infer response.json --path /devices --save "Device inventory" --seed 42
uvx datathor serve --saved "Device inventory"
```

The first command saves the spec and seed locally. The second starts the mock. Request `GET /devices` to read the records.
After you stop the server, run the second command from any directory to start it again.
Use `--seed 0` with `serve` to change the seed for one run. The usual `--host` and `--port` options apply.

### Save a spec from a file or pipe

With the CLI installed, save the `spec.json` from step 2 or pipe a spec from another command.

```bash
datathor save "Task API" spec.json --seed 42
datathor init --collection devices | datathor save "Device API"
datathor list
```

Use `-` or omit the file to read standard input. Keep secrets out of specs.
The CLI and [dashboard](Control-the-Mock.md) use the same local library and spec limits.
If you set `DATATHOR_HOME`, use the same directory for both.

### Update a saved mock

Both save commands use seed `0` for new entries unless you set `--seed`.
Datathor ignores case and surrounding spaces in names. Quote names with spaces.
Use `--replace` to update an entry after editing its spec.

```bash
datathor save "Task API" spec.json --replace
```

This keeps the saved seed. Add `--seed` with a new value to change it.
The running mock keeps its current records. Restart it with `datathor serve --saved "Task API"` to load the update.

For scripts, `datathor list --json` returns an array of entries with `id`, `name`, `version`, `seed`, `endpoints` and `updated`.
Use the saved name from the list. It can differ from the spec name in the dashboard header.

## Start with your own collection

With the CLI installed, use `--collection` for list and lookup routes without authentication. This example serves 100 devices, ten per page.
Use a new output file. Start the collection name with an ASCII letter or digit. You can also use underscores and hyphens after the first character.

```bash
datathor init --collection devices --out devices.json
datathor validate devices.json --strict
datathor serve devices.json --port 9999 --seed 42
```

In the second terminal, read two devices and look up the first one by ID.

```bash
BASE=http://127.0.0.1:9999/api/v1/devices
FIRST=$(curl -fsS "$BASE?page-size=2" | jq -e '.items[0]')
ID=$(printf '%s\n' "$FIRST" | jq -er '.id')
curl -fsS "$BASE/$ID" | jq -e --argjson expected "$FIRST" '. == $expected'
```

The comparison prints `true` if the record at `/api/v1/devices/{id}` matches the first item.
Edit the fields in `devices.json` and restart the server to try a different response.

## Use another spec

- [Write a spec](Write-a-Spec.md) to change the starter data and routes.
- [Build a mock from API docs](Import-an-Artifact.md) with a sample response or a list of fields.
- [Compare examples](Compare-Examples.md) to choose a complete workflow from the repository.
- [Test a client](Test-a-Client.md) to run the mock in a test suite.

## Command reference

| Command | Result |
|---|---|
| `datathor init --out spec.json` | Write the starter spec. Omit `--out` for standard output. |
| `datathor init --collection devices --out devices.json` | Write a spec for one collection and its lookup route. |
| `datathor validate spec.json --strict` | Check the spec and return a nonzero status on warnings or errors. |
| `datathor serve --seed 42` | Run the demo and dashboard without a spec file. |
| `datathor serve spec.json --port 9999 --seed 42` | Run your API and dashboard. The default host is `127.0.0.1`. |
| `datathor infer response.json --path /devices --save "Device inventory"` | Create a named mock from a sample response. |
| `datathor save "Task API" spec.json` | Store a spec from a file. Use `-` for standard input. |
| `datathor list` | List saved specs without starting a server. Use `--json` for scripts. |
| `datathor serve --saved "Device inventory"` | Run the mock with its saved seed. |
| `datathor generate spec.json --out fixtures --seed 42` | Write one JSON file per entity. |
| `datathor infer response.json --path /tasks --out spec.json` | Create a spec with a GET route from a sample response. |
| `datathor import entities.json --out draft.json` | Write a draft spec and report gaps on standard error. |
| `datathor version` | Print the installed version. |
