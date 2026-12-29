# Design decisions

## Compare full records after a retry

A row count can stay correct when a client repeats one row and skips another.
The [invoice replay](../examples/retry.py) selects expected rows independently from the seeded dataset.
It compares all fields in order after the retry. A count alone cannot pass this check.

## Preserve the caller's envelope

Two valid declarations can have different meanings.
Omit the envelope on a single route to return the record directly. Set an empty object to wrap it under `items`.
[Export tests](../tests/server/ui/test_routes.py) load the saved spec into another app and compare actual HTTP responses.

## Let the importer report gaps

An entity list can describe fields without routes, authentication, or pagination.
The [importer](../src/datathor/importers/entities.py) validates its output for both the CLI and Python callers.
It reports suggested endpoints separately. A suggestion never mounts a route.
Use [the import example](../examples/connectors/README.md) to see what needs a decision.

## Keep filters local to each request

A query can narrow a collection before pagination. Each request scans that collection in memory.
A scan adds work on every page. It also avoids a second index that can disagree with mutable rows.
The [benchmark](benchmarks.md) includes a filtered sync so changes to this trade-off stay measurable.
