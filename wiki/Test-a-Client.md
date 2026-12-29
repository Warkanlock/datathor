# Test a client

Test a client in Python, connect it to a local server or check how it reads JSON files.

| What to test | Use |
|---|---|
| Authentication, pagination or a retry in Python | `TestClient` with a new app for each test |
| A client that needs a URL, or a dropped connection | A local server on a dedicated port |
| How your client parses individual records | JSON fixtures from `datathor generate` |

## Run a test in one process

Use a [project checkout](Change-datathor.md). Run these commands from the repository root.

```bash
uv sync --dev --locked
uv run datathor init --name demo --out spec.json
uv run datathor validate spec.json --strict
```

Save this example as `test_demo.py` beside `spec.json`. The test follows a cursor and checks both pages against the generated data.

```python
from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import load


def test_first_two_task_pages() -> None:
    spec = load("spec.json")
    dataset = generate(spec, seed=42)
    with TestClient(build_app(spec, dataset)) as client:
        response = client.post("/oauth/token", json={"grant_type": "client_credentials"})
        response.raise_for_status()
        client.headers["Authorization"] = "Bearer " + response.json()["access_token"]

        first = client.get("/api/v1/tasks", params={"page-size": 2})
        first.raise_for_status()
        cursor = first.json()["pageInfo"]["nextPageCursor"]
        assert cursor

        second = client.get(
            "/api/v1/tasks", params={"page-size": 2, "page-cursor": cursor}
        )
        second.raise_for_status()
        expected = dataset.of("task")
        assert first.json()["items"] == expected[:2]
        assert second.json()["items"] == expected[2:4]
```

Run the test.

```bash
uv run pytest -q test_demo.py
```

Expect one passing test. To test your client, pass it the test transport and replace the direct requests with its calls.
Keep the generated rows as the expected result. Create a new app for each test to isolate tokens and faults.

## Run a client over HTTP

1. Start `uv run datathor serve spec.json --port 9999 --seed 42`.
2. Poll `http://127.0.0.1:9999/_datathor/api/summary` until it returns `200`.
3. Set the client's base URL to `http://127.0.0.1:9999` before the client starts.
4. Get a token at `/oauth/token` and send it with each task request.
5. Run the tests. [Clear pending faults](Make-the-API-Fail.md) between tests that share a server.
6. Stop the server when the suite exits, including after a test failure.

The [continuous integration recipe](https://github.com/Warkanlock/datathor/blob/main/docs/recipes/ci.md)
includes a Bash script, a GitHub Actions job, and a pytest fixture for fault cleanup.
Give each parallel job its own port.

## Use static records

Generate fixtures in a fresh directory. The command replaces existing files with matching names.

```bash
uv run datathor generate spec.json --out tests/fixtures --seed 42
```

The starter spec produces `project.json` and `task.json`. Each file contains an array.
Each task has a `projectId` that matches an `id` in `project.json`. Use jq to check both counts and all references.

```bash
jq -es '
  (.[0] | map(.id)) as $projects |
  ($projects | length) == 25 and (.[1] | length) == 200 and
  ([.[1][].projectId] - $projects | length) == 0
' tests/fixtures/project.json tests/fixtures/task.json
```

The command prints `true` when every task has a project.

To check a retry after a rate limit on page two, [run the task sync example](Test-a-Task-Sync.md).
