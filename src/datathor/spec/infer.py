from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from datathor.spec.loader import SpecError, loads
from datathor.spec.models import DEFAULT_NULL_RATE, SPEC_VERSION

if TYPE_CHECKING:
    from collections.abc import Iterator

_COLLECTION_KEYS = {"items", "data", "records", "results", "rows"}
_ID_TYPES = ("string", "integer", "uuid")
_MAX_FIELDS = 200
_MAX_DEPTH = 8
_MAX_LIST = 10
_NOT_AN_INDEX = 2**32 - 1
_STRING_TYPES = (
    ("iso_date", re.compile(r"\d{4}-\d{2}-\d{2}\Z", re.ASCII)),
    ("iso_datetime", re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)?\Z", re.ASCII | re.IGNORECASE)),
    ("uuid", re.compile(r"[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\Z", re.ASCII | re.IGNORECASE)),
    ("email", re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+\Z")),
    ("url", re.compile(r"https?://", re.ASCII | re.IGNORECASE)),
)


def _entries(obj: dict[str, Any]) -> Iterator[tuple[str, Any]]:
    # JavaScript visits array index keys first. This affects embedded entity names and the order of warnings.
    def index(key: str) -> int:
        if isinstance(key, str) and re.fullmatch(r"0|[1-9][0-9]{0,9}", key):
            return min(int(key), _NOT_AN_INDEX)
        return _NOT_AN_INDEX

    for key in sorted(obj, key=index):
        yield key, obj[key]


def _valid_key(key: str) -> bool:
    return isinstance(key, str) and bool(key.strip()) and not re.search(r"[\x00-\x1f\ud800-\udfff]", key)


def _integer(value: object) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool)) or (isinstance(value, float) and value.is_integer())


def _collection_paths(obj: dict[str, Any], prefix: str = "", depth: int = 0) -> Iterator[tuple[str, list[Any]]]:
    for key, value in _entries(obj):
        if not _valid_key(key) or "." in key:
            continue
        path = prefix + key
        if isinstance(value, list) and (any(isinstance(item, dict) for item in value) or (not value and key.lower() in _COLLECTION_KEYS)):
            yield path, value
        elif isinstance(value, dict) and depth < 3:
            yield from _collection_paths(value, path + ".", depth + 1)


def _records(sample: object, collection: str | None) -> tuple[list[dict[str, Any]], str]:
    if not isinstance(sample, dict | list):
        raise ValueError("Paste one JSON object or an array of records.")  # noqa: TRY004 - A JSON scalar is valid input but not a record.
    paths = dict(_collection_paths(sample)) if isinstance(sample, dict) else {}
    if collection is None and paths and "id" not in sample and "key" not in sample:
        for path in paths:
            if path.rsplit(".", 1)[-1].lower() in _COLLECTION_KEYS or len(paths) == 1:
                collection = path
                break
    if collection and collection not in paths:
        raise ValueError("Select a collection from the sample.")
    rows = sample if isinstance(sample, list) else [sample]
    if collection:
        rows = paths[collection]
    if not rows or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Include at least one object and use only objects in the record list.")
    return rows, collection or ""


def _envelope(sample: dict[str, Any], collection: str, warnings: list[str]) -> dict[str, str]:
    envelope = {"items": collection}
    omitted = False

    def visit(obj: dict[str, Any], prefix: str, depth: int) -> None:
        nonlocal omitted
        for key, value in _entries(obj):
            if not _valid_key(key) or "." in key:
                omitted = True
                continue
            path = prefix + key
            if path == collection:
                continue
            if isinstance(value, dict) and depth < 4:
                visit(value, path + ".", depth + 1)
            elif "total" not in envelope and key.lower() in {"total", "count", "totalcount", "total_count"} and _integer(value):
                envelope["total"] = path
            elif "has_more" not in envelope and key.lower() in {"hasmore", "has_more"} and isinstance(value, bool):
                envelope["has_more"] = path
            else:
                omitted = True

    visit(sample, "", 0)
    if omitted:
        warnings.append("The spec omits extra response metadata. Add pagination or other fields to the envelope if needed.")
    return envelope


def _scalar_type(values: list[Any], label: str) -> str:
    if all(isinstance(value, bool) for value in values):
        return "boolean"
    if all(_integer(value) for value in values):
        return "integer"
    if all(_integer(value) or (isinstance(value, float) and math.isfinite(value)) for value in values):
        return "number"
    if not all(isinstance(value, str) for value in values):
        raise ValueError(f"{label} mixes types. Use one type for this field.")
    for kind, pattern in _STRING_TYPES:
        if all(pattern.match(value) for value in values):
            return kind
    return "string"


def _choose_id(fields: dict[str, Any], warnings: list[str]) -> str:
    keys = [key for key, kind in fields.items() if kind in _ID_TYPES and re.fullmatch(r"[a-zA-Z_]\w*", key, re.ASCII)]
    for key in keys:
        if key.lower() == "id":
            return key
    for key in keys:
        if key.lower() in {"key", "uuid"}:
            return key
    for key in keys:
        if key.endswith(("_id", "Id")):
            return key
    key = "id"
    while key in fields:
        key = "_" + key
    fields[key] = "integer"
    warnings.append(f"Added a numeric {key} field to identify each record.")
    return key


