from __future__ import annotations

import json
import math
from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING

from datathor.spec.infer import infer_spec

if TYPE_CHECKING:
    from typing import Any, BinaryIO

MAX_SAMPLE_CHARS = 100_000
MAX_JSON_DEPTH = 128


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError(f"Duplicate field {name!r}. Keep only one value for each field.")
        fields[name] = value
    return fields


def _number(token: str) -> float:
    # The browser infers numeric types from finite double values. No sample number goes into the spec.
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("Use finite JSON numbers.")
    return value


def _check_depth(value: object, depth: int = 0) -> None:
    if depth > MAX_JSON_DEPTH:
        raise ValueError(f"Use at most {MAX_JSON_DEPTH} levels of JSON nesting.")
    if isinstance(value, dict | list):
        for child in value.values() if isinstance(value, dict) else value:
            _check_depth(child, depth + 1)


def infer_response(source: Path | BinaryIO, *, path: str, count: int, collection: str | None) -> tuple[dict[str, Any], list[str]]:
    """Read a UTF-8 sample from a file or stream and infer its mock spec."""
    with source.open("rb") if isinstance(source, Path) else nullcontext(source) as stream:
        data = stream.read(MAX_SAMPLE_CHARS * 4 + 1)
    text = data.decode("utf-8")
    # JavaScript counts UTF-16 code units, including both halves of a surrogate pair.
    if len(text.encode("utf-16-le")) > MAX_SAMPLE_CHARS * 2:
        raise ValueError("Use a shorter response with up to 100,000 characters.")
    try:
        sample = json.loads(text, object_pairs_hook=_unique_fields, parse_int=_number, parse_float=_number, parse_constant=_number)
    except RecursionError as exc:
        raise ValueError(f"Use at most {MAX_JSON_DEPTH} levels of JSON nesting.") from exc
    _check_depth(sample)
    return infer_spec(sample, path=path, count=count, collection=collection)
