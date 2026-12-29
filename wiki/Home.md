# Build your first mock API

Build and test an integration without calling the live API. Use the demo below or [draft a spec from the API docs](Import-an-Artifact.md) for your own client.

Start a local API with 200 tasks and 25 projects. The demo uses [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.11 or newer. You can run it without a checkout or a JSON file.

```bash
uvx datathor serve --seed 42
```

Once the server starts, open the **Dashboard** URL printed in your terminal. In **Endpoints**, choose `GET /api/v1/tasks`, set **Page size** to `3` and choose **Send**.
Choose **Next page** to move from `task-0001` to `task-0004`, then **Previous** to return to the first page.

[Explore the dashboard](Control-the-Mock.md) or press `Ctrl+C` to stop the demo before you start your own API.

## Define a route

To serve your own data, save this spec as `devices.json`. Each `GET /devices` request returns three devices with an ID and a region.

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

Install the CLI once from [PyPI](https://pypi.org/project/datathor/). Run the last two commands in the directory that contains `devices.json`.

```bash
uv tool install datathor
datathor validate devices.json --strict
datathor serve devices.json --port 9999 --seed 42
```

With `--strict`, validation fails on warnings as well as errors.
Keep the server on `127.0.0.1`. Anyone who can reach the dashboard can read records and add faults.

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
| Get a token and request a task from the demo | [Install and run](Install-and-Run.md) |
| Choose when to request another page | [Pagination](Pagination.md) |
| Compare all pages with a fixture | [Connect a client](Point-a-Connector-at-the-Mock.md) |
| Retry page two after a rate limit | [Test a task sync](Test-a-Task-Sync.md) |
| Add a delay or drop a connection | [Make the API fail](Make-the-API-Fail.md) |
| Run tests in Python or continuous integration | [Test a client](Test-a-Client.md) |
