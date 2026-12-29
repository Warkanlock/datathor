# Test an invoice sync

The mock returns HTTP `429` on the second page of an incremental sync.
Retry with the same cursor and timestamp filter. Advancing the cursor can skip invoices.
Dropping the filter can import invoices from before the cutoff.

## Run the test

Use Python 3.11 or newer, Git and uv. Run these commands from a checkout.

```bash
uv sync --dev --locked
uv run pytest -q tests/client/test_invoice_sync.py
```

The [test](https://github.com/Warkanlock/datathor/blob/main/tests/client/test_invoice_sync.py)
runs the client and mock in one process without opening a port.

## Follow the requests

The test uses the [ledger example](Build-a-Ledger-Mock.md) with seed `42`. Of 120 invoices, 24 have
`updatedDate >= 2024-01-01T00:00:00Z`. The test requests ten records at a time.

1. Get a token from `POST /connect/token`.
2. Before the first invoice request, send this fault with `POST` to `/_datathor/api/faults`.

```json
{"path":"/invoices","status":429,"retry_after":0,"after":1}
```

Send `updatedDate=2024-01-01T00:00:00Z` and `page-size=10` with each invoice request.
The fault uses the route without `/api/v1`. With `"after": 1`, the first request succeeds
and the mock returns `429` on the second. A `Retry-After` value of `0` lets the client retry immediately.
Use a positive delay and a controlled clock to test retry timing.

| Request to `/api/v1/invoices` | HTTP | Rows | Client action |
|---|---|---|---|
| Page one | 200 | 10 | Save the cursor at `pageInfo.nextPageCursor` |
| Page two | 429 | 0 | Keep the cursor and cutoff. Read `Retry-After`. |
| Retry page two | 200 | 10 | Use the new cursor |
| Page three | 200 | 4 | Stop on the null cursor |

## Check the result

Compare the invoices in order with the generated rows that meet the cutoff.
The count can still be 24 if the client reads one invoice twice and skips another.

```python
expected = [row for row in dataset.of("invoice") if row["updatedDate"] >= CUTOFF]
assert statuses == [200, 429, 200, 200]
assert actual == expected
```

To test your connector, replace the call to `walk_rows` with the connector's sync method.
Route its HTTP requests through the test client. Schedule the fault before the sync starts.
For clients that require a real socket, use [Test a client](Test-a-Client.md).

## Diagnose a failure

| Symptom | Check |
|---|---|
| Zero invoices | Check that the endpoint maps the timestamp with `gte`. |
| A repeated first page | Compare the cursor on the failed request with the cursor on the retry. |
| More than 24 rows | Check the cutoff on every request. |
| No rate limit | Set `after` to `1` before the first request. Check the path and the token. |

[Pagination](Pagination.md) · [Make the API fail](Make-the-API-Fail.md) · [Measure performance](Measure-Performance.md)
