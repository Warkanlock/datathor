# Change datathor

Reproduce a bug in a local checkout, run the tests for the affected module and check the installed CLI.

## Set up a checkout

Use Git, Python 3.11 or newer, and uv.

```bash
git clone https://github.com/Warkanlock/datathor
cd datathor &&
  uv sync --dev --locked &&
  uv run pre-commit install
```

Read [the contribution guide](https://github.com/Warkanlock/datathor/blob/main/CONTRIBUTING.md)
for the source layout and [the architecture](https://github.com/Warkanlock/datathor/blob/main/ARCHITECTURE.md)
for the rules each module follows.

## Update the guides

Edit the [Markdown sources](https://github.com/Warkanlock/datathor/tree/main/wiki) and list new guides in `wiki/_Sidebar.md`.
A push to `main` updates the [documentation site](https://blog.ignaciobrasca.com/datathor/guides/) and the [GitHub Wiki](https://github.com/Warkanlock/datathor/wiki).
The next sync replaces direct edits to published guides in the Wiki.

## Run a focused test

Run the tests for the affected module. Add a test that reproduces the bug before you fix it.

| Change | Command |
|---|---|
| Spec fields or validation | `uv run pytest -q tests/spec` |
| Seeded records or references | `uv run pytest -q tests/generate` |
| Requests, authentication or faults | `uv run pytest -q tests/server` |
| Pagination | `uv run pytest -q tests/server/test_pagination.py tests/client` |
| CLI options | `uv run pytest -q tests/test_cli.py` |
| Guide examples | `uv run pytest -q tests/test_documented_calls.py tests/test_wiki_pages.py tests/test_public_docs.py` |

For pagination changes, compare every record in order. The count can stay the same when the client skips one row and reads another twice.

## Try the change over HTTP

Use the events spec to inspect the existing pagination styles.

```bash
uv run datathor validate examples/pagination-styles.json --strict
uv run datathor serve examples/pagination-styles.json --port 9999 --seed 42
```

Run the [pagination requests](Pagination.md) in a second terminal.
Stop the server with `Ctrl+C` before you run the full checks.

## Check the change

```bash
bin/check
```

The script lints the code, checks its formatting and runs pytest. For changes to generation or filtering, [measure performance](Measure-Performance.md).

If you change the examples, packaging, or HTTP behavior, test a clean installation.

```bash
bin/qa
```

The script builds and installs a wheel, starts local servers, and checks the installed CLI and HTTP responses.
Use `bin/qa --keep` to retain the logs and temporary environment. The script prints their directory.
If the default ports are busy, set a different starting port with `QA_PORT_BASE=10860 bin/qa`.
