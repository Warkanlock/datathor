# Pagination

Choose a pagination style for each collection. The `pagination` object names the request parameters.
The `envelope` object tells your client where to find rows and the next page.

## Read two pages

The [events spec](https://github.com/Warkanlock/datathor/blob/main/examples/pagination-styles.json) serves the same 47 records through seven routes.
Start the server from a [project checkout](Change-datathor.md).

```bash
uv run --locked datathor serve examples/pagination-styles.json --port 9999 --seed 42
```

In a second terminal, request five events. This spec accepts a static bearer token.

```bash
FIRST=$(curl -fsS 'localhost:9999/v2/events/cursor?limit=5' -H 'Authorization: Bearer demo')
printf '%s\n' "$FIRST" | jq '{ids: [.items[].id], totalCount, pageInfo}'
```

```json
{
  "ids": ["evt-0001", "evt-0002", "evt-0003", "evt-0004", "evt-0005"],
  "totalCount": 47,
  "pageInfo": { "nextPageCursor": "NTo5MGUzYmExOA" }
}
```

Read the token from `pageInfo.nextPageCursor`. Send it unchanged as `cursor` with the same page size and filters.

```bash
CURSOR=$(printf '%s\n' "$FIRST" | jq -er '.pageInfo.nextPageCursor')
curl -fsSG localhost:9999/v2/events/cursor -H 'Authorization: Bearer demo' \
  --data-urlencode "cursor=$CURSOR" --data-urlencode 'limit=5' \
  | jq '[.items[].id]'
```

The second page starts at `evt-0006` and ends at `evt-0010`.
At five events per page, the tenth response contains two records and a null cursor.

## Retry page two

A client can return 47 events and still lose one if it saves another twice.
Use datathor to interrupt the second request. Compare the result with the records datathor generates from the same seed.

### Serve the events

[Install datathor](Install-and-Run.md) and [download the events spec](https://blog.ignaciobrasca.com/datathor/pagination-styles.json).
Use a new directory for this test. Put the JSON file there and open two terminals in that directory.

Start the mock in the first terminal. This example uses port `9998` so the quickstart can keep running.

```bash
datathor validate pagination-styles.json --strict
datathor serve pagination-styles.json --seed 42 --port 9998
```

### Return a 429 once

Run this command in the second terminal just before you start your client.
The rule skips the first matching request and rejects the next one. A test request on this route counts too.

```bash
curl -fsS http://127.0.0.1:9998/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/events/cursor","status":429,"after":1,"times":1,"retry_after":1}'
```

| Client setting | Value |
|---|---|
| First request | `GET http://127.0.0.1:9998/v2/events/cursor?limit=10` |
| Request header | `Authorization: Bearer demo` on every page |
| Records | Append `items` to one array in the order received. |
| Next page | Send `pageInfo.nextPageCursor` as `cursor`. Keep `limit=10`. |
| On a 429 | Wait one second as `Retry-After` specifies. Repeat the same URL. |
| Last page | Stop when `pageInfo.nextPageCursor` is null. |

Save the array as `actual.json`. Keep all fields and omit the page wrappers.

### Try the sync with curl

If you already saved your client's output, skip this step. This Bash example writes `actual.json`.
Set the rate limit once per run. The `--retry 1` option lets curl repeat the failed request.

```bash
(
  set -e
  url=http://127.0.0.1:9998/v2/events/cursor
  next=()
  while true; do
    page=$(curl -fsSG --retry 1 "$url" -H 'Authorization: Bearer demo' \
      --data-urlencode 'limit=10' "${next[@]}")
    jq -c '.items[]' <<< "$page"
    cursor=$(jq -r '.pageInfo.nextPageCursor // empty' <<< "$page")
    [ -n "$cursor" ] || break
    next=(--data-urlencode "cursor=$cursor")
  done
) | jq -s . > actual.json
```

Expect six requests. The second returns `429`. Curl can print this error before the retry succeeds. The five successful responses contain 10, 10, 10, 10 and 7 events.

### Compare every event

Run the check in the second terminal. Use the same spec, seed and datathor installation as the server.

```bash
expected=$(mktemp -d)
datathor generate pagination-styles.json --seed 42 \
  --out "$expected"
jq -es 'length == 2 and .[0] == .[1]' \
  "$expected/event.json" actual.json
```

`true` means all 47 events match in order. The command exits with code 1 on a mismatch.
If it prints `false`, check the boundary after `evt-0010`. The first event after the retry must be `evt-0011`.

## Choose a style

| Style | Next request | Stop when |
|---|---|---|
| `cursor` | Send the token at `envelope.cursor` as `param`. | The token is null. |
| `page` | Increase the page number by one. | The page has fewer rows than the effective size. |
| `offset` | Add the number of rows on this page to the current offset. | The page has fewer rows than the effective size. |
| `last_item_id` | Send the last row's ID as `param`. | The flag at `envelope.has_more` is false. |
| `next_url` | Follow the full URL at `envelope.next_url`, including its query. | The URL is null. |
| `next_route` | Follow the returned path. Send the page size and filters again. | The path is null. |
| `none` | Read the whole collection in one request. | The first response arrives. |

An invalid cursor or an unknown last item ID returns `400`. If a request fails, keep the position from the last successful page.
[The task sync test](Test-a-Task-Sync.md) checks that a retry also keeps the filter.

## Configure an endpoint

This entry in `endpoints` defines the cursor route from the events spec.

```json
{
  "path": "/events/cursor",
  "entity": "event",
  "envelope": {
    "items": "items",
    "cursor": "pageInfo.nextPageCursor",
    "total": "totalCount"
  },
  "pagination": {
    "style": "cursor",
    "param": "cursor",
    "size_param": "limit",
    "default_size": 10
  }
}
```

`param` names the position in the request. `size_param` names the page size.
The server returns ten events when the request omits `limit`. It counts all matching events in `totalCount` before pagination.

For `next_route`, set `pagination.next_route` to a template such as `/events/query/{cursor}`.
Declare a second endpoint for that path. Give both endpoints the same pagination and response settings.
Use `envelope.cursor` or `envelope.next_url` to hold the path. The returned path already includes `base_path`.

## Compare an offset with a next URL

These requests use the same server. The first route counts rows from one.
The second route puts the next position in the URL.

```bash
curl -fsS 'localhost:9999/v2/events/offset?startIndex=1&count=5' -H 'Authorization: Bearer demo' \
  | jq '{ids: [.Resources[].id], totalResults}'
curl -fsS 'localhost:9999/v2/events/next-url?page_size=5' -H 'Authorization: Bearer demo' \
  | jq -r '.page.next'
```

For the offset route, request `startIndex=6&count=5` next.
For the URL route, use the returned URL as it stands. It already contains `page_size=5` and `start=6`.

## Stop on a short page

For `page` and `offset`, set `page_base` to the first page number or row index, either `0` or `1`.
Compare the row count with the size the server uses.

- A missing, invalid, zero or negative size selects `default_size`.
- A positive size cannot exceed `max_size`. The server reduces larger requests to this limit.
- An endpoint without `size_param` always uses `default_size`.

| Matching rows | Requested size | Maximum | Page lengths |
|---|---|---|---|
| 47 | 100 | 10 | 10, 10, 10, 10, 7 |
| 40 | 10 | 10 | 10, 10, 10, 10, 0 |

In the first case, stopping at fewer than 100 rows loses 37 events.
In the second case, all four pages are full. The client needs a fifth request to receive the empty page.

## Check every record

A duplicate can replace a missing row without changing the total. Compare each collection with the generated records in order.

Save this test as `test_pages.py` in the project root. It runs in memory, so you can stop the server.

```python
from fastapi.testclient import TestClient

from datathor.client import walk_rows
from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import load


def test_all_event_routes():
    spec = load("examples/pagination-styles.json")
    dataset = generate(spec, seed=42)
    with TestClient(build_app(spec, dataset)) as client:
        client.headers["Authorization"] = "Bearer demo"

        def get(request):
            response = client.get(request.url, params=request.params or None)
            response.raise_for_status()
            return response.json()

        for endpoint in spec.endpoints:
            if endpoint.path_params:
                continue
            rows = walk_rows(spec, endpoint, get, size=5)
            assert rows == dataset.of("event"), endpoint.path
```

```bash
uv run --locked pytest -q test_pages.py
```

The test starts from each of the seven collection routes. It follows `/events/query/{cursor}` only when a response supplies the path.

By default, `walk_pages` and `walk_rows` raise `RuntimeError` after 200 requests if another page remains.
Include the final empty page in `ceiling`. For 200 rows at one row per offset page, use `ceiling=201`.
