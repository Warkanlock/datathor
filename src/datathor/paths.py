from __future__ import annotations

from typing import Any

PATH_SEPARATOR = "."


def set_path(body: dict[str, Any], path: str, value: Any) -> None:
    """
    Write a value at a dotted path, and create every intermediate dict.

    An empty path is not valid here: a bare top-level array has no key to write to, so
    the caller handles that case before it reaches this function.
    """
    if not path:
        raise ValueError("set_path needs a non-empty path")
    parts = path.split(PATH_SEPARATOR)
    holder = body
    for part in parts[:-1]:
        step = holder.get(part)
        if not isinstance(step, dict):
            step = {}
            holder[part] = step
        holder = step
    holder[parts[-1]] = value


def get_path(body: Any, path: str, default: Any = None) -> Any:
    """Read the value at a dotted path. An empty path gives the body itself."""
    if not path:
        return body
    step = body
    for part in path.split(PATH_SEPARATOR):
        if not isinstance(step, dict) or part not in step:
            return default
        step = step[part]
    return step
