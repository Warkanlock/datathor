# Changelog

## 0.4.14

- The quickstart shows how to fail the second request once, retry it and build a mock from a sample JSON response.
- The package description now matches the landing page.

## 0.4.13

- Create a named mock from a sample with `datathor infer response.json --path /devices --save "Device inventory"`.
- Save an existing spec with `datathor save "Device inventory" spec.json` or pipe the spec into `datathor save "Device inventory"`.
- Both commands require `--replace` to update an existing entry. Use `--seed` to set or change its seed.

## 0.4.12

- Run `datathor list` to see the specs you saved in the dashboard. Use `--json` for scripts.
- Start a mock by name with `datathor serve --saved "Device inventory"`. It uses the saved seed unless you pass `--seed`.

## 0.4.11

- Save a draft, a spec from a sample response or the running mock. Each entry includes the active seed.
- Open **Spec → Saved** to run, edit or delete a spec. You can switch mocks on the same port, even after a restart.
- The first save creates `~/.datathor/specs.sqlite3`. Set `DATATHOR_HOME` to use a different directory.

## 0.4.10

- Choose **Run spec** in **Spec → From JSON** or **Editor** to switch APIs on the same port with the same seed.
- Choose **Restore demo** to resume the demo with its original records, tokens and pending faults. For a custom mock, the button shows its name.
- Changes stay in memory. If datathor cannot run the spec, the current API keeps serving requests.

## 0.4.9

- Run `datathor infer response.json --path /tasks --out spec.json` to create a mock API from a sample response. You can also pipe JSON into the command.
- In the dashboard, choose **Spec** then **From JSON**. Paste a response, select the records and download the spec or edit it before saving.
- Both options work offline. The mock generates new values for the fields in your sample.

## 0.4.8

- If a port is busy, `datathor serve` prints a retry command that selects a free port and keeps your spec, host and seed.
- Invalid JSON errors show the file, line and column. Spec errors identify each field and suggest a correction for common type mistakes.
- The CLI prints errors to standard error with the same header as `--help`. Use `NO_COLOR=1` for plain text.

## 0.4.7

- `datathor serve` shows the dashboard URL first, followed by the API base URL. The header matches `--help`.
- The URLs appear once the server listens. With `--port 0`, they include the port that the system chose.
- Narrow terminals show each URL below its label. Redirect output or set `NO_COLOR=1` to keep the three plain lines.

## 0.4.6

- Run `uvx datathor --help` for a quickstart and a list of commands. Command help includes options, defaults and usage examples.
- The CLI uses the dashboard colors in compatible terminals. Narrow terminals show descriptions below each option.
- Set `NO_COLOR=1` or redirect help to a file for plain text. The runtime dependencies stay the same.

## 0.4.5

- A fresh `uvx datathor serve --seed 42` install no longer shows the Shellingham version warning.
- The CLI uses Click directly. Help and usage errors use Click’s text layout. The six commands, options and defaults stay the same.
- The wheel checks now run `uvx` with an empty cache and fail on installation warnings.

## 0.4.4

- The dashboard distinguishes an empty search from a spec with no endpoints. It points you to **Records** when the spec has no routes.
- **Endpoints** and **Faults** show shorter messages when a request fails or no faults remain.
- The [walkthrough](https://blog.ignaciobrasca.com/datathor/walkthrough.html#examples) shows the updated dashboard beside the Python client.
- The CLI, API and JSON spec format stay the same as in 0.4.3.

## 0.4.3

- Follow the new guide to turn documented response fields into a local mock server with `datathor import`.
- The README, website and CLI help now explain how to develop an integration without calling the live API.

## 0.4.2

- Start the demo with `uvx datathor serve --seed 42`. Install the CLI with `uv tool install datathor`.
- Open the examples and guides directly from the PyPI project description.
- The CLI, API and dashboard keep the same behavior as 0.4.1.

## 0.4.1

- Read the HTTP status and elapsed time beside **Response** and **cURL**. The dashboard shows page controls only for paginated responses.
- Preview three dashboard responses on the website before you start the server.
- Select a project ID in the playground to see the matching project. Return to the same task and page.

## 0.4.0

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
