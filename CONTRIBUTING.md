# Contributing to datathor

## Set up a checkout

Use Git, Python 3.11 or newer, and uv. Run these commands from the repository root.

```bash
uv sync --dev --locked
uv run pre-commit install
```

## Make a change

Start with a test that reproduces the problem or specifies the new behavior.
Compare complete results when order, duplicate rows, or generated values matter.

| Change | Files under `src/datathor/` | Check |
|---|---|---|
| Field type | `spec/models.py`, `generate/engine.py` | Validate a spec and compare the generated values. |
| Pagination style | `spec/models.py`, `server/pagination.py`, `client/walk.py` | Read every page and compare the ordered rows with the dataset. |
| CLI command | `cli/commands/`, `cli/__init__.py` | Exercise the library function and the CLI. |
| Control panel | `server/ui/routes.py`, `server/ui/static/` | Check the route response and the installed page. |
| JSON import | `importers/` | Check the draft spec and the gap report separately. |

Keep the command parser separate from the library behavior. A Python test can then call the same code as the CLI.
See [Architecture](ARCHITECTURE.md) for the module map and [the wiki guide](wiki/README.md) for documentation changes.

## Run the checks

```bash
bin/check
```

`bin/check` runs `ruff check`, `ruff format --check` and pytest. Python warnings fail the tests.
CI runs the checks on Python 3.11, 3.12 and 3.13.
For performance changes, [run the benchmark](wiki/Measure-Performance.md) with the same Python version and dependency lockfile.

After a change to packaging, example specs, or HTTP behavior, test the installed package.

```bash
bin/qa
```

The script checks for warnings when `uvx` installs the wheel with an empty cache.
It then installs the wheel in a temporary environment. It checks the packaged control panel,
the CLI, the example routes, authentication, pagination, faults and repeatable data.
It also runs the task replay with Python warnings treated as errors.
Use `bin/qa --keep` to keep the environment and server logs. The script prints the temporary directory path.

## Style

- Use type hints for each function signature.
- Follow the Ruff settings in [`pyproject.toml`](pyproject.toml).
- Explain a constraint or a trade-off when the code alone cannot show it.
- Use short sentences, active voice, and one term for each concept.
- Use a conventional commit message such as `fix(spec): reject invalid page sizes`.
