# Write a spec

A JSON spec defines the records datathor generates and the routes that serve them.
Each entity lists the fields for one kind of record. Each endpoint selects records and sets the response format.

## Complete example

Save this example as `spec.json`. Each task refers to a project and contains one to five comments.
The final endpoint reads the same comments as a separate collection.

```json
{
  "datathor": "1",
  "name": "demo",
  "base_path": "/api/v1",
  "auth": { "kind": "client_credentials", "token_path": "/oauth/token", "expires_in": 1800 },
  "entities": [
    {
      "name": "project",
      "id_field": "id",
      "id_format": "slug:project",
      "count": 25,
      "fields": {
        "id": "string",
        "name": "word",
        "status": { "enum": ["ACTIVE", "INACTIVE"], "unconfirmed": true }
      }
    },
    {
      "name": "comment",
      "id_field": "commentId",
      "id_format": "slug:comment",
      "embedded_only": true,
      "fields": { "commentId": "string", "body": "sentence", "createdAt": "iso_datetime" }
    },
    {
      "name": "task",
      "id_field": "taskId",
      "id_format": "slug:task",
      "count": 200,
      "fields": {
        "taskId": "string",
        "projectId": { "ref": "project.id" },
        "metrics": {
          "fields": {
            "estimatedHours": { "decimal": 2 },
            "progress": { "integer": true, "min": 0, "max": 100 }
          }
        },
        "createdAt": "iso_datetime",
        "comments": { "embed": "comment", "count": [1, 5], "cap": 1000 }
      }
    }
  ],
  "endpoints": [
    {
      "path": "/tasks",
      "entity": "task",
      "envelope": { "items": "items", "cursor": "pageInfo.nextPageCursor", "total": "totalCount" },
      "pagination": { "style": "cursor", "param": "page-cursor", "size_param": "page-size" },
      "filters": { "created_after": "createdAt:gte" }
    },
    { "path": "/tasks/{taskId}", "entity": "task", "single": true },
    {
      "path": "/tasks/{taskId}/comments",
      "entity": "comment",
      "from_embed": "task.comments",
      "envelope": { "items": "items", "cursor": "pageInfo.nextPageCursor" },
      "pagination": { "style": "cursor", "param": "page-cursor", "size_param": "page-size" }
    }
  ]
}
```

Check the spec, then start the server.

```bash
datathor validate spec.json
datathor serve spec.json --port 9999 --seed 42
```

In a second terminal, compare the first task's `comments` array with the records from `/api/v1/tasks/task-0001/comments`.

```bash
TOKEN=$(curl -fsS localhost:9999/oauth/token -d '{}' | jq -er '.access_token')
TASK=$(curl -fsS 'localhost:9999/api/v1/tasks/task-0001' -H "Authorization: Bearer $TOKEN")
curl -fsS 'localhost:9999/api/v1/tasks/task-0001/comments' -H "Authorization: Bearer $TOKEN" \
  | jq -e --argjson task "$TASK" '.items == $task.comments'
```

Expect `true`. [Control the mock](Control-the-Mock.md) explains how to inspect and export the active spec.

## Spec

| Key | Default | Meaning |
|---|---|---|
| `datathor` | `"1"` | Spec format version. |
| `name` | Required | Mock name in the control panel and server output. |
| `base_path` | `""` | Prefix for each data route. Use an empty string or a path that starts with `/`. |
| `auth` | No authentication | Authentication settings for data routes. |
| `entities` | Required | List of one or more entities with distinct names. |
| `endpoints` | `[]` | Data routes. A spec without endpoints still supports fixture generation. |

## Entity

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
The loader assigns a `kind` tag to each shorthand definition.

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
Use a nested object to group related fields.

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

The generator draws each field independently. A task can have any progress value regardless of its estimated hours.

### References and child records

A `ref` names a top-level field as `<entity>.<field>`. The referenced entity needs at least one generated row.
References can appear inside nested objects. Avoid circular dependencies.

```json
{"details": {"fields": {"projectId": {"ref": "project.id"}}}}
```

For `embed` and `list`, `count` is an inclusive range per row. Its default is `[1, 3]`.
An embedded field also has a `cap` of `1000` children across all parents by default.
After the field reaches that cap, subsequent parents receive an empty array.
To allow five comments on each of 200 tasks, set the cap to at least 1000.

