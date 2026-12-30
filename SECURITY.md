# Security

## Report a problem

[Report a vulnerability privately](https://github.com/Warkanlock/datathor/security/advisories/new).
Include your version, a minimal synthetic spec, the steps to reproduce, and the expected result.
Keep real tokens, customer records, and private URLs out of the report.
Use the latest release or the current main branch when you check a fix.

## Run the mock locally

- Keep the default address `127.0.0.1`. Use a separate process for each test job.
- Anyone who can reach the control panel can read the spec and generated rows and change faults.
- On loopback, anyone with dashboard access can read, replace or delete saved specs and switch the active mock for all clients.
- Use synthetic input and disposable credentials. Authentication, token lifetimes, and cursors simulate a client protocol.
- Review specs before loading them. Large counts and nested embeds can consume memory.
- Write fixtures to a dedicated directory. The generator can overwrite files with matching names.
- The CLI checks output paths before writing. Keep other processes out of the output directory during generation.
- Generated URLs use `.invalid`. Email addresses use example domains. Disable outbound messages and external calls in the client.
- Keep real client requests inside your test environment. Check the base URL and token URL before starting the client.

The website serves static documentation. Your mock and its data stay on your machine.

## Saved specs

The CLI commands `datathor save` and `datathor infer --save` store the spec and seed on disk. Dashboard saves use the same library.
A spec can contain fixed values and credentials. Keep secrets out of specs.
The library excludes the input sample, generated records, issued tokens and pending faults.

By default, all datathor commands under the same user account share `~/.datathor/specs.sqlite3`.
To use a separate library, set `DATATHOR_HOME` to a private directory before saving or starting a mock.

## Dependency checks

The CI workflow audits the locked runtime and development dependencies. To repeat the check locally, run these commands.

```bash
audit=$(mktemp -d)
uv export --locked --dev --no-emit-project -o "$audit/requirements.txt"
uvx pip-audit==2.10.1 --require-hashes --disable-pip -r "$audit/requirements.txt"
```
