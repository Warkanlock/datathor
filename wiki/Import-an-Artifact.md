# Infer a spec from a JSON response or import a field list

Use `datathor infer` with a sample JSON response. If the docs only describe the fields, use `datathor import` with a field list.

## Start with a sample response

[Install the CLI](Install-and-Run.md) and open a new directory. Save this example as `response.json`.

```json
{
  "data": {
    "items": [
      { "id": 7, "title": "Review draft", "done": false }
    ]
  }
}
```

```bash
datathor infer response.json --path /tasks --save "Task board" --seed 42
datathor serve --saved "Task board"
```

In a second terminal, read the first task with curl and jq.

```bash
curl -fsS localhost:9999/tasks | jq '.data.items[0]'
```

The mock returns ten generated tasks under `data.items`. It uses the sample to choose field types and generates new values.
To edit the spec first, run `datathor infer response.json --path /tasks --out spec.json`.
Add [authentication](Authenticate-a-Client.md) or [pagination](Pagination.md) if your client needs them.
Use `datathor save "Task board" spec.json --replace` to update the saved mock. Restart it to load the changes.

## Choose the records

Pass a JSON object or an array of objects. Use at most 100,000 characters.

| Option | Effect |
|---|---|
| `--path /tasks` | Set the collection route. The default is `/records`. |
| `--count 25` | Set the number of records from 1 to 1,000. The default is 10. |
| `--collection data.items` | Select a list by its path when the response contains multiple lists. |
| `--whole` | Treat the entire object as one record and keep its lists inside it. |
| `--out spec.json` | Write the spec to a file. |
| `--save "Task board"` | Save the spec by name and print the command to start it. |
| `--seed 42` | Set the seed for `--save`. New entries default to 0. |
| `--replace` | Allow `--save` to update an existing entry. Keep its seed unless you supply `--seed`. |

Use either `--save` or `--out`. Omit both to print JSON to standard output.
With `infer`, both `--replace` and `--seed` require `--save`.

Choose either `--collection` or `--whole` to override automatic selection.
For a single object, the spec includes both the collection route and a lookup route by ID.
If datathor finds no ID field, it adds one. Review warnings on standard error.

To pipe JSON into the command, use `-` or omit the file argument.

```bash
printf '%s\n' '{"id":7,"title":"Review draft"}' | datathor infer - --path /tasks
```

With the server running, you can try another sample in the [dashboard](Control-the-Mock.md).
Open **Spec → From JSON**, paste the response, set the route and choose **Run spec**.
Choose **Send** in **Endpoints** to inspect the new response.
To keep a spec without running it, choose **Save** in **From JSON**. Run it later from **Spec → Saved**.
Stop the server with `Ctrl+C` before reusing port 9999.

## Start with a field list

`datathor import` turns a JSON field list into a draft spec. Add the route and check the result against the docs.

Suppose the docs for `GET /datasets` say the response contains an `items` array. Each item describes a dataset.

| What the docs say | What to put in the spec |
|---|---|
| `key` uniquely identifies a dataset. | Use `key` as the ID field. |
| `rows` is an integer and `available` is a boolean. | Keep both field types so your client receives numbers and booleans. |
| `created_at` contains a UTC timestamp. | Check that the importer selects `iso_datetime`. |
| `tags` contains one to three strings. | Add a list generator after the import. |

## Prepare the input file

You can write the field list by hand or ask a coding assistant to extract it.
Give the assistant the endpoint docs, this prompt and the example JSON below.

```text
Read the response schema for GET /datasets. Use the example below as the input format for datathor import.
Create one entity for each type of record in items. Keep the documented field names and types.
Set id_field to the unique identifier. List any missing details separately so I can review them.
```

Save the entity list as `catalog-entities.json` in UTF-8. The importer reads this file locally. It does not fetch the documentation URL.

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

Check the spec and start the mock. Keep the spec, seed and package versions fixed to generate the same records again.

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

Compare the field names and types with the docs. Check that `tags` contains one to three strings.
[Point your client](Point-a-Connector-at-the-Mock.md) at `http://127.0.0.1:9999` and request `/datasets`. The client now reads the local data.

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
