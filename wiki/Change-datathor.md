# Change datathor

## Set up a checkout

Use Git, Python 3.11 or newer, and uv.

```bash
git clone https://github.com/Warkanlock/datathor
cd datathor
uv sync --dev --locked
uv run pre-commit install
```

Read [the contribution guide](https://github.com/Warkanlock/datathor/blob/main/CONTRIBUTING.md)
for the source layout and [the architecture](https://github.com/Warkanlock/datathor/blob/main/ARCHITECTURE.md)
for the rules each module follows.

## Try a change against an example

Start with a test that fails before the change. For example, when you add a pagination style,
check that the client reads the complete collection in order. Compare all the records.
A count alone can hide a missing row and a duplicate.

Use the payments spec to inspect the existing styles.

```bash
uv run datathor validate examples/pagination-styles.json --strict
uv run datathor serve examples/pagination-styles.json --port 9999 --seed 42
```

Run the [pagination requests](Pagination.md) in a second terminal.
Stop the server with Ctrl+C before you run the full checks.

## Check the change

```bash
bin/check
```

The script runs Ruff and pytest. For changes to generation or filtering, [measure performance](Measure-Performance.md).

If you change the examples, packaging, or HTTP behavior, test a clean installation.

```bash
bin/qa
```

The script builds and installs a wheel, starts local servers, and checks the installed CLI and HTTP responses.
Use `bin/qa --keep` to retain the logs and the temporary environment. The script prints their directory.
