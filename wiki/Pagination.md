# Pagination

Each endpoint has its own `pagination` object. For example, the
[treasury spec](Compare-Examples.md) has cursors for transfers, page numbers for transactions,
and a single array of balances.

## Choose a style

| Style | Next request | Stop when |
|---|---|---|
| `cursor` | Send the token at `envelope.cursor` as `param`. | The token is null. |
| `page` | Increase the page number by one. | The page has fewer rows than the effective size. |
| `offset` | Add the number of rows read to the first index. | The page has fewer rows than the effective size. |
| `last_item_id` | Send the last row's ID as `param`. | The flag at `envelope.has_more` is false. |
| `next_url` | Follow the full URL at `envelope.next_url`. It includes the query. | The URL is null. |
| `next_route` | Follow the returned path. It already includes `base_path`. | The path is null. |
| `none` | No next request. | The first response arrives. |

## Configure an endpoint

This endpoint reads invoices from `items`. The client sends the value at
`pageInfo.nextPageCursor` in the next request's `page-cursor` parameter.

```json
{
  "path": "/invoices",
  "entity": "invoice",
  "envelope": {"items": "items", "cursor": "pageInfo.nextPageCursor"},
  "pagination": {
    "style": "cursor",
    "param": "page-cursor",
    "size_param": "page-size",
    "default_size": 100,
    "max_size": 1000
  }
}
```

Keep each cursor with its original route and filters. Send the complete token unchanged.
An invalid token or an unknown last item ID gives HTTP `400`.

For `next_route`, set `pagination.next_route` to a path such as `/payments/query/{cursor}`.
Declare a matching endpoint for that path. Use `envelope.cursor` or `envelope.next_url`
to specify where the response carries the path.

## Stop on a short page for page numbers and offsets

The first page number or row index is `page_base`. Set it to `0` or `1`.
A missing, invalid, or nonpositive size uses `default_size`. So does an endpoint without `size_param`.
The effective size is the smaller of a positive request and `max_size`.

| Rows | Requested size | Maximum | Page lengths |
|---:|---:|---:|---|
| 47 | 100 | 10 | 10, 10, 10, 10, 7 |
| 40 | 10 | 10 | 10, 10, 10, 10, 0 |

Compare the number of returned rows with the effective size.
If the last page is full, request the next page. An empty page ends the sequence.

## Try the payments example

Use a [project checkout](Change-datathor.md). The payments spec serves the same 47 records with all seven styles.

```bash
uv run datathor serve examples/pagination-styles.json --port 9999 --seed 42
```

Run these requests in a second terminal with curl and jq. This spec accepts a static bearer token.

```bash
curl -fsS 'localhost:9999/v2/payments/cursor?limit=5' -H 'Authorization: Bearer demo' | jq '.pageInfo'
curl -fsS 'localhost:9999/v2/payments/offset?startIndex=1&count=5' -H 'Authorization: Bearer demo' | jq 'keys'
curl -fsS 'localhost:9999/v2/payments/next-url?page_size=5' -H 'Authorization: Bearer demo' | jq '.page.next'
```

The cursor response gives the next token. The offset response includes `Resources` and `totalResults`.
Request `startIndex=6` to read the second offset page. The third response gives a complete URL.

## Check every page

Compare the records in order with the generated dataset. A row count alone misses a duplicate that replaces a missing record.
The Python helpers `walk_pages` and `walk_rows` follow the rules above.
[The invoice sync test](Test-an-Invoice-Sync.md) shows how to keep a filter when a request fails.

## Set a request limit

The Python client stops after 200 requests by default. Set `ceiling` on `walk_pages` or `walk_rows` for a longer walk.
For example, 200 rows at one row per offset page need `ceiling=201` to include the final empty page.
