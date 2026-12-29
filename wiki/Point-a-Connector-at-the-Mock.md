# Point a connector at the mock

Use the cards example to test a client that reads bills across several pages.
You need Python 3.11 or newer, uv, curl, jq, and a [project checkout](Change-datathor.md).

## 1. Serve the cards example

Run these commands from the repository root.

```bash
uv sync --dev --locked
uv run datathor serve examples/connectors/cards.json --port 9999 --seed 42
```

Keep this terminal open. The mock listens on `127.0.0.1`. Use test settings for your client
and leave any live credentials out of the test.

## 2. Check two pages

Open a second terminal. Get a token and request three bills.

```bash
TOKEN=$(curl -fsS localhost:9999/developer/v1/token \
  -H 'Content-Type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -er '.access_token')

FIRST=$(curl -fsS 'localhost:9999/developer/v1/bills?page_size=3' -H "Authorization: Bearer $TOKEN")
printf '%s\n' "$FIRST" | jq '{next: .page.next, first: (.data[0] | {id, vendor_id, amount})}'
```

The first bill has ID `bill-0001`. The response includes a full URL for the next page.
Use the URL as given. It already includes the page size and position.

```bash
NEXT=$(printf '%s\n' "$FIRST" | jq -er '.page.next')
curl -fsS "$NEXT" -H "Authorization: Bearer $TOKEN" | jq -r '.data[].id'
```

Expect `bill-0004`, `bill-0005`, and `bill-0006`. Check the vendor reference on the first bill.

```bash
VENDOR_ID=$(printf '%s\n' "$FIRST" | jq -er '.data[0].vendor_id')
curl -fsS 'localhost:9999/developer/v1/vendors?page_size=100' -H "Authorization: Bearer $TOKEN" \
  | jq -e --arg id "$VENDOR_ID" '[.data[] | select(.id == $id)] | length == 1'
```

The check prints `true` if exactly one vendor matches.

## 3. Configure the client

Set these values in the test configuration before the client starts.

| Setting | Value |
|---|---|
| Base URL | `http://127.0.0.1:9999` |
| Token request | `POST /developer/v1/token` |
| Token fields | `access_token`, `refresh_token`, and `expires_in` |
| First bill request | `GET /developer/v1/bills?page_size=3` |
| Authorization header | `Bearer <access_token>` |
| Records | `data` |
| Next request | Follow `page.next` until it is null. Send the authorization header on each request. |

Run the client once. Expect 120 distinct bills. Compare the first two pages with the curl results.
A `401` means the client needs a token from the running mock.

## 4. Test the retry

Add a fault before the next run.

```bash
curl -fsS localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/bills","status":429,"retry_after":1,"times":2}'
```

The next two authenticated bill requests return `429` with `Retry-After: 1`.
Check that the client waits, retries the same URL, and still reads all 120 bills.
For a failure partway through a collection, see [Test an invoice sync](Test-an-Invoice-Sync.md).
