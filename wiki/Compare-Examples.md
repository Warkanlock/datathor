# Compare examples

Choose a [connector spec](https://github.com/Warkanlock/datathor/tree/main/examples/connectors) that matches how your client requests the next page.
Each spec defines its own token path, routes and response fields.

| Spec | Test case | What to check |
|---|---|---|
| [`tracker.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/tracker.json) | Read changed tasks | Keep the cutoff and cursor on a retry. Compare each task's comments with its sub-collection. |
| [`monitoring.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/monitoring.json) | Switch pagination styles | Read jobs by cursor, events by page number, and metrics as one array. |
| [`directory.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/directory.json) | Search over HTTP `POST` | Use `POST` again on page two. Read both collections and single records under `data`. |
| [`library.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/library.json) | Follow a full URL | Read documents under `data`. Follow `page.next` until it is null. |

## Inspect a spec before you connect

Run this command from a [project checkout](Change-datathor.md) with jq.
The first line gives the token path and access token field. Each subsequent line shows one endpoint and its pagination style.

```bash
jq -r '
  .base_path as $base |
  (["POST", .auth.token_path, (.auth.token_field // "access_token")]),
  (.endpoints[] | [(.method // "GET"), ($base + .path), (.pagination.style // "none")])
  | @tsv
' examples/connectors/monitoring.json
```

The monitoring example returns the access token in `token`. Use `auth.token_path` as written and add `base_path` only to data routes.
See [Authenticate a client](Authenticate-a-Client.md) for token requests.

## Read the next page

| Example route | Where to find the next page |
|---|---|
| Tracker `/tasks` | Send `pageInfo.nextPageCursor` as `page-cursor`. Keep `updatedDate` on every request. |
| Monitoring `/jobs` | Send `page_after` as `page`. |
| Monitoring `/events` | Start at `page_num=0`. Increase the page number by one until you receive a short page. |
| Directory `POST /v1/events:search` | Send `pagination.endCursor` as the query parameter `after` while `pagination.hasNextPage` is true. |
| Library `/documents` | Follow each URL in `page.next` as given. It includes the page size and position. |

An unpaginated route returns the whole collection. The monitoring endpoint `/metrics/current` returns a bare array.
The directory endpoint `/v0/tag-groups` wraps the array in `data`. The [pagination guide](Pagination.md)
covers all seven styles.

## Test a paginated POST

Start the directory mock in one terminal.

```bash
uv run --locked datathor serve examples/connectors/directory.json --port 9999 --seed 42
```

In a second terminal, request two events per page. Pass the cursor in the query string on the second `POST`.

```bash
BASE=http://127.0.0.1:9999
TOKEN=$(curl -fsS "$BASE/oauth/token" -H 'Content-Type: application/json' \
  -d '{"grant_type":"client_credentials"}' | jq -er '.access_token')
SEARCH="$BASE/v1/events:search?limit=2"
FIRST=$(curl -fsS -X POST "$SEARCH" -H "Authorization: Bearer $TOKEN")
CURSOR=$(printf '%s\n' "$FIRST" | jq -er '.pagination.endCursor | @uri')
SECOND=$(curl -fsS -X POST "$SEARCH&after=$CURSOR" -H "Authorization: Bearer $TOKEN")
printf '%s\n' "$FIRST" "$SECOND" \
  | jq -es '[.[].data[].id] | length == 4 and (unique | length == 4)'
```

The check prints `true` for four distinct events. If the second page repeats the first, check the request URL.
The mock reads `after` from the query string and ignores the request body.

## Related guides

- [Build a tracker mock](Build-a-Tracker-Mock.md) to check task references and nested comments.
- [Point a connector at the mock](Point-a-Connector-at-the-Mock.md) to read documents over HTTP.
- [Test a task sync](Test-a-Task-Sync.md) to repeat a failed request without losing records.
- [Write a spec](Write-a-Spec.md) to change field types, routes, and response shapes.
