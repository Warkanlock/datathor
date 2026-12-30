# How datathor runs a mock

A test owns its spec, seed, and app. Rebuild the app to reset tokens and faults.
Use [the glossary](GLOSSARY.md) for the terms in this guide.

```mermaid
flowchart LR
    P[Sample JSON response] -->|Infer fields and routes| S[Spec]
    I[Entity list] -->|Optional import| D[Draft spec]
    D -->|Add routes| S
    J[JSON] -->|Load and validate| S
    S --> G[Generate rows]
    R[Seed] --> G
    S --> A[Local app]
    G --> A
    A --> E[Mock endpoints]
    A --> U[Control panel]
    C[Client] -->|HTTP| E
    U -->|Set faults and send requests| E
```

## Modules and tests

| Module | Responsibility | Check |
|---|---|---|
| [Spec](src/datathor/spec/) | Expand shorthand, check field types and relationships, and report paths that cannot carry a full page. | [Spec tests](tests/spec/) |
| [Generator](src/datathor/generate/) | Generate rows in dependency order. Keep embedded children in their parent row. | [Generator tests](tests/generate/) |
| [Server](src/datathor/server/) | Check authentication, claim one fault, select rows, and build a response. | [Server tests](tests/server/) |
| [Control panel](src/datathor/server/ui/) | Read app state, check drafts, manage saved specs, switch mocks and set faults under `/_datathor`. | [Route tests](tests/server/ui/test_routes.py) |
| [Client](src/datathor/client/) | Walk pages through a function that sends one request and returns a decoded body. | [Client tests](tests/client/) |
| [Importer](src/datathor/importers/) | Read an entity list. Return a validated skeleton and a list of gaps. | [Import tests](tests/importers/) |
| [CLI](src/datathor/cli/) | Parse command options, call the library, and print diagnostics. | [Command tests](tests/test_cli.py) |

## Startup

The CLI loads the server and generator when `serve` needs them.
`datathor serve --seed 42` validates the built-in [starter spec](src/datathor/spec/starter.py) in memory.
`datathor init` writes the same spec as JSON.
Pass a file to `serve` to load your own spec. Use `--saved NAME` to load a spec and seed from the local library.
An explicit `--seed` overrides the saved seed for one run. Each path generates the dataset once and builds the app.
The [startup handler](src/datathor/cli/startup.py) prints the URLs after Uvicorn binds the socket.
It reads the port from the socket so that `--port 0` shows the assigned port.

## From a response to a spec

`datathor infer` reads a sample from a file or standard input.
The [inference module](src/datathor/spec/infer.py) maps the sample to generators and GET routes.
The dashboard and landing page share the [browser implementation](src/datathor/server/ui/static/response-spec.js).
[Response tests](tests/test_response_spec.py) load the resulting specs and request records over HTTP.

`datathor import` reads an entity list. Its output leaves the routes for the user to define.

## Spec and generation

The loader expands shorthand before it validates the models. A hard error identifies a JSON path.
A warning explains a possible behavior problem, such as two fields that overwrite each other.
Use `datathor validate --strict` to fail CI on any warning.

The spec checks the dependency order and rejects cycles before generation.
Each reference that generates a value needs at least one row in the target entity. Validation and generation use the same ordering function.

The generator derives a separate random stream for each field path. It initializes a data provider only when the field uses one.
Generated dates use a fixed epoch. The same spec, seed, and package versions give the same generated rows.

A reference can point to another entity inside a nested object. The generator builds that target first.
Each parent embed path gets a separate value stream. Sequential child IDs share a counter across parents to keep IDs unique.
Changing the number of children can shift those IDs. Pin a test to an ID only when the spec fixes its position.

## Request order

```mermaid
sequenceDiagram
    participant Client
    participant Mock
    participant Faults
    participant Test
    Test->>Faults: Skip one call, then return 429 once
    Client->>Mock: Request page one
    Mock->>Faults: Count one matching call
    Mock-->>Client: 200 with cursor
    Client->>Mock: Request page two
    Mock->>Faults: Claim after authentication
    Mock-->>Client: 429 with Retry-After
    Client->>Mock: Retry with the same cursor and filter
    Mock-->>Client: 200 with the next cursor
```

