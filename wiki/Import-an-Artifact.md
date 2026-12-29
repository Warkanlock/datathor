# Import an artifact

`datathor import` reads a UTF-8 JSON file that lists entities and fields.
It writes a draft spec and reports the decisions you need to make before a client can use it.

## Prepare the input file

Save this entity list as `catalog-entities.json`. Each dataset has a key, a row count, an availability flag, a creation time and tags.

```json
{
  "entities": [
    {
      "name": "dataset",
      "id_field": "key",
      "fields": [
        { "name": "key", "type": "string" },
        { "name": "rows", "type": "integer" },
        { "name": "available", "type": "boolean" },
        { "name": "created_at", "type": "string" },
        { "name": "tags", "type": "array" }
      ]
    }
  ]
}
```

The artifact lists fields as an array of objects. The [spec](Write-a-Spec.md) maps each field name to its type or generator.

## Review the import

Use the [CLI](Install-and-Run.md) to write the draft. Inspect its first entity with `jq`.

```bash
datathor import catalog-entities.json --out draft.json
jq '.entities[0].fields' draft.json
```

```json
{
  "key": "string",
  "rows": "integer",
  "available": "boolean",
  "created_at": "iso_datetime"
}
```

The gap report explains two differences between the input and the draft.

| Field | Import result | Decision |
|---|---|---|
| `created_at` | The `_at` suffix suggests `iso_datetime`. | Keep this format if the client expects a UTC timestamp. |
| `tags` | The importer skips the array because its elements have no type. | Use `list` for scalar values or `embed` for child records. |

The importer also suggests a route for each entity. It leaves `endpoints` empty until you confirm the paths and methods.

## Add tags and a collection route

For this API, a dataset has one to three tags. The client reads all ten datasets from `GET /datasets`.
Apply both changes to the draft with `jq`.

```bash
jq '.entities[0].fields.tags = {"list": "word", "count": [1, 3]}
    | .endpoints = [{"path": "/datasets", "entity": "dataset"}]' \
  draft.json > catalog.json
```

The complete `catalog.json` spec looks like this.

```json
{
  "datathor": "1",
  "name": "catalog",
  "entities": [
    {
      "name": "dataset",
      "id_field": "key",
      "count": 10,
      "fields": {
        "key": "string",
        "rows": "integer",
        "available": "boolean",
        "created_at": "iso_datetime",
        "tags": { "list": "word", "count": [1, 3] }
      }
    }
  ],
  "endpoints": [
    { "path": "/datasets", "entity": "dataset" }
  ]
}
```

## Check the response

```bash
datathor validate catalog.json --strict
datathor serve catalog.json --port 9999 --seed 42
```

In a second terminal, count the records and inspect the first dataset.

```bash
curl -fsS localhost:9999/datasets | jq '{count: (.items | length), first: .items[0]}'
```

```json
{
  "count": 10,
  "first": {
    "key": "dataset-0001",
    "rows": 689,
    "available": true,
    "created_at": "2023-04-30T08:23:47Z",
    "tags": ["find", "structure"]
  }
}
```

## Artifact keys

| Key | What to supply |
|---|---|
| `entities` | A list of objects with unique names. |
| `name` | An entity name. The importer also accepts `source_type` or `api_name` when `name` is absent. |
| `id_field` | Optional primary key. The default is `id`. If the key field is missing, the importer adds it as a string. |
| `fields` | A list of objects. Each field needs a nonempty `name` that is unique within the entity. |
| `type` | Optional field type, such as `integer`, `boolean`, `string`, `date` or `datetime`. |
| `notes` | Optional entity text. If it starts with `http://` or `https://`, the report includes it beside the suggested route. |

For unknown or missing types, the importer starts with `string` and checks the field name for a more specific format.
It skips objects, arrays and entities without scalar fields. The report identifies the omissions.
Import fails if no usable entity remains, a list has the wrong shape or names conflict.

## Save the report separately

Omit `--out` to write JSON to standard output. The gap report and suggested routes go to standard error.
From the project root, try the [tracker example](Build-a-Tracker-Mock.md).

```bash
datathor import examples/connectors/tracker-entities.json > skeleton.json 2> gaps.txt
datathor validate skeleton.json
```

The draft contains ten scalar fields across three entities. Check `gaps.txt` for the omitted `metrics` and `comments` fields.

The importer takes the spec name from the filename. It removes the extension and a trailing `-entities` or `_entities`.
Use `--name` to override that name.
