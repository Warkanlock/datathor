# Changelog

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
