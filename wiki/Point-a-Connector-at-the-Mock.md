# Point a connector at the mock

Read all 120 documents from the library example. Interrupt page two and verify that the client recovers every document in order.

Use Python 3.11 or newer, uv, curl, jq and a [project checkout](Change-datathor.md).

## 1. Serve the library example

Run these commands from the repository root.

```bash
uv sync --dev --locked
uv run datathor serve examples/connectors/library.json --port 9999 --seed 42
```

Keep this terminal open. The mock listens on `127.0.0.1`. Use only test settings and credentials.

## 2. Check two pages

Open a second terminal. Get a token and request three documents.

```bash
TOKEN=$(curl -fsS localhost:9999/developer/v1/token \
  -H 'Content-Type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -er '.access_token')

FIRST=$(curl -fsS 'localhost:9999/developer/v1/documents?page_size=3' \
  -H "Authorization: Bearer $TOKEN")
printf '%s\n' "$FIRST" \
  | jq '{next: .page.next, first: (.data[0] | {id, author_id, collection_id})}'
```

With seed `42`, jq shows these fields from the first document and the URL for page two.

```json
{
  "next": "http://localhost:9999/developer/v1/documents?page_size=3&start=4",
  "first": {
    "id": "doc-0001",
    "author_id": "aut-0001",
    "collection_id": "col-0002"
  }
}
```

Follow `page.next` as given. The URL includes the page size and position.

```bash
NEXT=$(printf '%s\n' "$FIRST" | jq -er '.page.next')
curl -fsS "$NEXT" -H "Authorization: Bearer $TOKEN" | jq -r '.data[].id'
```

Expect `doc-0004`, `doc-0005`, and `doc-0006`. Check the author reference on the first document.

```bash
AUTHOR_ID=$(printf '%s\n' "$FIRST" | jq -er '.data[0].author_id')
curl -fsS 'localhost:9999/developer/v1/authors?page_size=100' \
  -H "Authorization: Bearer $TOKEN" \
  | jq -e --arg id "$AUTHOR_ID" '[.data[] | select(.id == $id)] | length == 1'
```

The check prints `true` if exactly one author matches.

## 3. Configure the client

Set these values in the test configuration before the client starts.

| Setting | Value |
|---|---|
| Base URL | `http://127.0.0.1:9999` |
| Token request | `POST /developer/v1/token` |
| Token fields | `access_token`, `refresh_token`, and `expires_in` |
| First document request | `GET /developer/v1/documents?page_size=3` |
| Authorization header | `Bearer <access_token>` |
| Records | `data` |
| Next request | Follow `page.next` until it is null. Send the authorization header on each request. |

Run the client once. Expect 120 distinct documents. Compare the first two pages with the curl results.
If page two returns `401`, check that the client sends its token when it follows an absolute URL.

## 4. Fail the second document request

Use a fresh client checkpoint so the sync starts on page one. Add this fault immediately before the sync.

```bash
curl -fsS localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/documents","after":1,"status":429,"retry_after":1}'
```

Send one request at a time. The first document request succeeds. The second returns `429` with `Retry-After: 1`.
Check that the client waits one second and retries the same URL. At three documents per page, expect 40 successful requests and one `429`.

Check readiness with [the control panel summary](Control-the-Mock.md). A separate request to `/documents` can consume the fault before the client starts.

## 5. Catch a missing or repeated document

Save the unmodified documents as a single JSON array in `actual.json`. Preserve their arrival order and omit the page wrappers.
Run this comparison from the repository root with the same spec and seed as the mock.

```bash
EXPECTED=$(mktemp -d)
uv run datathor generate examples/connectors/library.json --seed 42 --out "$EXPECTED"
jq -e -s 'length == 2 and (.[0] | length) == 120 and .[0] == .[1]' \
  "$EXPECTED/document.json" actual.json
```

The comparison prints `true` and exits with code zero when all fields and positions match.
If the comparison fails, find the first differing position. The output uses zero-based indexes.

```bash
jq -s '.[0] as $expected | .[1] as $actual |
  first(range(0; ([$expected, $actual] | map(length) | max)) as $i |
    select($expected[$i] != $actual[$i]) |
    {index: $i, expected: $expected[$i].id, actual: $actual[$i].id})' \
  "$EXPECTED/document.json" actual.json
```

Equal IDs at that position mean a field changed. Different IDs can indicate a skipped or repeated page.

For a filtered sync with a cursor, see [Test a task sync](Test-a-Task-Sync.md).
