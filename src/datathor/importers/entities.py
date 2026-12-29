from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

from pydantic import AliasChoices, BaseModel, Field, StringConstraints, ValidationError, field_validator

from datathor.spec import FieldType, SpecError, loads
from datathor.spec.models import SPEC_VERSION

DEFAULT_ENTITY_COUNT = 10
DEFAULT_ID_FIELD = "id"

_TYPE_TABLE: dict[str, FieldType] = {
    "string": FieldType.STRING,
    "str": FieldType.STRING,
    "text": FieldType.STRING,
    "id": FieldType.STRING,
    "int": FieldType.INTEGER,
    "integer": FieldType.INTEGER,
    "long": FieldType.INTEGER,
    "float": FieldType.NUMBER,
    "double": FieldType.NUMBER,
    "number": FieldType.NUMBER,
    "decimal": FieldType.NUMBER,
    "bool": FieldType.BOOLEAN,
    "boolean": FieldType.BOOLEAN,
    "object": FieldType.OBJECT,
    "json": FieldType.OBJECT,
    "array": FieldType.ARRAY,
    "list": FieldType.ARRAY,
    "uuid": FieldType.UUID,
    "email": FieldType.EMAIL,
    "url": FieldType.URL,
    "uri": FieldType.URL,
    "date": FieldType.ISO_DATE,
    "datetime": FieldType.ISO_DATETIME,
    "iso8601date": FieldType.ISO_DATE,
    "iso8601datetime": FieldType.ISO_DATETIME,
    "timestamp": FieldType.ISO_DATETIME,
}

_CONTAINER_TYPES = frozenset({FieldType.OBJECT, FieldType.ARRAY})

_NAME_FORMATS: tuple[tuple[str, FieldType], ...] = (
    ("email", FieldType.EMAIL),
    ("currencycode", FieldType.CURRENCY_CODE),
    ("currency", FieldType.CURRENCY_CODE),
    ("countrycode", FieldType.COUNTRY_CODE),
    ("country", FieldType.COUNTRY_CODE),
    ("datetime", FieldType.ISO_DATETIME),
    ("date", FieldType.ISO_DATE),
)

_FOREIGN_KEY_SUFFIXES = ("_id", "_ids", "Id", "Ids")
_PLURAL_ES_SUFFIXES = ("s", "x", "z", "ch", "sh")


class ArtifactError(ValueError):
    """The input file or the resulting spec is invalid."""


_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class _Field(BaseModel):
    name: _Name
    type: str | None = None


class _Entity(BaseModel):
    name: _Name = Field(validation_alias=AliasChoices("name", "source_type", "api_name"))
    id_field: _Name | None = None
    notes: str | None = None
    fields: list[_Field]

    @field_validator("fields")
    @classmethod
    def _unique_fields(cls, fields: list[_Field]) -> list[_Field]:
        seen: set[str] = set()
        for field in fields:
            if field.name in seen:
                raise ValueError(f"duplicate field name {field.name!r}")
            seen.add(field.name)
        return fields


class _Artifact(BaseModel):
    entities: list[_Entity]


@dataclass(frozen=True)
class Gap:
    path: str
    what: str
    why: str


@dataclass(frozen=True)
class ImportResult:
    spec: dict[str, Any]
    gaps: tuple[Gap, ...]
    suggested_endpoints: tuple[str, ...]


def _normalize_type(raw: str) -> str:
    """Normalize type names such as `[Int!]!`."""
    text = raw.strip().replace("!", "")
    while text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip()
    return text.lower()


def _leaf_name(name: str) -> str:
    return name.rsplit(".", 1)[-1]


def _infer_format(name: str) -> FieldType | None:
    leaf = _leaf_name(name)
    if leaf.endswith("_at"):
        return FieldType.ISO_DATETIME
    plain = "".join(char for char in leaf if char.isalnum()).lower()
    for suffix, field_type in _NAME_FORMATS:
        if plain.endswith(suffix):
            return field_type
    return None


def _looks_like_foreign_key(name: str, id_field: str) -> bool:
    leaf = _leaf_name(name)
    if name == id_field or leaf == "id":
        return False
    return leaf.endswith(_FOREIGN_KEY_SUFFIXES)


def _pluralize(word: str) -> str:
    if word.endswith("y") and len(word) > 1 and word[-2] not in "aeiou":
        return f"{word[:-1]}ies"
    if word.endswith(_PLURAL_ES_SUFFIXES):
        return f"{word}es"
    return f"{word}s"


def _suggested_path(entity_name: str) -> str:
    parts = entity_name.split("_")
    parts[-1] = _pluralize(parts[-1])
    return "/" + "-".join(parts)


