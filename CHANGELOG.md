# Changelog

## 0.2.1

- Use HTTPX2 and the current AnyIO portal API in the test client. The invoice replay now runs without deprecation warnings.
- Fail the test suite and the installed invoice replay on warnings.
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
- Replay a rate limit in memory and compare the full invoice sync.
