# datathor — Agent Guide

datathor is a CLI that boots a local mock of a third-party API from a small spec file.
Read [ARCHITECTURE.md](ARCHITECTURE.md) for the module map and the rules that must
hold.

## Commands

| Command | Purpose |
|---|---|
| `uv sync --dev` | Install dependencies |
| `bin/check` | The full gate: ruff check, ruff format --check, pytest. Same as CI |
| `bin/qa` | End-to-end QA against a wheel installed in a throwaway virtualenv |
| `uv run pytest` | Run the tests |
| `uv run ruff check .` | Lint |
| `uv run ruff format .` | Format |
| `uv run datathor serve examples/minimal.json` | Boot the server and UI |

`bin/check` is the gate every commit passes. `bin/qa` is wider and slower: it builds a
wheel, installs it, and drives the installed CLI. Run it before a release, or after a
change to packaging, the example specs, or the server's HTTP surface. It catches what
`bin/check` cannot, such as package data missing from the wheel.

## Layout

| Path | Role |
|---|---|
| `src/datathor/spec/` | The spec format. The contract every other module reads |
| `src/datathor/generate/` | `generate(spec, seed) -> Dataset` |
| `src/datathor/server/` | The product: `build_app`, auth, pagination, faults, and `ui/` |
| `src/datathor/cli/` | Developer experience: one module per command under `commands/` |
| `src/datathor/importers/` | Artifact to spec skeleton, plus a gap report |

## Writing style — ASD-STE100 Simplified Technical English

Write all prose in Simplified Technical English. This covers docs, READMEs, comments,
docstrings, commit messages and error messages.

- Use the common technical word. Give each word one meaning.
- Keep one term for one idea across the repo.
- 20 words or less for an instruction. 25 or less for a description.
- Active voice, present tense. Avoid "will", "would" and "should" when a fact is enough.
- No slang, no idioms, no long noun strings.

Many readers are not native English speakers.

## Code style

- Line length 180, ruff `select = ["ALL"]` with the ignore list in `pyproject.toml`.
- Type hints on every signature.
- Comment only when the reader loses information without it. Never narrate the code.
- No module-level summary docstring.
- Enums and named constants over magic values.

## Hard rules

**The importer reads a file.** `src/datathor/importers/` reads an entities artifact
and nothing else. It does not import the tool that wrote the file.

**The CLI adds no behaviour.** `src/datathor/cli/` is argument parsing plus one library
call. Put logic in `spec/`, `generate/`, `server/` or `importers/`, so a pytest fixture can
reach it. A command that does something a library caller cannot do is a bug.

**The server owns the control plane.** `src/datathor/server/ui/` reads the running app's
state and ships in the same process. Do not move it out of `server/`.

**Determinism is load-bearing.** `generate(spec, seed)` gives byte-identical output for
the same inputs. Tests compare full payloads, not lengths.

**Pagination is per endpoint.** One vendor API often ships two mechanics.

**A short page is the stop signal** for `offset` and `page` styles. An exact multiple ends with an empty page.

**A committed generated file carries a regeneration test.** `tests/importers/fixtures/ledger_skeleton.json`
is compared against a live `datathor import` run.

**The UI has no build step.** Plain HTML and JS under `src/datathor/server/ui/static/`.

## Workflow

Commit and push straight to `main`. This repository takes no pull requests.

Every commit leaves `main` green: `uv run ruff check .` and `uv run pytest` both pass
before the push. Conventional commits, no attribution trailer, no `Co-authored-by`.
