# Import an artifact

`datathor import` reads the `entities` list in a UTF-8 JSON file. It copies entity and field names
into a spec skeleton and validates it. Add endpoints before you serve the spec.

## Try the sample

Run these commands from the repository root.

```bash
datathor import examples/connectors/ledger-entities.json --out skeleton.json
datathor validate skeleton.json
```

The sample has three entities. The importer writes ten scalar fields to `skeleton.json`.
It lists the two omitted fields, `totalAmount` and `lines`, in the gap report.

Omit `--out` to write JSON to standard output. The gap report and suggested routes go
to standard error. Use `--name` to set the spec name. By default, the importer removes
the file extension and a trailing `-entities` or `_entities` from the file name.

## Prepare your own file

Save this example as `catalog-entities.json`.

```json
{
  "entities": [
    {
      "name": "product",
      "id_field": "sku",
      "fields": [
        { "name": "sku", "type": "string" },
        { "name": "quantity", "type": "integer" },
        { "name": "available", "type": "boolean" }
      ]
    }
  ]
}
```

| Key | Meaning |
|---|---|
| `entities` | A list of objects with unique entity names. |
| `name` | The entity name. The importer also accepts `source_type` or `api_name` when `name` is absent. |
| `id_field` | Optional primary key. The default is `id`. If the field is missing, the importer adds it as a string. |
| `fields` | A list of objects. Each field needs a nonempty `name` that is unique within the entity. |
| `type` | Optional field type. Examples include `integer`, `boolean`, `string`, `date`, and `datetime`. |
| `notes` | Optional text. A URL that starts with `http://` or `https://` appears beside the suggested route. |

The importer uses `string` for missing and unknown types. It can infer a string format from the field name.
For example, it assigns `iso_datetime` to `created_at`. The gap report lists each inference.

The importer omits objects and arrays. It skips an entity that has no scalar fields
and reports the omission. If no entity has a scalar field, the import fails.
Malformed lists and duplicate names also stop the import before the command writes a spec.

## Add a route

```bash
datathor import catalog-entities.json --out catalog.json
```

The importer suggests routes in the report and leaves `endpoints` empty.
To serve a product list, replace `endpoints` in `catalog.json` with this array.

```json
[
  {
    "path": "/products",
    "entity": "product",
    "envelope": { "items": "items" },
    "pagination": { "style": "none" }
  }
]
```

```bash
datathor validate catalog.json
datathor serve catalog.json --port 9999 --seed 42
```

In a second terminal, request the collection.

```bash
curl -fsS localhost:9999/products | jq '.items | length'
# 10
```

See [Build a Ledger mock](Build-a-Ledger-Mock.md) to add nested fields,
relationships, pagination, and authentication.
