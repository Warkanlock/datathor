# Write a spec

A datathor spec is a JSON file. Its `entities` define the records to generate.
Its `endpoints` define the URLs your client calls and the shape of each response.

## Run a task API

Save this spec as `spec.json`. It creates six tasks across two projects.
Each task contains one to three comments. A separate route returns the same comments.

```json
{
  "name": "tasks",
  "base_path": "/api/v1",
  "entities": [
    { "name": "project", "count": 2, "fields": { "id": "string" } },
    {
      "name": "comment",
      "embedded_only": true,
      "id_field": "commentId",
      "fields": { "commentId": "string", "body": "sentence" }
    },
    {
      "name": "task",
      "count": 6,
      "fields": {
        "id": "string",
        "projectId": { "ref": "project.id" },
        "createdAt": "iso_datetime",
        "comments": { "embed": "comment", "count": [1, 3] }
      }
    }
  ],
  "endpoints": [
    { "path": "/tasks", "entity": "task" },
    { "path": "/tasks/{id}", "entity": "task", "single": true },
    { "path": "/tasks/{id}/comments", "entity": "comment", "from_embed": "task.comments" }
  ]
}
```

Validate the file and start the server. Use [Install and run](Install-and-Run.md) if you need the CLI.

```bash
datathor validate spec.json --strict
datathor serve spec.json --port 9999 --seed 42
```

In a second terminal, read the first task. Use `jq` to show only the IDs.

```bash
TASK=$(curl -fsS localhost:9999/api/v1/tasks/task-0001)
printf '%s\n' "$TASK" | jq '{id, projectId, commentIds: [.comments[].commentId]}'
```

```json
{
  "id": "task-0001",
  "projectId": "project-0002",
  "commentIds": ["comment-0001", "comment-0002"]
}
```

Compare the full comments from both routes. The command prints `true` if the records match in order.

```bash
curl -fsS localhost:9999/api/v1/tasks/task-0001/comments \
  | jq -e --argjson task "$TASK" '.items == $task.comments'
```

## Spec keys

The top level requires only `name` and `entities`.
For fixtures alone, omit `endpoints` and run `datathor generate spec.json --out fixtures --seed 42`.

| Key | Default | Meaning |
|---|---|---|
| `datathor` | `"1"` | Spec format version. |
| `name` | Required | Mock name in the control panel and server output. |
| `base_path` | `""` | Prefix for each data route. Use a local path such as `/api/v1` or an empty string. |
| `auth` | No authentication | Authentication settings for data routes. |
| `entities` | Required | List of one or more entities with distinct names. |
| `endpoints` | `[]` | Data routes. The mock adds each route to the server. |

## Entity keys

Each entry in `entities` defines one record type. Endpoints can share an entity.

| Key | Default | Meaning |
|---|---|---|
| `name` | Required | Entity name used by endpoints, references, and embedded fields. |
| `fields` | Required | Map of field names to field definitions. Include at least one field. |
| `id_field` | `"id"` | Field that identifies each row. Declare it in `fields` unless the entity is embedded only. |
| `id_format` | None | Format that overrides the declared ID type. |
| `count` | `10` | Number of top-level rows to generate. Zero is valid. |
| `embedded_only` | `false` | Generate rows only inside a parent. The parent field sets the count. |

### IDs

| `id_format` | Result |
|---|---|
| `"slug:task"` | Sequential strings such as `task-0001`. |
| `"numeric:8"` | Numeric strings such as `00000001`, padded to at least eight digits. |
| `"uuid"` | A UUID string. |

With no `id_format`, a string ID uses the entity name as its prefix. Integer IDs start at one.
Other scalar ID types use their field generator. A small set of values can produce duplicate IDs.

## Fields

Use a scalar name such as `"email"` or an object that describes the field.
Put the definition under the field name in the entity's `fields` object. The loader adds the `kind` tag.

| Definition under `fields` | Result |
|---|---|
| `"email": "email"` | An address at `example.org`, `example.com` or `example.net`. |
| `"link": "url"` | An HTTPS URL with a host under `.invalid`. |
| `"note": {"type": "sentence", "nullable": true, "null_rate": 0.3}` | A sentence with a 30% chance of a null value. |
| `"status": {"enum": ["OPEN", "DONE"], "unconfirmed": true}` | One of the two values. |
| `"estimatedHours": {"decimal": 2, "min": 0, "max": 80}` | A decimal string with two places. |
| `"priority": {"integer": true, "min": 1, "max": 5}` | An integer between 1 and 5 inclusive. |
| `"projectId": {"ref": "project.id"}` | An ID from a generated project. |
| `"comments": {"embed": "comment", "count": [1, 5], "cap": 1000}` | An array of generated task comments. |
| `"tags": {"list": "word", "count": [1, 3]}` | An array of one to three words. |
| `"address": {"fields": {"city": "city", "code": "postal_code"}}` | An object with two fields. |

