# Security

## Report a problem

[Report a vulnerability privately](https://github.com/Warkanlock/datathor/security/advisories/new).
Include your version, a minimal synthetic spec, the steps to reproduce, and the expected result.
Keep real tokens, customer records, and private URLs out of the report.
Use the latest release or the current main branch when you check a fix.

## Run the mock locally

- Keep the default address `127.0.0.1`. Use a separate process for each test job.
- Anyone who can reach the control panel can read the spec and generated rows and change faults.
- On a loopback address, the CLI also lets local users switch the active mock for all clients on that port.
- Use synthetic input and disposable credentials. Authentication, token lifetimes, and cursors simulate a client protocol.
- Review specs before loading them. Large counts and nested embeds can consume memory.
- Write fixtures to a dedicated directory. The generator can overwrite files with matching names.
- The CLI checks output paths before writing. Keep other processes out of the output directory during generation.
- Generated URLs use `.invalid`. Email addresses use example domains. Disable outbound messages and external calls in the client.
- Keep real client requests inside your test environment. Check the base URL and token URL before starting the client.

The website serves static documentation. Your mock and its data stay on your machine.

## Dependency checks

The CI workflow audits the locked runtime and development dependencies. To repeat the check locally, run these commands.

```bash
audit=$(mktemp -d)
uv export --locked --dev --no-emit-project -o "$audit/requirements.txt"
uvx pip-audit==2.10.1 --require-hashes --disable-pip -r "$audit/requirements.txt"
```
