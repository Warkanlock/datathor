# Build a Ledger mock

Import three entities, compare the result with a complete spec, and run a local invoice API.
The Ledger example uses synthetic records. You need `datathor`, `curl`, and `jq`.
Run the commands from the repository root.

## Import the entity list

```bash
datathor import examples/connectors/ledger-entities.json --name ledger > skeleton.json
datathor validate skeleton.json
```

The [entity list](Import-an-Artifact.md) describes a payer, an invoice, and an invoice line.
`datathor import` writes ten scalar fields to `skeleton.json`. It lists fields to review
and suggests routes on standard error.

Inspect the invoice in the skeleton.

```bash
jq '.entities[] | select(.name == "invoice") | .fields' skeleton.json
```

```json
{
  "id": "string",
  "invoiceNumber": "string",
  "payerEntityId": "string",
  "status": "string",
  "updatedDate": "iso_date"
}
```

The importer omits `totalAmount` and `lines` because their types do not describe the nested fields.
The skeleton has no endpoints or authentication settings.

## Compare the complete spec

Open `examples/connectors/ledger.json`. This spec has 11 entities and 14 endpoints.
The extra entities include payees, accounts, tax codes, and payments.

Compare these invoice fields with the skeleton.

| Field | Definition in the complete spec |
|---|---|
| `id` | The entity sets `"id_format": "numeric:25"` for a 25-digit string. |
| `payerEntityId` | `{"ref": "payer_entity.id"}` selects an existing payer. |
| `status` | An `enum` limits the example to `PENDING_APPROVAL`, `APPROVED`, and `PAID`. |
| `updatedDate` | `iso_datetime` includes a time. The importer inferred `iso_date` from the name. |
| `totalAmount` | An object holds the decimal amount as a string and a separate currency code. |
| `lines` | `{"embed": "invoice_line", "count": [1, 4], "cap": 100}` adds one to four lines per invoice until the total reaches 100. Later invoices have no lines. |

The spec defines the collection under `endpoints`. The server adds the base path `/api/v1`.

```json
{
  "path": "/invoices",
  "entity": "invoice",
  "envelope": {
    "items": "items",
    "cursor": "pageInfo.nextPageCursor",
    "has_more": "pageInfo.hasNextPage"
  },
  "pagination": {
    "style": "cursor",
    "param": "page-cursor",
    "size_param": "page-size",
    "default_size": 100
  },
  "filters": { "updatedDate": "updatedDate:gte", "status": "status" }
}
```

To request the next page, send `pageInfo.nextPageCursor` as `page-cursor`.
The `gte` filter includes records at or after the timestamp in `updatedDate`.

## Start the server

```bash
datathor validate examples/connectors/ledger.json
# ok: 11 entities, 14 endpoints, 9 references, 0 warnings

datathor serve examples/connectors/ledger.json --port 9999 --seed 42
# serving ledger on http://127.0.0.1:9999   ui: http://127.0.0.1:9999/_datathor
# seed 42, 332 rows across 11 entities
```

Keep the server running. Use a second terminal for the remaining commands.

## Get a token

```bash
AUTH=$(curl -fsS -X POST localhost:9999/connect/token \
  -H 'content-type: application/json' -d '{"grant_type":"client_credentials"}')
TOKEN=$(jq -r .access_token <<< "$AUTH")
jq '{token_type, expires_in}' <<< "$AUTH"
```

```json
{ "token_type": "Bearer", "expires_in": 3600 }
```

The server returns `401` for tokens it did not issue.

## Read an invoice

```bash
INVOICE=$(curl -fsS 'localhost:9999/api/v1/invoices?page-size=1' \
  -H "Authorization: Bearer $TOKEN" | jq '.items[0]')
jq '{id, invoiceNumber, status, payerEntityId, totalAmount, lines: (.lines | length)}' <<< "$INVOICE"
```

```json
{
  "id": "0000000000000000000000001",
  "invoiceNumber": "chair-pick-remember",
  "status": "PAID",
  "payerEntityId": "0000000000000000000000001",
  "totalAmount": { "amount": "7124.95", "currency": "YER" },
  "lines": 2
}
```

Check that the invoice points to a payer in the collection.

```bash
PAYER=$(jq -r .payerEntityId <<< "$INVOICE")
curl -fsS 'localhost:9999/api/v1/payer-entities?page-size=100' -H "Authorization: Bearer $TOKEN" \
  | jq -e --arg payer "$PAYER" 'any(.items[]; .id == $payer)'
# true
```

The separate lines route uses `"from_embed": "invoice.lines"` to return the same lines as the invoice.
The server returns `404` for an unknown invoice ID.

```bash
curl -fsS 'localhost:9999/api/v1/invoices/0000000000000000000000001/lines?page-size=2' \
  -H "Authorization: Bearer $TOKEN" | jq '.items[0] | {id, quantity, unitPrice, totalAmount}'
```

```json
{ "id": "0000000000000000000000001", "quantity": "10.79", "unitPrice": "68.81", "totalAmount": "5398.82" }
```

The generator draws the prices, quantities, and totals independently.
Use these fields to test the response format. The totals can differ from the sum of the lines.

## Filter the collection

A page size of 200 fits all 120 invoices. Compare the count before and after you apply the `updatedDate` filter.

```bash
curl -fsS 'localhost:9999/api/v1/invoices?page-size=200' -H "Authorization: Bearer $TOKEN" \
  | jq '.items | length'
# 120

curl -fsS 'localhost:9999/api/v1/invoices?page-size=200&updatedDate=2024-01-01T00:00:00Z' \
  -H "Authorization: Bearer $TOKEN" | jq '.items | length'
# 24
```

## Test a retry

Set a fault so the mock returns `429` with `Retry-After: 1` for the next two authenticated invoice requests.

```bash
curl -fsS -X POST localhost:9999/_datathor/api/faults \
  -H 'content-type: application/json' \
  -d '{"path":"/invoices","status":429,"retry_after":1,"times":2}'

for attempt in 1 2 3; do
  curl -sS -o /dev/null -w '%{http_code}\n' 'localhost:9999/api/v1/invoices' \
    -H "Authorization: Bearer $TOKEN"
  sleep 1
done
```

The responses have status codes `429`, `429`, and `200`. To test your client's retry
logic, set the fault again and run the client.

See [Make the API fail](Make-the-API-Fail.md) for other faults and
[Pagination](Pagination.md) for the page formats.
