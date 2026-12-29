# Example specs

Each spec defines a fictional API. Run the invoice example with seed `42` to reproduce the same synthetic records.
Use Python 3.11 or newer and uv. Run the commands from the repository root.

```bash
uv sync --dev --locked
uv run datathor validate examples/minimal.json --strict
uv run datathor serve examples/minimal.json --port 9999 --seed 42
```

Open [the local control panel](http://127.0.0.1:9999/_datathor).
Select an invoice and check its `vendorId` against the `vendor` rows.
The `lines` array and `/api/v1/invoices/{invoiceId}/lines` contain the same records.

## Pick a spec

| File | What to test |
|---|---|
| [`minimal.json`](minimal.json) | References, nested lines, and a cursor under `pageInfo` |
| [`pagination-styles.json`](pagination-styles.json) | Seven ways to read the same payments |
| [`ledger.json`](connectors/ledger.json) | Invoice filters, nested amounts, and retries |
| [`treasury.json`](connectors/treasury.json) | Transfers by cursor, transactions by page number, and balances in a bare array |
| [`expenses.json`](connectors/expenses.json) | Search requests over `POST` and single records under `data` |
| [`cards.json`](connectors/cards.json) | Refresh tokens and a full URL for the next page of bills |

[`ledger-entities.json`](connectors/ledger-entities.json) is input for `datathor import`.
The [import guide](../wiki/Import-an-Artifact.md) explains how to turn the entity list into a spec and review the gaps.

## Compare page responses

Stop the previous server with Ctrl+C. Start the payments example.

```bash
uv run datathor serve examples/pagination-styles.json --port 9999 --seed 42
```

Use curl and jq in another terminal. Each request reads five payments.

```bash
curl -fsS 'localhost:9999/v2/payments/cursor?limit=5' -H 'Authorization: Bearer demo' | jq '.pageInfo'
curl -fsS 'localhost:9999/v2/payments/offset?startIndex=1&count=5' -H 'Authorization: Bearer demo' | jq 'keys'
curl -fsS 'localhost:9999/v2/payments/next-url?page_size=5' -H 'Authorization: Bearer demo' | jq '.page.next'
```

The first response gives a cursor and the third gives a full URL.
For the offset request, use `startIndex=6` to get the next five payments.
See [Pagination](../wiki/Pagination.md) for the next request and stop condition for each style.
