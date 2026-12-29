# Integration guides

Run a local mock API from JSON. Use the Python CLI to generate the same records on each run.
In the web UI, inspect a page of results or schedule a rate limit to test retries.

## Start a mock API

Use Python 3.11 or newer and uv. Run these commands in a new directory.

```bash
uv tool install https://github.com/Warkanlock/datathor/releases/download/v0.2.1/datathor-0.2.1-py3-none-any.whl
datathor init --name billing --out spec.json
datathor validate spec.json
datathor serve spec.json --port 9999 --seed 42
```

Open [the local control panel](http://127.0.0.1:9999/_datathor) to inspect the 200 invoices and 25 vendors.
Follow [Install and run](Install-and-Run.md) to get a token and read an invoice from a second terminal.

The mock keeps records in memory. Requests can read records and simulate failures.
The control panel requires no credentials. Keep the server on `127.0.0.1` and give each test job its own instance.

## Test an integration

| Goal | Guide |
|---|---|
| Find a spec for your test | [Compare examples](Compare-Examples.md) |
| Compare all pages with a fixture | [Point a connector at the mock](Point-a-Connector-at-the-Mock.md) |
| Check invoice references and nested lines | [Build a ledger mock](Build-a-Ledger-Mock.md) |
| Retry page two after a rate limit | [Test an invoice sync](Test-an-Invoice-Sync.md) |
| Add a delay, a short page, or a broken connection | [Make the API fail](Make-the-API-Fail.md) |
| Run tests in Python or continuous integration | [Test a client](Test-a-Client.md) |

## Define the API

- [Write a spec](Write-a-Spec.md) to define entities, fields, and endpoints.
- [Import an artifact](Import-an-Artifact.md) to start with a JSON list of entities and review the gaps.
- [Authenticate a client](Authenticate-a-Client.md) to configure a token request or an API key.
- [Pagination](Pagination.md) explains when to request another page for each style.
- [Control the mock](Control-the-Mock.md) to inspect the running spec and manage faults.

For development, see [the repository](https://github.com/Warkanlock/datathor),
[Change datathor](Change-datathor.md), and [Measure performance](Measure-Performance.md).