def _suggestion(entity: _Entity) -> str:
    body = json.dumps({"path": _suggested_path(entity.name), "entity": entity.name, "envelope": {"items": "items"}})
    docs = entity.notes if entity.notes and entity.notes.startswith(("http://", "https://")) else ""
    return f"# {body}  <- confirm the route" + (f" against {docs}" if docs else "")


def _convert_entity(entity: _Entity) -> tuple[dict[str, Any] | None, list[Gap]]:
    path = f"entities.{entity.name}"
    id_field = entity.id_field or DEFAULT_ID_FIELD
    fields: dict[str, str] = {}
    gaps: list[Gap] = []
    containers: list[str] = []
    foreign_keys: list[str] = []

    for field in entity.fields:
        field_path = f"{path}.fields.{field.name}"
        field_type = _TYPE_TABLE.get(_normalize_type(field.type or ""))
        if field_type in _CONTAINER_TYPES:
            containers.append(field.name)
            continue
        if field_type is None:
            field_type = FieldType.STRING
            reason = f"Unknown type {field.type!r}" if field.type else "Missing type"
            gaps.append(Gap(field_path, "field type", f"{reason}. The default is 'string'."))
        if field_type is FieldType.STRING:
            inferred = _infer_format(field.name)
            if inferred is not None:
                field_type = inferred
                gaps.append(Gap(field_path, "format inference", f"Check the format '{inferred.value}' inferred from the field name."))

        fields[field.name] = field_type.value
        if _looks_like_foreign_key(field.name, id_field):
            foreign_keys.append(field.name)

    if not fields:
        return None, [Gap(path, "usable fields", "The importer skipped this entity because it has no scalar fields.")]

    if id_field not in fields:
        fields = {id_field: FieldType.STRING.value, **fields}
        gaps.append(Gap(f"{path}.id_field", "id field", f"The importer added {id_field!r} as a string. Check the key."))
    elif entity.id_field is None:
        gaps.append(Gap(f"{path}.id_field", "id field", f"Check the default key {id_field!r}."))

    if containers:
        gaps.append(Gap(path, "nested object shape", f"Define the omitted objects or arrays ({', '.join(containers)})."))
    if foreign_keys:
        gaps.append(Gap(path, "relationship target", f"Check for references to other entities in {', '.join(foreign_keys)}."))

    return {"name": entity.name, "id_field": id_field, "count": DEFAULT_ENTITY_COUNT, "fields": fields}, gaps


def _import(body: Any, name: str, source: str) -> ImportResult:
    try:
        artifact = _Artifact.model_validate(body)
    except ValidationError as exc:
        problem = exc.errors(include_input=False)[0]
        path = ".".join(map(str, problem["loc"])) or "<root>"
        message = problem["msg"].removeprefix("Value error, ")
        raise ArtifactError(f"{source}: {path}: {message}") from exc

    entities: list[dict[str, Any]] = []
    gaps: list[Gap] = []
    suggestions: list[str] = []
    for entry in artifact.entities:
        entity, entity_gaps = _convert_entity(entry)
        gaps.extend(entity_gaps)
        if entity is not None:
            entities.append(entity)
            suggestions.append(_suggestion(entry))

    if not entities:
        raise ArtifactError(f"{source}: no usable fields. Add a scalar field to at least one entity.")

    spec = {"datathor": SPEC_VERSION, "name": name, "entities": entities, "endpoints": []}
    try:
        loads(json.dumps(spec), source=source)
    except SpecError as exc:
        raise ArtifactError(exc.render()) from exc

    gaps.extend(
        (
            Gap("entities", "enum values", "Define the allowed values for fields with a fixed set of options."),
            Gap("entities", "field nullability", "Mark fields that accept null with 'nullable'."),
            Gap("endpoints", "endpoint routes", "Add the paths and HTTP methods your client calls."),
            Gap("endpoints", "response envelope", "Set the path to the records in each response."),
            Gap("endpoints", "pagination style", "Set the pagination style and parameters for each collection."),
            Gap("auth", "auth handshake", "Configure authentication if your client needs it."),
        )
    )
    return ImportResult(spec=spec, gaps=tuple(gaps), suggested_endpoints=tuple(suggestions))


def import_entities_body(body: dict[str, Any], name: str) -> ImportResult:
    """Convert an entity list into a validated spec skeleton and a gap report."""
    return _import(body, name, name)


def import_entities(path: str | Path, name: str | None = None) -> ImportResult:
    """Read a JSON file of entities and return a validated spec skeleton and a gap report."""
    target = Path(path)
    try:
        body = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise ArtifactError(f"{target}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ArtifactError(f"{target}: line {exc.lineno} column {exc.colno}: {exc.msg}") from exc
    stem = target.stem.removesuffix("-entities").removesuffix("_entities")
    return _import(body, name or stem or target.stem, str(target))
