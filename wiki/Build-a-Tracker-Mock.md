# Build a tracker mock

Import three entities, compare the result with a complete spec, and run a local task API.
The tracker example uses synthetic records. You need `datathor`, `curl`, and `jq`.
Run the commands from the repository root.

## Import the entity list

```bash
datathor import examples/connectors/tracker-entities.json --name tracker > skeleton.json
datathor validate skeleton.json
```

The [entity list](Import-an-Artifact.md) describes a project, a task, and a comment.
`datathor import` writes ten scalar fields to `skeleton.json`. It lists fields to review
and suggests routes on standard error.

Inspect the task in the skeleton.

```bash
jq '.entities[] | select(.name == "task") | .fields' skeleton.json
```

```json
{
  "id": "string",
  "taskNumber": "string",
  "projectId": "string",
  "status": "string",
  "updatedDate": "iso_date"
}
```

The importer omits `metrics` and `comments` because their types do not describe the nested fields.
The skeleton has no endpoints or authentication settings.

## Compare the complete spec

Open `examples/connectors/tracker.json`. This spec has 11 entities and 14 endpoints.
The extra entities include members, boards, labels, and runs.

Compare these task fields with the skeleton.

| Field | Definition in the complete spec |
|---|---|
| `id` | The entity sets `"id_format": "numeric:25"` for a 25-digit string. |
| `projectId` | `{"ref": "project.id"}` selects an existing project. |
| `status` | An `enum` limits the example to `OPEN`, `ACTIVE`, and `DONE`. |
| `updatedDate` | `iso_datetime` includes a time. The importer inferred `iso_date` from the name. |
| `metrics` | The object contains `estimatedHours` as a decimal string and `progress` as an integer. |
| `comments` | `{"embed": "comment", "count": [1, 4], "cap": 100}` adds one to four comments per task until the total reaches 100. Later tasks have no comments. |

The spec defines the collection under `endpoints`. The server adds the base path `/api/v1`.

```json
{
  "path": "/tasks",
  "entity": "task",
  "envelope": {
    "items": "items",
    "cursor": "pageInfo.nextPageCursor",
    "has_more": "pageInfo.hasNextPage"
  },
  "pagination": {
    "style": "cursor",
    "param": "page-cursor",
    "size_param": "page-size",
    "default_size": 100
  },
  "filters": { "updatedDate": "updatedDate:gte", "status": "status" }
}
```

To request the next page, send `pageInfo.nextPageCursor` as `page-cursor`.
The `gte` filter includes records at or after the timestamp in `updatedDate`.

## Start the server

```bash
datathor validate examples/connectors/tracker.json
# ok: 11 entities, 14 endpoints, 9 references, 0 warnings

datathor serve examples/connectors/tracker.json --port 9999 --seed 42
# serving tracker on http://127.0.0.1:9999   ui: http://127.0.0.1:9999/_datathor
# seed 42, 332 rows across 11 entities
```

Keep the server running. Use a second terminal for the remaining commands.

## Get a token

```bash
AUTH=$(curl -fsS -X POST localhost:9999/connect/token \
  -H 'content-type: application/json' -d '{"grant_type":"client_credentials"}')
TOKEN=$(jq -r .access_token <<< "$AUTH")
jq '{token_type, expires_in}' <<< "$AUTH"
```

```json
{ "token_type": "Bearer", "expires_in": 3600 }
```

The server returns `401` for tokens it did not issue.

## Read a task

```bash
TASK=$(curl -fsS 'localhost:9999/api/v1/tasks?page-size=1' \
  -H "Authorization: Bearer $TOKEN" | jq '.items[0]')
jq '{id, taskNumber, status, projectId, metrics, comments: (.comments | length)}' <<< "$TASK"
```

```json
{
  "id": "0000000000000000000000001",
  "taskNumber": "officer-information",
  "status": "OPEN",
  "projectId": "0000000000000000000000004",
  "metrics": { "estimatedHours": "50.20", "progress": 25 },
  "comments": 4
}
```

Check that the task points to a project in the collection.

```bash
PROJECT=$(jq -r .projectId <<< "$TASK")
curl -fsS 'localhost:9999/api/v1/projects?page-size=100' -H "Authorization: Bearer $TOKEN" \
  | jq -e --arg project "$PROJECT" 'any(.items[]; .id == $project)'
# true
```

The comments route uses `"from_embed": "task.comments"` to read the task's embedded comments.
The server returns `404` for an unknown task ID.

```bash
curl -fsS 'localhost:9999/api/v1/tasks/0000000000000000000000001/comments?page-size=2' \
  -H "Authorization: Bearer $TOKEN" | jq '.items[0] | {id, authorId, createdAt}'
```

```json
{
  "id": "0000000000000000000000001",
  "authorId": "0000000000000000000000007",
  "createdAt": "2023-10-09T16:22:08Z"
}
```

This task has four comments. Request two per page and follow the cursor to read the other two.

## Filter the collection

A page size of 200 fits all 120 tasks. Compare the count before and after you apply the `updatedDate` filter.

```bash
curl -fsS 'localhost:9999/api/v1/tasks?page-size=200' -H "Authorization: Bearer $TOKEN" \
  | jq '.items | length'
# 120

curl -fsS 'localhost:9999/api/v1/tasks?page-size=200&updatedDate=2024-01-01T00:00:00Z' \
  -H "Authorization: Bearer $TOKEN" | jq '.items | length'
# 28
```

## Test a retry

Set a fault so the mock returns `429` with `Retry-After: 1` for the next two authenticated task requests.

```bash
curl -fsS -X POST localhost:9999/_datathor/api/faults \
  -H 'content-type: application/json' \
  -d '{"path":"/tasks","status":429,"retry_after":1,"times":2}'

for attempt in 1 2 3; do
  curl -sS -o /dev/null -w '%{http_code}\n' 'localhost:9999/api/v1/tasks' \
    -H "Authorization: Bearer $TOKEN"
  sleep 1
done
```

The responses have status codes `429`, `429`, and `200`. To test your client's retry
logic, set the fault again and run the client.

See [Make the API fail](Make-the-API-Fail.md) for other faults and
[Pagination](Pagination.md) for the page formats.
