# Pagination

Set `pagination` separately for each endpoint. The [treasury spec](Compare-Examples.md)
uses cursors for transfers and page numbers for transactions. It returns all balances in one array.

## Choose a style

| Style | Next request | Stop when |
|---|---|---|
| `cursor` | Send the token at `envelope.cursor` as `param`. | The token is null. |
| `page` | Increase the page number by one. | The page has fewer rows than the effective size. |
| `offset` | Add the number of rows on this page to the current offset. | The page has fewer rows than the effective size. |
| `last_item_id` | Send the last row's ID as `param`. | The flag at `envelope.has_more` is false. |
| `next_url` | Follow the full URL at `envelope.next_url`. It includes the query. | The URL is null. |
| `next_route` | Follow the returned path. It already includes `base_path`. | The path is null. |
| `none` | No next request. | The first response arrives. |

## Configure an endpoint

The `/invoices` endpoint returns invoices in `items`. To get the next page,
send `pageInfo.nextPageCursor` as the `page-cursor` query parameter.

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

Send the cursor unchanged with the same route and filters.
The server returns HTTP `400` for an invalid cursor or an unknown last item ID.

For `next_route`, set `pagination.next_route` to a path such as `/payments/query/{cursor}`.
Declare a matching endpoint for that path. Use `envelope.cursor` or `envelope.next_url`
to specify where the response carries the path.

## Stop on a short page for page numbers and offsets

The first page number or row index is `page_base`. Set it to `0` or `1`.
The server uses `default_size` if the request omits the size or sends an invalid, zero, or negative value.
It also uses `default_size` when the endpoint has no `size_param`.
For a positive request size, the server caps the page at `max_size`.

| Rows | Requested size | Maximum | Page lengths |
|---|---|---|---|
| 47 | 100 | 10 | 10, 10, 10, 10, 7 |
| 40 | 10 | 10 | 10, 10, 10, 10, 0 |

Stop when you receive fewer rows than the effective page size. In the second example,
all four pages are full, so the client makes a fifth request and receives an empty page.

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
[The invoice sync test](Test-an-Invoice-Sync.md) shows how to keep a filter when a request fails.

## Set a request limit

By default, `walk_pages` and `walk_rows` raise `RuntimeError` if they need more than 200 page requests.
Set `ceiling` to a higher value for larger collections.
For example, 200 rows at one row per offset page need `ceiling=201` to include the final empty page.
