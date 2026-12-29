# Build your first mock API

Define a route in JSON, run it locally and read the same records on every test run.

## Define a route

Save this spec as `devices.json`. Each `GET /devices` request returns three devices with an ID and a region.

```json
{
  "name": "inventory",
  "entities": [
    {
      "name": "device",
      "count": 3,
      "fields": { "id": "string", "region": "country_code" }
    }
  ],
  "endpoints": [
    { "path": "/devices", "entity": "device" }
  ]
}
```

Change `count` to generate more devices. See [Write a spec](Write-a-Spec.md) to add fields or link records across routes.

## Run the server

Use Python 3.11 or newer and [uv](https://docs.astral.sh/uv/getting-started/installation/).
Run these commands in the directory that contains `devices.json`.

```bash
uv tool install https://github.com/Warkanlock/datathor/releases/download/v0.3.0/datathor-0.3.0-py3-none-any.whl
datathor validate devices.json --strict
datathor serve devices.json --port 9999 --seed 42
```

The CLI checks the full spec. With `--strict`, it also stops on warnings.
Keep the server on `127.0.0.1`. Anyone who can reach the [control panel](http://127.0.0.1:9999/_datathor) can change the mock.

## Read the records

Open a second terminal and request the collection.

```bash
curl -sS http://127.0.0.1:9999/devices
```

With the original spec and seed `42`, the response contains these records.

```json
{
  "items": [
    { "id": "device-0001", "region": "AT" },
    { "id": "device-0002", "region": "PH" },
    { "id": "device-0003", "region": "HN" }
  ]
}
```

Press `Ctrl+C` in the server terminal to stop the mock. Restart it with the same spec and seed to repeat the test.

## Test your client

| Task | Guide |
|---|---|
| Start with a sample API that requires a token | [Install and run](Install-and-Run.md) |
| Choose when to request another page | [Pagination](Pagination.md) |
| Compare all pages with a fixture | [Connect a client](Point-a-Connector-at-the-Mock.md) |
| Retry page two after a rate limit | [Test a task sync](Test-a-Task-Sync.md) |
| Add a delay or drop a connection | [Make the API fail](Make-the-API-Fail.md) |
| Run tests in Python or continuous integration | [Test a client](Test-a-Client.md) |