### Scalar types

The table lists common types. See [`FieldType`](https://github.com/Warkanlock/datathor/blob/main/src/datathor/spec/models.py) for the full list.

| Group | Values for `type` |
|---|---|
| Basic | `string`, `integer`, `number`, `boolean` |
| Text and identifiers | `email`, `uuid`, `slug`, `word`, `sentence`, `url`, `phone` |
| Dates and times | `iso_date`, `iso_datetime`, `unix_timestamp` |
| Names | `company_name`, `person_name`, `first_name`, `last_name`, `job_title` |
| Addresses | `city`, `street_address`, `postal_code` |
| Locale | `country_code`, `language_code` |

Use `fields` for objects, `list` for arrays of scalars, and `embed` for arrays of child records.

### Integers and decimals

For a bounded integer, `{"type": "integer", "min": 1, "max": 10}` also works.
The default bounds for integer ranges and decimals are `0` and `1000`.

A `decimal` field takes a precision of zero to eight decimal places.
It returns a string by default. Set `as_string` to `false` for a JSON number.
Add this `metrics` entry to the task's `fields` to group two related values.

```json
{
  "metrics": {
    "fields": {
      "estimatedHours": {"decimal": 2},
      "progress": {"integer": true, "min": 0, "max": 100}
    }
  }
}
```

The generator draws progress and estimated hours independently.

### References, objects and arrays

A `ref` names a top-level field as `<entity>.<field>`. The referenced entity needs at least one top-level row.
In the task spec, `projectId` always matches an existing project ID. For a nested reference, add this `details` entry to the task's `fields`.

```json
{
  "details": {
    "fields": { "projectId": { "ref": "project.id" } }
  }
}
```

Avoid circular references. For `embed` and `list`, `count` is an inclusive range per row. Its default is `[1, 3]`.
An embedded field also has a `cap` of `1000` children across all parents by default.
After the field reaches that cap, subsequent parents receive an empty array.
To allow five comments on each of 200 tasks, set the cap to at least 1000.

### Closed sets and null values

An `enum` requires at least one value. Use `"unconfirmed": true` for illustrative values.
If a contract defines the set, give its reference in `source`.
Choose only one of these options. The validator warns if you omit both.

Scalar, enum, reference, and object fields accept `nullable` and `null_rate`.
Set `nullable` to `true` to allow nulls. The rate is a probability between zero and one.
It defaults to `0.1` for scalars and enums and `0` for references and objects.

## Endpoint keys

Each entry in `endpoints` defines one route. The server joins `base_path` and `path` to form the request path.

| Key | Default | Meaning |
|---|---|---|
| `path` | Required | Route path after `base_path`. Start with `/`. |
| `entity` | Required | Name of the entity that supplies the records. |
| `method` | `"GET"` | HTTP method for the route. All methods read the same dataset. |
| `single` | `false` | Return one record by a field in the path. |
| `from_embed` | None | Read the child records at `<parent>.<field>`. |
| `envelope` | See below | Location of the data and pagination fields in the response. |
| `pagination` | No pagination | How the client requests the next page. |
| `filters` | `{}` | Map of query parameter names to fields and comparison operators. |

Supported methods are `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, and `OPTIONS`.
Use query parameters for filters and pagination, even on `POST` routes. Request bodies never change the dataset.

### Single records and child routes

The first example defines three routes.

| Request | How the endpoint selects records | Response |
|---|---|---|
| `GET /api/v1/tasks` | `entity` selects all tasks. | An object with an `items` array. |
| `GET /api/v1/tasks/{id}` | `single` selects the first task with that `id`. | The task object. |
| `GET /api/v1/tasks/{id}/comments` | `from_embed` reads `task.comments` from the matching task. | An object with an `items` array. |

Omit `envelope` on a single record to return the object directly. Set `"envelope": {"items": "data"}` to wrap it under `data`.

To read one comment, append this entry to `endpoints`. The first path parameter identifies the task. The second identifies the comment.

```json
{
  "path": "/tasks/{id}/comments/{commentId}",
  "entity": "comment",
  "from_embed": "task.comments",
  "single": true
}
```

Restart the server after editing the spec. An unknown task or comment returns `404`. The comments route returns an empty collection for a task without comments.

### Filters

Replace the `/tasks` entry with this endpoint to filter by creation time and return one task per page.

```json
{
  "path": "/tasks",
  "entity": "task",
  "filters": { "created_after": "createdAt:gte" },
  "envelope": { "items": "items", "cursor": "page.next", "total": "totalCount" },
  "pagination": { "style": "cursor", "param": "after", "size_param": "limit", "default_size": 1 }
}
```

Each key in `filters` names a query parameter. Each value names a field and an optional comparison operator.
Here, `gte` includes tasks created at the cutoff. Restart the server with seed `42` and run this request.

```bash
curl -fsS 'localhost:9999/api/v1/tasks?created_after=2024-01-01T00:00:00Z' | jq
```

Two tasks match. The first page contains `task-0002` and reports `totalCount` as `2`.
Send `page.next` as `after` with the same cutoff to read `task-0006`.

| Operator | Comparison |
|---|---|
| `eq` (default), `ne` | Equal or unequal as text. |
| `gt`, `gte` | Above the cutoff, or at or above it. |
| `lt`, `lte` | Below the cutoff, or at or below it. |
| `contains` | The field contains the requested text. |

The server applies all filters before pagination. For ordered comparisons, JSON numbers compare numerically and strings compare as text.
Use the same UTC format for both timestamps.

## Envelope keys

The envelope maps each part of the response to a JSON path.
For example, `"cursor": "page.next"` places the next token in the `next` field inside `page`.

| Key | Default | Meaning |
|---|---|---|
| `items` | `"items"` | Dotted path to records. An empty string returns a bare collection array. |
| `cursor` | None | Dotted path to the next token or route. |
| `total` | None | Number of records that match the filters before pagination. |
| `next_url` | None | Dotted path to a URL for the next page. |
| `has_more` | None | Dotted path to a boolean that indicates another page. |
| `static` | `{}` | Fixed values to include in a wrapped response. |

Give each field a separate path. For example, `data.items` and `data.total` can share the object `data`.
A bare array cannot carry a cursor, next URL or flag.

## Pagination keys

Set `pagination` on each collection separately. Use values from `1` to `1000` for `default_size` and `max_size`.
Keep `default_size` at or below `max_size`.

| Key | Default | Meaning |
|---|---|---|
| `style` | `"none"` | One of the [seven styles](Pagination.md). |
| `param` | `"cursor"` | Parameter for the page position. |
| `size_param` | None | Query parameter for the page size. Omit it to use a fixed size. |
| `default_size` | `100` | Rows per page when the request omits a valid size. |
| `max_size` | `1000` | Upper limit on the requested size. |
| `page_base` | `1` | First page number or row index. Choose `0` or `1`. |
| `next_route` | None | Required route template for the `next_route` style. |

## Authentication keys

Set `auth` once at the top level. The same settings apply to all data routes.

| Key | Default | Meaning |
|---|---|---|
| `kind` | `"none"` | `none`, `client_credentials`, `api_key`, `bearer_static`, or `basic`. |
| `token_path` | None | Token endpoint path without any automatic prefix. Required for `client_credentials`. |
| `expires_in` | `1800` | Token lifetime in seconds that the response advertises. |
| `token_field` | `"access_token"` | Response key for the token. |
| `refresh_token_field` | None | Response key for an additional refresh token. |
| `header` | `"Authorization"` | Header to check on the request. |
| `scheme` | `"Bearer"` | Scheme before the token. |
| `query_param` | None | Query parameter that can supply an API key. |
| `unauthorized_status` | `401` | HTTP status for a rejected request. |

[Authenticate a client](Authenticate-a-Client.md) explains how to request a token and test a refresh.

## Validation

`datathor validate spec.json` reports errors with their JSON paths. It prints warnings without failing.
Use `datathor validate spec.json --strict` to treat warnings as failures in continuous integration.

| Warning | Check |
|---|---|
| No way to request the next page | Add the required `cursor`, `next_url`, or `has_more` path to the envelope. |
| Overlapping envelope paths | Give records and pagination fields distinct paths, such as `data.items` and `data.next`. |
| No matching route for `next_route` | Add the continuation endpoint. |
| Missing `size_param` | Name the query parameter that controls page size. |
| Pagination on a single record | Remove the pagination settings. |
| Token lifetime under 300 seconds | Check how early the client refreshes its token. |
| ID type with few possible values | Choose a unique ID format for lookups and references. |
| Enum without a source | Mark the set as illustrative with `"unconfirmed": true` or supply `source`. |

[Compare examples](Compare-Examples.md) to see how four mock APIs use these settings.
