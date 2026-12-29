# Test a task sync

Recover all 28 changed tasks after an HTTP `429` on page two. Keep the same cursor and timestamp filter on the retry.

## Replay the requests

Use a [project checkout](Change-datathor.md), Python 3.11 or newer and uv.
The [replay script](https://github.com/Warkanlock/datathor/blob/main/examples/retry.py) runs the client and mock in one process without opening a port.

```bash
uv sync --dev --locked
uv run --locked python examples/retry.py
```

The script prints the status and row count for each request after it checks every task in order.

```json
[
  {"status": 200, "rows": 10},
  {"status": 429, "rows": 0},
  {"status": 200, "rows": 10},
  {"status": 200, "rows": 8}
]
```

## Follow the requests

The [tracker example](Build-a-Tracker-Mock.md) generates 120 tasks with seed `42`. Of these, 28 have `updatedDate >= 2024-01-01T00:00:00Z`.

Get a token from `POST /connect/token`. Send this fault to `POST /_datathor/api/faults` before the first task request.

```json
{
  "path": "/tasks",
  "status": 429,
  "retry_after": 0,
  "after": 1
}
```

Send `updatedDate=2024-01-01T00:00:00Z` and `page-size=10` with each task request.
After page one, pass `pageInfo.nextPageCursor` as `page-cursor`. With `after` set to `1`, the fault skips the first task request.
`Retry-After: 0` lets the client retry immediately. Use a positive delay and a controlled clock to test retry timing.

| Request to `/api/v1/tasks` | HTTP | Rows | Client action |
|---|---|---|---|
| Page one | 200 | 10 | Save the cursor at `pageInfo.nextPageCursor` |
| Page two | 429 | 0 | Keep the cursor and cutoff. Read `Retry-After`. |
| Retry page two | 200 | 10 | Use the new cursor |
| Page three | 200 | 8 | Stop on the null cursor |

## Test your connector

Run the [regression test](https://github.com/Warkanlock/datathor/blob/main/tests/client/test_task_sync.py) before you adapt it.

```bash
uv run pytest -q tests/client/test_task_sync.py
```

Replace `walk_rows` with the sync method from your connector. Route each task request through the test client and record its status in `statuses`.
Keep these checks for the request sequence and task order.
The count can still be 28 if the client reads one task twice and skips another.

```python
expected = [row for row in dataset.of("task") if row["updatedDate"] >= CUTOFF]
assert statuses == [200, 429, 200, 200]
assert actual == expected
```

If your connector needs a URL, [run the mock over HTTP](Test-a-Client.md).

## Diagnose a failure

| Symptom | Check |
|---|---|
| Zero tasks | Check that the endpoint maps the timestamp with `gte`. |
| A repeated first page | Compare the cursor on the failed request with the cursor on the retry. |
| More than 28 rows | Check the cutoff on every request. |
| Fewer than 28 rows | Check that the retry uses the last successful cursor. Advance only after a complete response. |
| No rate limit | Set `after` to `1` before the first request. Check the path and the token. |

[Pagination](Pagination.md) · [Make the API fail](Make-the-API-Fail.md) · [Measure performance](Measure-Performance.md)