### Closed sets and null values

An `enum` requires at least one value. Use `unconfirmed: true` for illustrative values.
If a contract defines the set, give its reference in `source`.
Choose only one of these options. The validator warns if you omit both.

Scalar, enum, reference, and object fields accept `nullable` and `null_rate`.
Set `nullable` to `true` to allow nulls. The rate is a probability between zero and one.
It defaults to `0.1` for scalars and enums and `0` for references and objects.

## Endpoint

| Key | Default | Meaning |
|---|---|---|
| `path` | Required | Route path after `base_path`. Start with `/`. |
| `entity` | Required | Name of the entity that supplies the records. |
| `method` | `"GET"` | HTTP method for the route. The mock reads data for all methods. |
| `single` | `false` | Return one record by a field in the path. |
| `from_embed` | None | Read the child records at `<parent>.<field>`. |
| `envelope` | See below | Location of the data and pagination fields in the response. |
| `pagination` | No pagination | How the client requests the next page. |
| `filters` | `{}` | Map of query parameter names to fields and comparison operators. |

Supported methods are `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, and `OPTIONS`.
The server uses query parameters for filters and pagination, including on `POST` routes.

### Single records and sub-collections

A single-record path such as `/tasks/{taskId}` names a field on the entity.
With `single: true`, omit the envelope to return the record directly.
Set `"envelope": {"items": "data"}` to wrap the record under `data`.

For `/tasks/{taskId}/comments`, the path parameter identifies the parent task.
Set `from_embed` to `task.comments` and `entity` to `comment`.
The server returns `404` if it cannot find the parent. The child collection supports filters and pagination.

### Filters

Each key in `filters` is a query parameter. The value is a field name or `field:operator`.
The example maps `created_after` to `createdAt:gte`, so the server includes tasks created at the cutoff.

```http
GET /api/v1/tasks?created_after=2024-01-01T00:00:00Z
```

The default operator is `eq`. Other operators are `ne`, `gt`, `gte`, `lt`, `lte`, and `contains`.
For ordered comparisons, JSON numbers compare numerically and strings compare as text.
Use the same UTC format for both timestamps. For an incremental sync, keep the cutoff on every page.

## Envelope

| Key | Default | Meaning |
|---|---|---|
| `items` | `"items"` | Dotted path to records. An empty string returns a bare collection array. |
| `cursor` | None | Dotted path to the next token or route. |
| `total` | None | Number of records that match the filters before pagination. |
| `next_url` | None | Dotted path to a URL for the next page. |
| `has_more` | None | Dotted path to a boolean that indicates another page. |
| `static` | `{}` | Fixed values to include in a wrapped response. |

For example, `{"items": "data.tasks"}` nests the array under `data`.
A bare array has no space for pagination fields. Use an envelope for cursor responses.

## Pagination

| Key | Default | Meaning |
|---|---|---|
| `style` | `"none"` | One of the [seven styles](Pagination.md). |
| `param` | `"cursor"` | Parameter for the page position. |
| `size_param` | None | Query parameter for the page size. Omit it to use a fixed size. |
| `default_size` | `100` | Rows per page when the request omits a valid size. |
| `max_size` | `1000` | Upper limit on the requested size. |
| `page_base` | `1` | First page number or row index. Choose `0` or `1`. |
| `next_route` | None | Required route template for the `next_route` style. |

## Authentication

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
| No matching route for `next_route` | Add the continuation endpoint. |
| Missing `size_param` | Name the query parameter that controls page size. |
| Pagination on a single record | Remove the pagination settings. |
| Token lifetime under 300 seconds | Check how early the client refreshes its token. |
| ID type with few possible values | Choose a unique ID format for lookups and references. |
| Enum without a source | Mark the set as illustrative with `unconfirmed: true` or supply `source`. |

[Compare examples](Compare-Examples.md) to see how four mock APIs use these settings.

## Validate a nested route

To fetch one embedded record, give the parent and child separate path parameters.
For example, `/tasks/{taskId}/comments/{commentId}` takes `taskId` from the task and `commentId` from the child.
Set `from_embed` to `task.comments` and `single` to `true`.
Use a local path for each route and token endpoint, such as `/oauth/token`.
