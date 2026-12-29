# Point a connector at the mock

Use the library example to test a client that reads documents across several pages.
You need Python 3.11 or newer, uv, curl, jq, and a [project checkout](Change-datathor.md).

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

FIRST=$(curl -fsS 'localhost:9999/developer/v1/documents?page_size=3' -H "Authorization: Bearer $TOKEN")
printf '%s\n' "$FIRST" | jq '{next: .page.next, first: (.data[0] | {id, author_id, collection_id})}'
```

The first document has ID `doc-0001`. Follow the full URL in `page.next`.
It already includes the page size and position.

```bash
NEXT=$(printf '%s\n' "$FIRST" | jq -er '.page.next')
curl -fsS "$NEXT" -H "Authorization: Bearer $TOKEN" | jq -r '.data[].id'
```

Expect `doc-0004`, `doc-0005`, and `doc-0006`. Check the author reference on the first document.

```bash
AUTHOR_ID=$(printf '%s\n' "$FIRST" | jq -er '.data[0].author_id')
curl -fsS 'localhost:9999/developer/v1/authors?page_size=100' -H "Authorization: Bearer $TOKEN" \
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
A `401` means the client needs a token from the running mock.

## 4. Fail the second document request

Before the next sync, set a one-time `429` fault. Use a new client checkpoint so the sync starts on page one.

```bash
curl -fsS localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/documents","after":1,"status":429,"retry_after":1}'
```

Send one request at a time. The first document request succeeds. The second returns `429` with `Retry-After: 1`.
Check that the client waits one second and retries the same URL. At three documents per page, expect 40 successful requests and one `429`.

Use the control panel summary to check whether the mock is ready. Every authenticated document request counts toward the fault.

## 5. Catch a missing or repeated document

Before you transform the documents, save them in `actual.json` as one array in the order they arrived.
Generate the expected records from the same spec and seed. Use a fresh output directory.

```bash
EXPECTED=$(mktemp -d)
uv run datathor generate examples/connectors/library.json --seed 42 --out "$EXPECTED"
jq -e -s 'length == 2 and (.[0] | length) == 120 and .[0] == .[1]' "$EXPECTED/document.json" actual.json
```

The comparison prints `true` and exits with code zero when all fields and positions match.
This catches a repeated document even when the client still returns 120 records.

For a filtered sync with a cursor, see [Test a task sync](Test-a-Task-Sync.md).
