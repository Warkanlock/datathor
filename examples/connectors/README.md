# Connector examples

These four specs describe fictional APIs. Run a spec to test how your client handles
authentication, pagination, and nested records.

| Spec | Token route | What to test |
|---|---|---|
| [`ledger.json`](ledger.json) | `POST /connect/token` | Compare the lines on each invoice with the records from its lines route. Follow the cursor in `pageInfo.nextPageCursor`. |
| [`treasury.json`](treasury.json) | `POST /api/v1/authentication/login` | Read the token from `token`. Use a cursor for transfers and page numbers for transactions. |
| [`expenses.json`](expenses.json) | `POST /oauth/token` | Search accounting entries with `POST`. Read the records from `data`. |
| [`cards.json`](cards.json) | `POST /developer/v1/token` | Read the refresh token from the token response. Follow `page.next` to get the next page of bills. |

The specs mark example enum values with `"unconfirmed": true`. Check that they match the values your client expects.

## Serve the Ledger example

Run these commands from the repository root.

```bash
datathor validate examples/connectors/ledger.json
datathor serve examples/connectors/ledger.json --port 9999 --seed 42
```

In a second terminal, get a token and request two invoices.

```bash
TOKEN=$(curl -fsS -X POST localhost:9999/connect/token \
  -H 'content-type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -r .access_token)

curl -fsS 'localhost:9999/api/v1/invoices?page-size=2' -H "Authorization: Bearer $TOKEN" \
  | jq '{count: (.items | length), cursor: .pageInfo.nextPageCursor}'
```

Use the cursor as the `page-cursor` parameter on the next request.
See [Build a Ledger mock](../../wiki/Build-a-Ledger-Mock.md) for the complete example.

## Import an entity list

Run `datathor import` on the hand-written entity list in [`ledger-entities.json`](ledger-entities.json).
It describes `payer_entity`, `invoice`, and `invoice_line`.

```bash
datathor import examples/connectors/ledger-entities.json --name ledger > skeleton.json
datathor validate skeleton.json
```

The skeleton has ten scalar fields across the three entities. It has no endpoints or
authentication settings. The importer sends a gap report and route suggestions to standard
error. See [Import an artifact](../../wiki/Import-an-Artifact.md) for the input format.

Compare the skeleton with `ledger.json`. The complete spec has 11 entities and 14 endpoints.
For example, it defines `totalAmount` as an object and embeds `invoice_line` records in
`invoice.lines`. It also includes accounts, tax codes, and payments.

| Gap | What to check |
|---|---|
| `id field` | Set the primary key. The importer defaults to `id` and adds a string field if the key is missing. |
| `field type` | Replace the string default for a missing or unknown type. |
| `format inference` | Review formats that the importer infers from names. The complete spec uses `iso_datetime` for `updatedDate`. |
| `nested object shape` | Define the fields inside objects and arrays, such as `totalAmount` and `lines`. |
| `usable fields` | Add a scalar field to each entity the importer skipped. |
| `relationship target` | Use `{"ref": "payer_entity.id"}` for `payerEntityId` to link each invoice to a payer. |
| `enum values` | List the allowed values for a field such as `status`. |
| `field nullability` | Set `nullable` on fields that can contain `null`. |
| `endpoint routes` | Add the path and method for each request. |
| `response envelope` | Set the path to records and any pagination fields in the response. |
| `pagination style` | Specify how to request the next page of each collection. |
| `auth handshake` | Configure the token route and expiry if the client uses authentication. |
