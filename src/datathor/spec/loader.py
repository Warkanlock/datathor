from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from datathor.spec.models import FieldType, Spec

if TYPE_CHECKING:
    from pydantic_core import ErrorDetails

_KIND_TAGS = frozenset({"scalar", "enum", "decimal", "integer_range", "ref", "embed", "list", "object"})


class SpecError(Exception):
    """A spec that cannot load. Every problem names the JSON path that carries it."""

    def __init__(self, problems: list[tuple[str, str]], source: str | None = None) -> None:
        self.problems = problems
        self.source = source
        super().__init__(self.render())

    def render(self) -> str:
        head = f"{self.source}: " if self.source else ""
        if len(self.problems) == 1:
            path, message = self.problems[0]
            return f"{head}{path}: {message}"
        lines = [f"{head}{len(self.problems)} problems"]
        lines.extend(f"  {path}: {message}" for path, message in self.problems)
        return "\n".join(lines)


def _expand_field(raw: Any) -> Any:
    """
    Turn a shorthand field declaration into a tagged model payload.

    The spec is hand-written, so `"email"` and `{"ref": "project.id"}` are the forms a
    reader writes. The models need a `kind` tag to pick a branch.
    """
    if isinstance(raw, str):
        return {"kind": "scalar", "type": raw}
    if not isinstance(raw, dict):
        return raw

    body = dict(raw)
    # An explicit kind still needs its children expanded, so a reader can mix an explicit
    # tag with shorthand inside it.
    if isinstance(body.get("fields"), dict):
        body["fields"] = {name: _expand_field(value) for name, value in body["fields"].items()}
    if "kind" in body:
        return body

    if "enum" in body:
        body["kind"] = "enum"
    elif "ref" in body:
        body["kind"] = "ref"
    elif "decimal" in body:
        body["kind"] = "decimal"
    elif "embed" in body:
        body["kind"] = "embed"
    elif "list" in body:
        body["kind"] = "list"
    elif "fields" in body:
        body["kind"] = "object"
    elif body.get("integer") is True:
        body["kind"] = "integer_range"
    elif body.get("type") == "integer" and ("min" in body or "max" in body):
        # `{"type": "integer", "min": 0, "max": 10}` is what a reader writes. Routing it to
        # `scalar`, which forbids extras, answered "Extra inputs are not permitted" on min.
        body["kind"] = "integer_range"
        body["integer"] = True
        body.pop("type")
    elif "type" in body:
        body["kind"] = "scalar"
    return body


def normalize(raw: Any) -> Any:
    """Expand every shorthand in a raw spec body. Leaves an already-tagged body unchanged."""
    if not isinstance(raw, dict):
        return raw
    body = dict(raw)
    entities = body.get("entities")
    if isinstance(entities, list):
        expanded = []
        for entity in entities:
            if not isinstance(entity, dict):
                expanded.append(entity)
                continue
            entity_body = dict(entity)
            fields = entity_body.get("fields")
            if isinstance(fields, dict):
                entity_body["fields"] = {name: _expand_field(value) for name, value in fields.items()}
            expanded.append(entity_body)
        body["entities"] = expanded
    return body


def _readable_path(loc: tuple[Any, ...]) -> str:
    # Only the tag after a field name is internal. A user can name a field "ref" or "list".
    parts = [str(part) for index, part in enumerate(loc) if not (index >= 2 and loc[index - 2] == "fields" and part in _KIND_TAGS)]
    return ".".join(parts) if parts else "<root>"


def _drop_cascades(problems: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """
    Remove a problem whose path only contains a deeper problem.

    One bad field type also fails the parent collection's minimum length. Reporting
    both sends the reader to the wrong place.
    """
    parents: set[str] = set()
    for path, _ in problems:
        while "." in path:
            path = path.rsplit(".", 1)[0]
            if path in parents:
                break
            parents.add(path)
    return [(path, message) for path, message in problems if path not in parents]


def _validation_message(error: ErrorDetails) -> str:
    kind, location = error["type"], error["loc"]
    if kind == "enum" and location[-2:] in {("scalar", "type"), ("list", "list")}:
        from difflib import get_close_matches

        value = error.get("input")
        if isinstance(value, str) and len(value) <= 32:
            choices = [field.value for field in FieldType if field not in {FieldType.OBJECT, FieldType.ARRAY}]
            matches = get_close_matches(value.lower(), choices, n=1, cutoff=0.8)
            if matches:
                return f'Unknown field type. Did you mean "{matches[0]}"?'
        return 'Use a field type such as "string", "integer" or "boolean".'
    if kind in {"union_tag_not_found", "union_tag_invalid", "model_attributes_type"}:
        return 'Use a field type such as "string" or an object such as {"type": "integer"}.'
    if kind == "model_type" and not location:
        return 'Use a JSON object with a "name" and an "entities" array.'
    if kind == "too_short" and location == ("entities",):
        return "Add at least one entity."
    return {
        "missing": "Add this required property.",
        "extra_forbidden": "Check the spelling or remove this property.",
    }.get(kind, error["msg"].removeprefix("Value error, "))


def loads(text: str, source: str | None = None) -> Spec:
    """Parse and validate a spec from JSON text."""
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SpecError([(f"line {exc.lineno} column {exc.colno}", exc.msg)], source) from exc

    try:
        return Spec.model_validate(normalize(raw))
    except ValidationError as exc:
        problems = [(_readable_path(error["loc"]), _validation_message(error)) for error in exc.errors(include_url=False)]
        raise SpecError(_drop_cascades(problems), source) from exc


def load(path: str | Path) -> Spec:
    """Read and validate a spec file."""
    target = Path(path)
    try:
        text = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SpecError([("<file>", str(exc))], str(target)) from exc
    return loads(text, source=str(target))
