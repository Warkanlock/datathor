# Make the API fail

Use a fault to test how your client handles a failed request. Start the
[starter spec](Install-and-Run.md) on port 9999 and run the commands in a second terminal.

## Return two rate limits

```bash
curl -fsS localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/invoices","status":429,"retry_after":1,"times":2}'
```

The server returns `201` when it adds the fault. The next two authenticated requests to
`/api/v1/invoices` return `429` with `Retry-After: 1`. The third request returns the usual page.
A failed authentication check leaves the fault pending.

To see the remaining uses, list the faults.

```bash
curl -fsS localhost:9999/_datathor/api/faults | jq '.faults'
```

If your test stops early, clear any unused faults before the next test.

```bash
curl -fsS -X DELETE localhost:9999/_datathor/api/faults
```

## Fail the second request

In the control panel, select **Faults**, choose `/invoices` and set **Skip first** and **Apply to next** to `1`.
Click **Add** before starting the client. The equivalent HTTP call is below.

```bash
curl -fsS localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/invoices","after":1,"status":429,"retry_after":1}'
```

The first matching call passes through. The second returns `429`. The third passes through.
The rule counts requests after authentication. A different route or a failed login leaves the count unchanged.
If your client sends requests in parallel, the first one to reach the rule counts first. Use one sequential client to target page two.

## Choose a failure

Send one JSON object per `POST` to `/_datathor/api/faults`.

| JSON body | What to test |
|---|---|
| `{"path":"/invoices","status":401}` | Check whether the client requests a new token. |
| `{"path":"/invoices","status":400,"body":{"error_code":"INVALID_REQUEST"}}` | Check whether the client reads the error code. |
| `{"path":"/invoices","mode":"slow","delay_ms":600}` | Set a shorter client timeout to test cancellation. |
| `{"path":"/invoices","mode":"close"}` | Read the body over HTTP. The server sends a `200` status and then breaks the connection. |
| `{"path":"/invoices","mode":"truncate","truncate_to":1}` | Request ten records and check that the client follows the cursor even after a short page. |

The `truncate` fault keeps the original pagination fields. If a page of ten records shrinks to one,
the cursor still points past all ten. The next page cannot restore the missing nine.
Use this fault to test how your client detects missing records.

## Fault fields

| Field | Meaning |
|---|---|
| `path` | Exact endpoint path in the spec, without `base_path`. Use `*` to match any data route. |
| `mode` | `status` by default. Other modes are `slow`, `close`, and `truncate`. |
| `after` | Number of matching calls to skip before the first failure. Defaults to `0`. |
| `times` | Number of calls that receive the fault. Defaults to `1`. The server removes the fault after its last use. |
| `status` | HTTP status for `status` mode. Defaults to `500`. |
| `body` | JSON object that replaces the default error body in `status` mode. |
| `retry_after` | Value of the `Retry-After` header in seconds. |
| `delay_ms` | Wait time in milliseconds before a normal response in `slow` mode. |
| `truncate_to` | Maximum rows to return in `truncate` mode. Defaults to zero. |

For a route with a path parameter, use the template, such as `/invoices/{invoiceId}`.
The server applies an exact match before a wildcard. If several faults match the same path, the oldest one runs first.
Only that rule counts a request, even when it skips the call. The list shows remaining counts for both `after` and `times`.

[Run an invoice sync](Test-an-Invoice-Sync.md) to verify a retry on page two.
