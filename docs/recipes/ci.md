# Run datathor in continuous integration

Give each job a free local port and its own server. Run the client tests only after
`/_datathor/api/summary` responds. This route requires no token.

## Prepare the test project

Install datathor in the environment that runs your tests. The example assumes Bash,
curl, pytest, and a client that reads `API_BASE_URL` when it starts.
Change the variable name to match your client.

If you need a first spec, run `datathor init --name billing --out spec.json` once.
Save the spec with the tests. Configure the client to request a token at `/oauth/token`
and read invoices at `/api/v1/invoices` for this spec.

## Start and stop the server in one script

Save this script as `ci.sh` in the test project. Run it with `bash ci.sh`.

```bash
#!/usr/bin/env bash
set -euo pipefail

SPEC=${SPEC:-spec.json}
PORT=${PORT:-9999}
export API_BASE_URL="http://127.0.0.1:$PORT"
READY_URL="$API_BASE_URL/_datathor/api/summary"

datathor validate "$SPEC" --strict
datathor serve "$SPEC" --port "$PORT" --seed 42 &
SERVER=$!

stop_mock() {
  kill "$SERVER" 2>/dev/null || true
  wait "$SERVER" 2>/dev/null || true
}
trap stop_mock EXIT

for attempt in {1..100}; do
  if ! kill -0 "$SERVER" 2>/dev/null; then
    echo "datathor exited before it was ready" >&2
    exit 1
  fi
  if curl -fs --max-time 1 "$READY_URL" |
    python -c 'import json,sys; sys.exit(json.load(sys.stdin)["pid"] != int(sys.argv[1]))' "$SERVER" 2>/dev/null; then
    pytest tests/
    exit 0
  fi
  sleep 0.1
done

echo "datathor did not respond at $READY_URL" >&2
exit 1
```

The `--strict` flag makes validation fail on warnings. Without it, a valid spec can report warnings and exit successfully.
The script checks that the process ID in the response matches the server it started. The exit trap stops that process even if pytest fails.

For parallel jobs on the same machine, assign a distinct `PORT` to each job.
Use `SPEC` to select a different file.

```bash
PORT=10001 SPEC=spec.json bash ci.sh
```

## Run the script in GitHub Actions

This job assumes your project lists datathor and pytest as development dependencies in a locked uv project.
Add it under `jobs` in your workflow.

```yaml
contract-tests:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6
      with:
        persist-credentials: false
    - uses: astral-sh/setup-uv@20cfd1bf945f4377ade1205e4dbc17946fc9a30d # v10.0.1
    - run: uv sync --dev --locked
    - run: uv run --locked bash ci.sh
```

## Clear faults between tests

A pending fault can affect the next test. If your suite uses pytest and HTTPX2,
put this fixture in `tests/conftest.py`. Request `clear_faults` in each test that adds a fault.

```python
import os

import httpx2
import pytest


@pytest.fixture
def clear_faults():
    url = os.environ["API_BASE_URL"] + "/_datathor/api/faults"
    httpx2.delete(url).raise_for_status()
    yield
    httpx2.delete(url).raise_for_status()
```

| Symptom | Check |
|---|---|
| Address already in use | Assign an unused port before starting the job. |
| Server exits before the probe succeeds | Check the server log and run `datathor validate spec.json --strict`. |
| Client connects to the wrong URL | Set the client's base URL and token URL before the test process starts. |
| HTTP `401` after restart | Request a token from the new server. |
| A retry test sometimes passes on its first call | Give concurrent tests separate servers and check the fault path. |

For tests that can run in one Python process, see [Test a client](../../wiki/Test-a-Client.md).
