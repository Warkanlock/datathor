# Install and run datathor

Run a mock billing API from a JSON spec. Read the first invoice and look up its vendor.
Use Python 3.11 or newer, uv, curl and jq.

## 1. Install the command

```bash
uv tool install https://github.com/Warkanlock/datathor/releases/download/v0.2.1/datathor-0.2.1-py3-none-any.whl
datathor version
```

If your shell cannot find `datathor`, run `uv tool update-shell` and open a new terminal.

## 2. Create and check the spec

Use a new directory. The starter spec defines 25 vendors and 200 invoices.

```bash
datathor init --name billing --out spec.json
datathor validate spec.json
```

```text
ok: 2 entities, 3 endpoints, 1 reference, 0 warnings
```

Validation errors name the JSON path to fix. By default, warnings leave the exit status at zero.
Use `datathor validate spec.json --strict` to fail a build on warnings.

## 3. Start the server

```bash
datathor serve spec.json --port 9999 --seed 42
```

Leave this terminal open. Visit [the control panel](http://127.0.0.1:9999/_datathor)
to inspect the generated rows. The mock uses the same records for every request.

## 4. Get a token and read an invoice

Run the remaining commands in a second terminal. The starter spec uses a local token endpoint.

```bash
TOKEN=$(curl -fsS localhost:9999/oauth/token \
  -H 'Content-Type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -er '.access_token')

curl -fsS 'localhost:9999/api/v1/invoices?page-size=2' -H "Authorization: Bearer $TOKEN" \
  | jq '.items[0] | {invoiceId, vendorId, amount}'
```

With seed `42`, the first invoice has these values.

```json
{ "invoiceId": "inv-0001", "vendorId": "vendor-0003", "amount": "4515.42" }
```

Check that exactly one vendor has the ID on the invoice. The command prints `true` on success.

```bash
curl -fsS 'localhost:9999/api/v1/vendors?page-size=100' -H "Authorization: Bearer $TOKEN" \
  | jq -e '[.items[] | select(.id == "vendor-0003")] | length == 1'
```

## 5. Check a retry

Return a `429` for the next two authenticated invoice requests.

```bash
curl -fsS -o /dev/null localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/invoices","status":429,"retry_after":1,"times":2}'

for attempt in 1 2 3; do
  curl -sS 'localhost:9999/api/v1/invoices?page-size=2' -H "Authorization: Bearer $TOKEN" \
    -o /dev/null -w '%{http_code}\n'
  sleep 1
done
```

The requests return `429`, `429`, and `200`. The path in the fault omits the `/api/v1` prefix.
See [Make the API fail](Make-the-API-Fail.md) for other faults.

Press Ctrl+C in the first terminal to stop the server. Request a new token after each restart.

## Use another spec

- [Write a spec](Write-a-Spec.md) to change the starter data and routes.
- [Import an artifact](Import-an-Artifact.md) if you have a JSON file with an `entities` list.
- [Compare examples](Compare-Examples.md) to choose a complete workflow from the repository.
- [Test a client](Test-a-Client.md) to run the mock in a test suite.

## Command reference

| Command | Result |
|---|---|
| `datathor init --out spec.json` | Write the starter spec. Omit `--out` for standard output. |
| `datathor validate spec.json --strict` | Check the spec and return a nonzero status on warnings or errors. |
| `datathor serve spec.json --port 9999 --seed 42` | Run the API and control panel. The default host is `127.0.0.1`. |
| `datathor generate spec.json --out fixtures --seed 42` | Write one JSON file per entity. |
| `datathor import entities.json --out draft.json` | Write a draft spec and report gaps on standard error. |
| `datathor version` | Print the installed version. |