@dataclass
class _Shape:
    name: str
    entities: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)
    field_count: int = 0

    def fields(self, rows: list[dict[str, Any]], prefix: str = "", depth: int = 0) -> dict[str, Any]:
        if depth > _MAX_DEPTH:
            raise ValueError("Use a sample with at most eight levels of nested fields.")
        columns: dict[str, list[Any]] = {}
        for row in rows:
            for key, value in _entries(row):
                if not _valid_key(key):
                    raise ValueError("Use nonempty field names without control characters.")
                if key not in columns:
                    self.field_count += 1
                    if self.field_count > _MAX_FIELDS:
                        raise ValueError("Use a smaller sample with at most 200 fields.")
                    columns[key] = []
                if value is not None:
                    columns[key].append(value)
        return {key: self._field(values, prefix + key, depth, nullable=len(values) < len(rows)) for key, values in columns.items()}

    def _field(self, values: list[Any], label: str, depth: int, *, nullable: bool) -> str | dict[str, Any]:
        if not values:
            self.warnings.append(f"{label} only contains nulls. Add a value to infer its type.")
            return {"type": "string", "nullable": True, "null_rate": 1}
        if all(isinstance(value, dict) for value in values):
            fields = self.fields(values, label + ".", depth + 1)
            return {"fields": fields, "nullable": True, "null_rate": DEFAULT_NULL_RATE} if nullable else {"fields": fields}
        if all(isinstance(value, list) for value in values):
            return self._list(values, label, depth, nullable=nullable)
        kind = _scalar_type(values, label)
        return {"type": kind, "nullable": True} if nullable else kind

    def _list(self, arrays: list[list[Any]], label: str, depth: int, *, nullable: bool) -> dict[str, Any]:
        if nullable:
            self.warnings.append(f"{label} can generate an empty list in place of null or missing arrays.")
        members = [member for array in arrays for member in array]
        if not members:
            self.warnings.append(f"{label} is empty. Add a list item to infer its type.")
            return {"list": "string", "count": [0, 0]}
        low = 0 if nullable else min(map(len, arrays))
        high = max(map(len, arrays))
        if high > _MAX_LIST:
            self.warnings.append(f"{label} generates at most 10 items per record.")
        bounds = [min(low, _MAX_LIST), min(high, _MAX_LIST)]
        if any(isinstance(item, list) for item in members):
            raise ValueError(f"{label} contains nested arrays. Use a list of objects or scalar values.")
        if None in members:
            raise ValueError(f"Remove null items from {label} to infer its list type.")
        if not all(isinstance(item, dict) for item in members):
            return {"list": _scalar_type(members, label + "[]"), "count": bounds}
        child: dict[str, Any] = {"name": f"{self.name}_child_{len(self.entities)}", "embedded_only": True}
        self.entities.append(child)
        fields = self.fields(members, label + "[].", depth + 1)
        if not fields:
            raise ValueError(f"Add a field to the objects in {label}.")
        child["fields"] = fields
        # Embedded records need no ID. Keep a structured or nullable id out of the sequence generator.
        if "id" in fields and fields["id"] not in _ID_TYPES:
            child["id_field"] = ""
        return {"embed": child["name"], "count": bounds}


def infer_spec(sample: object, *, path: str = "/records", count: int = 10, collection: str | None = None) -> tuple[dict[str, Any], list[str]]:
    """Infer a mock spec from JSON data. An empty collection path keeps the whole object as one record."""
    if not re.fullmatch(r"(?:/[a-zA-Z0-9._~-]+)+/?", path) or any(part in {".", ".."} for part in path.split("/")):
        raise ValueError("Use a path like /v1/tasks without a host, query or path parameters.")
    if path.split("/")[1] == "_datathor":
        raise ValueError("The dashboard uses /_datathor. Choose another path.")
    if not _integer(count) or not 1 <= count <= 1000:
        raise ValueError("Choose a whole number from 1 to 1,000 records.")
    rows, selected = _records(sample, collection)
    name = re.sub(r"[^a-zA-Z0-9_]", "_", path.rstrip("/").rsplit("/", 1)[-1])[:64]
    root: dict[str, Any] = {"name": name, "count": count}
    shape = _Shape(name, [root])
    fields = shape.fields(rows)
    if not fields:
        raise ValueError("Add a field to the sample record.")
    root["id_field"] = _choose_id(fields, shape.warnings)
    root["fields"] = fields
    envelope = _envelope(sample, selected, shape.warnings) if selected and isinstance(sample, dict) else {"items": ""}
    endpoints: list[dict[str, Any]] = [{"path": path, "entity": name, "envelope": envelope}]
    if isinstance(sample, dict) and not selected:
        endpoints.append({"path": path.rstrip("/") + "/{" + root["id_field"] + "}", "entity": name, "single": True})
    spec = {"datathor": SPEC_VERSION, "name": name, "entities": shape.entities, "endpoints": endpoints}
    try:
        loads(json.dumps(spec))
    except SpecError as exc:
        raise ValueError(str(exc)) from exc
    return spec, shape.warnings
