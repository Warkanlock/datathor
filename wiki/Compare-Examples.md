# Compare examples

Choose a fictional workflow by the behavior you want to test. Each file in
[`examples/connectors/`](https://github.com/Warkanlock/datathor/tree/main/examples/connectors)
defines its own routes and generates synthetic data.

| Spec | Test case | What to check |
|---|---|---|
| [`ledger.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/ledger.json) | Read changed invoices | Keep the cutoff and cursor on a retry. Compare each invoice's lines with its sub-collection. |
| [`treasury.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/treasury.json) | Switch pagination styles | Read transfers by cursor, transactions by page number, and balances as one array. |
| [`expenses.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/expenses.json) | Search over HTTP `POST` | Keep the method on page two. Read both collections and single records under `data`. |
| [`cards.json`](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/cards.json) | Follow a full URL | Read bills under `data`. Follow `page.next` until it is null. |

## Inspect a spec before you connect

From the repository root, print each endpoint's method, full path, and pagination style.
The first line gives the token path and the response key for the access token.

```bash
jq -r '
  .base_path as $base |
  (["POST", .auth.token_path, (.auth.token_field // "access_token")]),
  (.endpoints[] | [(.method // "GET"), ($base + .path), (.pagination.style // "none")])
  | @tsv
' examples/connectors/treasury.json
```

Use `auth.token_path` as written. Add `base_path` only to the data routes.
The [authentication guide](Authenticate-a-Client.md) explains how to get a token.

## Choose the next request

| Example route | Where to find the next page |
|---|---|
| Ledger invoices | Send `pageInfo.nextPageCursor` as `page-cursor`. Keep `updatedDate` on every request. |
| Treasury transfers | Send `page_after` as `page`. |
| Treasury transactions | Start at `page_num=0` and add one until a short page arrives. |
| Expenses search | Send `pagination.endCursor` as `after` while `pagination.hasNextPage` is true. |
| Cards bills | Use the URL in `page.next` once. It already includes the page size and position. |

An unpaginated route returns the whole collection. Treasury balances use a bare array.
Expenses tag groups wrap the array in `data`. The [pagination guide](Pagination.md)
covers all seven styles.

## Choose a starting point

- [Build a ledger mock](Build-a-Ledger-Mock.md) to explore invoice references and nested lines.
- [Point a connector at the mock](Point-a-Connector-at-the-Mock.md) to read bills over HTTP.
- [Test an invoice sync](Test-an-Invoice-Sync.md) to repeat a failed request without losing records.
- [Write a spec](Write-a-Spec.md) to change field types, routes, and response shapes.