If authentication fails, the fault stays pending.
The first matching rule skips `after` authenticated requests and affects the next `times` requests.
An exact path takes precedence over a wildcard. The same lock protects both counters. A status fault returns immediately.
A delay pauses the request. A short page keeps the continuation for the original page.
A dropped connection starts the response and interrupts its body.
[Run the example](examples/retry.py) to verify the complete result of a retry.

## Pagination

Each endpoint selects its own style. The server and client share the effective page size and the list of continuation fields.
The client reads only the response body. It has no access to the server's dataset.

A cursor, next URL, next route, or last-item marker needs space in the response envelope.
A bare array can carry rows only. Sibling paths such as `data.rows` and `data.next` keep both fields.
Writing `data.next` after `data` would replace the array. The spec reports that overlap before the first request.

Page and offset styles stop on a short page. When the row count divides evenly, the client requests one final empty page.
The [pagination example](examples/pagination-styles.json) covers all seven styles.
Use [the socket check](tools/qa/walk_pages.py) to exercise the same walker over HTTP.

## Process state

Each app owns its token registry and fault store. Locks protect concurrent claims and token updates.
The mock records issued tokens until the registry resets. Use a 401 fault to test token refresh.
The server reports `expires_in` to the client but does not expire tokens. Keep each test process local and short-lived.

## Dashboard

The [control panel](src/datathor/server/ui/routes.py) serves the dashboard at `/_datathor` on the mock's port.
The wheel includes the [ES modules, stylesheet, fonts and logo](src/datathor/server/ui/static/). No frontend build is required.

- `app.js` loads the spec summary and handles navigation.
- `explorer.js` builds the request form from the active routes and displays the cURL command and response.
- `api.js` sends requests to the same origin, handles mock authentication and reads page continuations.
- `views.js` renders Records, Faults and Overview and provides shared display helpers.
- `spec-editor.js` handles sample responses, drafts, validation and activation.
- `spec-library.js` lists saved specs and handles saving, editing, running and deleting them.

The **Endpoints** tab uses the same routes as an external client, so a matching request can consume a pending fault.
The **Records** tab reads the dataset through the control API, bypassing mock authentication and faults.
Exporting a spec preserves whether a single route returns a bare or wrapped record.
The **Spec** tab processes sample JSON in the browser. **Validate spec** sends the draft to the local server.
Validation leaves the running dataset unchanged.

On a loopback address, `datathor serve` wraps the original app in [`LiveMock`](src/datathor/server/live.py).
It processes one switch, save or delete at a time and rejects stale revisions from other tabs.
**Run spec** uses the active seed for a draft. **Run** in **Saved** uses the seed from that entry.
The server validates the spec, generates records and builds a separate app.
Only a successful build changes which app handles new requests. Requests in progress finish on the app that accepted them.
Each temporary app starts with its own empty token registry and fault store.
**Restore** returns to the original app, including its records, tokens and pending faults. The server never rewrites the spec file.
Python callers that use `build_app` keep a single app.

### Saved specs

On the first save, the [spec library](src/datathor/server/library.py) creates a SQLite database at `~/.datathor/specs.sqlite3`. The `DATATHOR_HOME` environment variable overrides the directory.
The CLI and dashboard check that the spec can run with the selected seed before writing it.
`datathor infer --save` saves the inferred spec. `datathor save` reads a spec from a file or standard input.
The dashboard uses the active seed. The CLI uses `--seed`, the previous seed on replacement, or 0 for a new entry.
The library stores named specs with their seeds. Generated records, issued tokens and pending faults stay with the app.
The [session routes](src/datathor/server/ui/session.py) check the active mock’s revision on each request to the library.
Each saved entry has a separate version to detect changes across processes.
Replacing or deleting an entry leaves the running app unchanged.
The CLI reads and writes the library without a running server. `datathor list` reads only entry metadata.

See the [design decisions](docs/review.md), [security scope](SECURITY.md), and [contribution guide](CONTRIBUTING.md).
