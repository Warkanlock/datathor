# Connector examples

These four specs describe fictional APIs. Run a spec to test how your client handles
authentication, pagination, and nested records.

| Spec | Token route | What to test |
|---|---|---|
| [`tracker.json`](tracker.json) | `POST /connect/token` | Compare the comments on each task with the records from its comments route. Follow the cursor in `pageInfo.nextPageCursor`. |
| [`monitoring.json`](monitoring.json) | `POST /api/v1/authentication/login` | Read the token from `token`. Use a cursor for jobs and page numbers for events. |
| [`directory.json`](directory.json) | `POST /oauth/token` | Search events with `POST`. Read the records from `data`. |
| [`library.json`](library.json) | `POST /developer/v1/token` | Read the refresh token from the token response. Follow `page.next` to get the next page of documents. |

The specs mark example enum values with `"unconfirmed": true`. Check that they match the values your client expects.

## Serve the tracker example

Run these commands from the repository root.

```bash
datathor validate examples/connectors/tracker.json
datathor serve examples/connectors/tracker.json --port 9999 --seed 42
```

In a second terminal, get a token and request two tasks.

```bash
TOKEN=$(curl -fsS -X POST localhost:9999/connect/token \
  -H 'content-type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -r .access_token)

curl -fsS 'localhost:9999/api/v1/tasks?page-size=2' -H "Authorization: Bearer $TOKEN" \
  | jq '{count: (.items | length), cursor: .pageInfo.nextPageCursor}'
```

Use the cursor as the `page-cursor` parameter on the next request.
See [Build a tracker mock](../../wiki/Build-a-Tracker-Mock.md) for the complete example.

## Import an entity list

Run `datathor import` on the hand-written entity list in [`tracker-entities.json`](tracker-entities.json).
It describes `project`, `task`, and `comment`.

```bash
datathor import examples/connectors/tracker-entities.json --name tracker > skeleton.json
datathor validate skeleton.json
```

The skeleton has ten scalar fields across the three entities. It has no endpoints or
authentication settings. The importer sends a gap report and route suggestions to standard
error. See [Import an artifact](../../wiki/Import-an-Artifact.md) for the input format.

Compare the skeleton with `tracker.json`. The complete spec has 11 entities and 14 endpoints.
For example, it defines `metrics` as an object and embeds `comment` records in
`task.comments`. It also includes boards, labels, and runs.

| Gap | What to check |
|---|---|
| `id field` | Set the primary key. The importer defaults to `id` and adds a string field if the key is missing. |
| `field type` | Replace the string default for a missing or unknown type. |
| `format inference` | Review formats that the importer infers from names. The complete spec uses `iso_datetime` for `updatedDate`. |
| `nested object shape` | Define the fields inside objects and arrays, such as `metrics` and `comments`. |
| `usable fields` | Add a scalar field to each entity the importer skipped. |
| `relationship target` | Use `{"ref": "project.id"}` for `projectId` to link each task to a project. |
| `enum values` | List the allowed values for a field such as `status`. |
| `field nullability` | Set `nullable` on fields that can contain `null`. |
| `endpoint routes` | Add the path and method for each request. |
| `response envelope` | Set the path to records and any pagination fields in the response. |
| `pagination style` | Specify how to request the next page of each collection. |
| `auth handshake` | Configure the token route and expiry if the client uses authentication. |
