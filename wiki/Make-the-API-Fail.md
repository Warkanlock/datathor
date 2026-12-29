# Make the API fail

Return a rate limit on a specific request, delay a response, shorten a page or drop the connection.

Run the [starter spec](Install-and-Run.md) on port `9999`. Use a second terminal with curl and jq.

## Return HTTP 429 twice

Add a fault with `POST /_datathor/api/faults`. Use the path from the spec and omit the `/api/v1` prefix.

```bash
curl -fsS localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/tasks","status":429,"retry_after":1,"times":2}'
```

The server returns `201` when it adds the fault. Read the counters before you send a task request.

```bash
curl -fsS localhost:9999/_datathor/api/faults \
  | jq '.faults[] | {path, status, after, times}'
```

The new rule starts with two uses. Each authenticated task request reduces `times` by one.

```json
{
  "path": "/tasks",
  "status": 429,
  "after": 0,
  "times": 2
}
```

Get a token and request the same page three times. A failed authentication check leaves the fault pending.

```bash
TOKEN=$(curl -fsS localhost:9999/oauth/token \
  -H 'Content-Type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -er '.access_token')
for attempt in 1 2 3; do
  curl -sS 'localhost:9999/api/v1/tasks?page-size=2' -H "Authorization: Bearer $TOKEN" \
    -o /dev/null -w '%{http_code}\n'
  sleep 1
done
```

The first two requests return `429` with `Retry-After: 1`. The third returns `200`.
If you stop early, clear all pending faults on this server before the next test.

```bash
curl -fsS -X DELETE localhost:9999/_datathor/api/faults
```

## Fail the second request

In the [control panel](Control-the-Mock.md), open **Faults** and select `/tasks`.
Choose **HTTP status** and enter `429`. Set **Skip first** and **Apply to next** to `1`.
Select **Add fault** before starting the client.

The equivalent curl command adds a single rule. Use one method per test.

```bash
curl -fsS localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/tasks","after":1,"status":429,"retry_after":1}'
```

Only the second authenticated task request returns `429`. The order can vary with parallel requests.
To make page two fail, send one request at a time.

## Choose a failure

Send one JSON object per `POST` to `/_datathor/api/faults`.

| JSON body | What to test |
|---|---|
| `{"path":"/tasks","status":401}` | Check whether the client requests a new token. |
| `{"path":"/tasks","status":400,"body":{"error_code":"INVALID_REQUEST"}}` | Check whether the client reads the error code. |
| `{"path":"/tasks","mode":"slow","delay_ms":600}` | Set a shorter client timeout to test cancellation. |
| `{"path":"/tasks","mode":"close"}` | Read the body over HTTP. The server sends a `200` status and then breaks the connection. |
| `{"path":"/tasks","mode":"truncate","truncate_to":1}` | Request ten records and check that the client follows the cursor even after a short page. |

The `truncate` fault keeps the original pagination fields. If the mock returns one row from a page of ten,
the cursor still points past all ten. Check whether your client detects the nine missing rows.

## Fault fields

| Field | Meaning |
|---|---|
| `path` | Exact endpoint path in the spec, without `base_path`. Use `*` to match any data route. |
| `mode` | `status` by default. Other modes are `slow`, `close`, and `truncate`. |
| `after` | Nonnegative integer. Skip this many matching requests before the first failure. Defaults to `0`. |
| `times` | Positive integer. Apply the fault this many times, then remove it. Defaults to `1`. |
| `status` | HTTP status for `status` mode. Defaults to `500`. |
| `body` | JSON object that replaces the default error body in `status` mode. |
| `retry_after` | Delay in seconds for the `Retry-After` header in `status` mode. Use `0` for an immediate retry. |
| `delay_ms` | Wait time in milliseconds before a normal response in `slow` mode. |
| `truncate_to` | Maximum rows to return in `truncate` mode. Defaults to zero. |

## Diagnose a fault

| Symptom | What to check |
|---|---|
| `400` when adding a fault | Read `known_paths` for an unknown route or `problems` for invalid fields. Use `/tasks/{taskId}` for a lookup. |
| The counters stay unchanged | Confirm that authentication succeeds. Check for an older rule with the same path. |
| A wildcard rule stays pending | An exact path takes priority over `*`, even when the exact rule skips the request. |
| The fault disappears | The mock removes a rule after its last use. Check for requests from other clients or the control panel. |

[Run a task sync](Test-a-Task-Sync.md) to verify a retry on page two.
