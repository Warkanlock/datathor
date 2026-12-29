# Compare examples

The four specs in [`examples/connectors/`](https://github.com/Warkanlock/datathor/tree/main/examples/connectors)
define fictional APIs. Choose one to test your client with synthetic data.

| Spec | Test case | What to check |
|---|---|---|
| [`tracker.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/tracker.json) | Read changed tasks | Keep the cutoff and cursor on a retry. Compare each task's comments with its sub-collection. |
| [`monitoring.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/monitoring.json) | Switch pagination styles | Read jobs by cursor, events by page number, and metrics as one array. |
| [`directory.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/directory.json) | Search over HTTP `POST` | Use `POST` again on page two. Read both collections and single records under `data`. |
| [`library.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/library.json) | Follow a full URL | Read documents under `data`. Follow `page.next` until it is null. |

## Inspect a spec before you connect

From the repository root, print each endpoint's method, full path, and pagination style.
The first line gives the token path and the response key for the access token.

```bash
jq -r '
  .base_path as $base |
  (["POST", .auth.token_path, (.auth.token_field // "access_token")]),
  (.endpoints[] | [(.method // "GET"), ($base + .path), (.pagination.style // "none")])
  | @tsv
' examples/connectors/monitoring.json
```

Use `auth.token_path` as written. Add `base_path` only to the data routes.
The [authentication guide](Authenticate-a-Client.md) explains how to get a token.

## Choose the next request

| Example route | Where to find the next page |
|---|---|
| Tracker `/tasks` | Send `pageInfo.nextPageCursor` as `page-cursor`. Keep `updatedDate` on every request. |
| Monitoring `/jobs` | Send `page_after` as `page`. |
| Monitoring `/events` | Start at `page_num=0`. Increase the page number by one until you receive a short page. |
| Directory `POST /v1/events:search` | Send `pagination.endCursor` as `after` while `pagination.hasNextPage` is true. |
| Library `/documents` | Follow each URL in `page.next` as given. It includes the page size and position. |

An unpaginated route returns the whole collection. The monitoring endpoint `/metrics/current` returns a bare array.
The directory endpoint `/v0/tag-groups` wraps the array in `data`. The [pagination guide](Pagination.md)
covers all seven styles.

## Choose a starting point

- [Build a tracker mock](Build-a-Tracker-Mock.md) to check task references and nested comments.
- [Point a connector at the mock](Point-a-Connector-at-the-Mock.md) to read documents over HTTP.
- [Test a task sync](Test-a-Task-Sync.md) to repeat a failed request without losing records.
- [Write a spec](Write-a-Spec.md) to change field types, routes, and response shapes.
