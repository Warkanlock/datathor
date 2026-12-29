# Build a tracker mock

Build a local API for a project tracker. Check a task's project, read two pages of comments and retry a request after a rate limit.

You need [datathor](Install-and-Run.md), `curl`, `jq` and a [project checkout](Change-datathor.md).
Run these commands from the repository root.

## Import the entity list

The [input file](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/tracker-entities.json) lists fields for projects, tasks and comments.
Start with a draft spec and inspect the task fields.

```bash
datathor import examples/connectors/tracker-entities.json --name tracker > skeleton.json
datathor validate skeleton.json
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

The [importer](Import-an-Artifact.md) writes ten scalar fields across the three entities.
It omits `metrics` and `comments` because the input gives no details about their contents.
The draft has no endpoints or authentication settings. The gap report lists the missing parts and suggests routes.

## Compare the complete spec

Open the [complete tracker spec](https://github.com/Warkanlock/datathor/blob/main/examples/connectors/tracker.json).
It adds members, boards, labels and other entities. It also defines 14 routes.
Compare these task fields with the draft.

| Field | Definition in the complete spec |
|---|---|
| `id` | The entity sets `"id_format": "numeric:25"` for a 25-digit string. |
| `projectId` | `{"ref": "project.id"}` selects an existing project. |
| `status` | An `enum` limits the example to `OPEN`, `ACTIVE`, and `DONE`. |
| `updatedDate` | `iso_datetime` includes a time. The importer inferred `iso_date` from the name. |
| `metrics` | The object contains `estimatedHours` as a decimal string and `progress` as an integer. |
| `comments` | `{"embed": "comment", "count": [1, 4], "cap": 100}` adds one to four comments per task until the total reaches 100. Later tasks have no comments. |

### Task collection

This entry in `endpoints` defines `GET /api/v1/tasks`. The server adds the base path `/api/v1`.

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

Send `pageInfo.nextPageCursor` as `page-cursor` to request another page.
The server applies both filters before pagination. The `gte` operator includes tasks updated at the cutoff.

## Start the server

Use the complete spec for the remaining commands. Seed `42` reproduces the records below.

```bash
datathor validate examples/connectors/tracker.json
# ok: 11 entities, 14 endpoints, 9 references, 0 warnings

datathor serve examples/connectors/tracker.json --port 9999 --seed 42
# Serving tracker with seed 42, 332 rows across 11 entities
# API        http://127.0.0.1:9999/api/v1
# Dashboard  http://127.0.0.1:9999/_datathor
```

## Read a task's comments in the dashboard

Once the server starts, open the **Dashboard** URL printed in your terminal. In **Endpoints**, select `GET /api/v1/tasks` and choose **Send**.
The dashboard gets a token automatically. Copy the first task's `id` from **Response**, including the leading zeros.

Select `GET /api/v1/tasks/{id}/comments`, paste the ID and set **Page size** to `2`.
Choose **Send** for the first two comments and **Next page** for the other two.
Open **cURL** to copy the request with its cursor.

Keep the server running. The commands below walk through the same requests in a second terminal.

## Get a token

The tracker uses `/connect/token`. The token path starts at the server root.

```bash
AUTH=$(curl -fsS localhost:9999/connect/token \
  -H 'content-type: application/json' -d '{"grant_type":"client_credentials"}')
TOKEN=$(jq -er .access_token <<< "$AUTH")
jq '{token_type, expires_in}' <<< "$AUTH"
```

```json
{ "token_type": "Bearer", "expires_in": 3600 }
```

The server returns `401` for tokens it did not issue. [Request a new token](Authenticate-a-Client.md) after each restart.

## Check a task and its project

Read the first task. Show the number of comments in place of the full array.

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

Check that `projectId` matches a project. Keep the ID as a string to preserve its leading zeros.

```bash
PROJECT=$(jq -r .projectId <<< "$TASK")
curl -fsS 'localhost:9999/api/v1/projects?page-size=100' -H "Authorization: Bearer $TOKEN" \
  | jq -e --arg project "$PROJECT" 'any(.items[]; .id == $project)'
# true
```

## Read both pages of comments

The comments route uses `"from_embed": "task.comments"` to read the same comments as the parent task.
An unknown task ID returns `404`. For this task, request two comments per page.

```bash
ID=$(jq -er '.id' <<< "$TASK")
COMMENTS="http://localhost:9999/api/v1/tasks/$ID/comments"
FIRST=$(curl -fsS "$COMMENTS?page-size=2" -H "Authorization: Bearer $TOKEN")
jq '.items[0] | {id, authorId, createdAt}' <<< "$FIRST"
```

```json
{
  "id": "0000000000000000000000001",
  "authorId": "0000000000000000000000007",
  "createdAt": "2023-10-09T16:22:08Z"
}
```

Use the first page's cursor to read the remaining comments.
Compare all four with the original array and check that the second page has no next cursor.

```bash
CURSOR=$(jq -er '.pageInfo.nextPageCursor' <<< "$FIRST")
SECOND=$(curl -fsSG "$COMMENTS" -H "Authorization: Bearer $TOKEN" \
  --data-urlencode 'page-size=2' --data-urlencode "page-cursor=$CURSOR")
jq -e --argjson task "$TASK" --argjson first "$FIRST" '
  ($first.items + .items == $task.comments) and
  (.pageInfo.nextPageCursor == null)
' <<< "$SECOND"
# true
```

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

Set a fault on the spec path `/tasks`. The next two authenticated requests return `429` with `Retry-After: 1`.
Wait one second before each retry.

```bash
curl -fsS -o /dev/null localhost:9999/_datathor/api/faults \
  -H 'content-type: application/json' \
  -d '{"path":"/tasks","status":429,"retry_after":1,"times":2}'

for attempt in 1 2 3; do
  curl -sS -o /dev/null -w '%{http_code}\n' 'localhost:9999/api/v1/tasks' \
    -H "Authorization: Bearer $TOKEN"
  if [ "$attempt" -lt 3 ]; then sleep 1; fi
done
```

The loop prints `429`, `429` and `200`. To test your client's retry logic, set the fault again and run the client.
Check that it waits a second and repeats the same request after each `429`.

[Make the API fail](Make-the-API-Fail.md) covers other faults.
[Pagination](Pagination.md) explains when to stop for each page format.
