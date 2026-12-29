# Changelog

## 0.4.0

Run the demo without a checkout or a spec file.

```bash
uvx https://github.com/Warkanlock/datathor/releases/download/v0.4.0/datathor-0.4.0-py3-none-any.whl serve --seed 42
```

Once the server starts, open the **Dashboard** URL printed in your terminal. To keep the CLI, stop the server with `Ctrl+C` and install the release.

```bash
uv tool install https://github.com/Warkanlock/datathor/releases/download/v0.4.0/datathor-0.4.0-py3-none-any.whl
```

- Start the demo with `datathor serve --seed 42`. Existing commands such as `datathor serve spec.json --seed 42` still work.
- Send requests from **Endpoints**, follow pages and copy the equivalent curl command. Use **Add fault** to schedule a failure on the selected route.
- Browse records as a table or JSON. Validate a draft in **Spec** without changing the running API.
- Check the seed and row count in the CLI output. Use **Overview** for counts by entity.
- Load the server and data generator only when a command needs them.

## 0.3.0

- Start a mock for any collection with `datathor init --collection devices`. Set the fields and routes in the JSON file.
- Use projects and tasks in the default starter. Switch between both collections in the seed preview.
- Replace the bundled connectors with tracker, directory, monitoring and library examples.
- Update scripts that read example paths or expect the old starter routes. Existing JSON specs still work.

## 0.2.1

- Use HTTPX2 and the current AnyIO portal API in the test client. The replay now runs without deprecation warnings.
- Fail the test suite and the installed replay on warnings.
- Show how to start a mock from JSON, inspect seeded records and schedule failures in the web UI.

## 0.2.0

- Schedule a fault before starting a client. Set `after` to skip matching requests and `times` to choose how often it fires.
- Compare a full HTTP sync with a generated fixture in the [client guide](wiki/Point-a-Connector-at-the-Mock.md).
- Reject dependency cycles and references that need records from an empty entity when loading the spec.
- Check all fixture destinations before writing. Reject linked files and attempts to replace an input file.
- Check the server process ID before running integration tests on a shared machine.
- Generate URLs under `.invalid` and use example domains for email. Refresh fixtures with those fields when upgrading.

## 0.1.0

First public release.

- Run local HTTP mocks with deterministic datasets, relationships, and seven pagination styles.
- Use the control panel to inspect rows, export specs, and inject failures.
- Validate specs with `--strict` to reject warnings in CI.
- Import a JSON entity list and review gaps before adding routes.
- Replay a rate limit in memory and compare the full sync.
