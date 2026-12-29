# Integration guides

Test pagination and retries against a local mock API. Define routes in JSON, generate seeded data with the Python CLI and trigger rate limits from the web UI.

## Start a mock API

Use Python 3.11 or newer and uv. Run these commands in a new directory.

```bash
uv tool install https://github.com/Warkanlock/datathor/releases/download/v0.3.0/datathor-0.3.0-py3-none-any.whl
datathor init --name demo --out spec.json
datathor validate spec.json
datathor serve spec.json --port 9999 --seed 42
```

Open [the local control panel](http://127.0.0.1:9999/_datathor) to inspect the 200 tasks and 25 projects.
[Install and run](Install-and-Run.md) shows how to request a token and read a task.
To use your own resource name, try `datathor init --collection devices --out devices.json`.

The mock keeps records in memory. Requests can read records and simulate failures.
The control panel requires no credentials. Keep the server on `127.0.0.1` and give each test job its own instance.

## Test an integration

| Goal | Guide |
|---|---|
| Find a spec for your test | [Compare examples](Compare-Examples.md) |
| Compare all pages with a fixture | [Point a connector at the mock](Point-a-Connector-at-the-Mock.md) |
| Check task references and nested comments | [Build a tracker mock](Build-a-Tracker-Mock.md) |
| Retry page two after a rate limit | [Test a task sync](Test-a-Task-Sync.md) |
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
