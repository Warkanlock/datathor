from __future__ import annotations

import json
import re
from dataclasses import dataclass
from ipaddress import ip_address
from threading import Lock
from typing import TYPE_CHECKING

from datathor.spec import SpecError, loads
from datathor.spec.models import NUMERIC_FORMAT, SLUG_FORMAT, EmbedField, ListField, ObjectField

if TYPE_CHECKING:
    from fastapi import FastAPI
    from starlette.datastructures import State
    from starlette.types import Receive, Scope, Send

    from datathor.spec.models import FieldSpec, Spec

MAX_VALUES = 250_000
MAX_ID_WIDTH = 1024


def is_loopback(host: str | None) -> bool:
    if not host:
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def _check_size(spec: Spec) -> None:
    """Bound dashboard work before allocation. Each embed path has its own cap."""
    entities = {entity.name: entity for entity in spec.entities}
    remaining = MAX_VALUES

    def count_fields(fields: dict[str, FieldSpec], rows: int) -> None:
        nonlocal remaining
        if not rows:
            return
        for field in fields.values():
            remaining -= rows
            if isinstance(field, ListField):
                remaining -= field.count[1] * rows
            if remaining < 0:
                raise SpecError([("entities", "Reduce record or list counts to generate at most 250,000 values in the dashboard.")])
            if isinstance(field, ObjectField):
                count_fields(field.fields, rows)
            if isinstance(field, EmbedField):
                count_fields(entities[field.embed].fields, min(rows * field.count[1], field.cap))

    for entity in spec.entities:
        if len(entity.name) > MAX_ID_WIDTH:
            raise SpecError([("entities", "Use entity names of at most 1,024 characters in the dashboard.")])
        pattern = entity.id_format or ""
        if pattern.startswith(SLUG_FORMAT) and len(pattern.removeprefix(SLUG_FORMAT)) > MAX_ID_WIDTH:
            raise SpecError([(f"{entity.name}.id_format", "Use a slug prefix of at most 1,024 characters in the dashboard.")])
        if pattern.startswith(NUMERIC_FORMAT) and int(pattern.removeprefix(NUMERIC_FORMAT)) > MAX_ID_WIDTH:
            raise SpecError([(f"{entity.name}.id_format", "Use a numeric ID width of 1,024 or less in the dashboard.")])
        if not entity.embedded_only:
            count_fields(entity.fields, entity.count)


def _check_spec(spec: Spec) -> None:
    from datathor.server.ui import UI_PREFIX

    if not spec.endpoints:
        raise SpecError([("endpoints", "Add at least one endpoint to run the spec.")])
    paths = [spec.base_path + endpoint.path for endpoint in spec.endpoints]
    if spec.auth.token_path:
        paths.append(spec.auth.token_path)
    if any(path == UI_PREFIX or path.startswith(UI_PREFIX + "/") for path in paths):
        raise SpecError([("path", "The dashboard uses /_datathor. Choose another path.")])
    _check_size(spec)
    # Enum values and static metadata must round-trip through the JSON control API.
    json.dumps(spec.model_dump(mode="json"), allow_nan=False)


def _prepare(body: bytes, seed: int) -> FastAPI:
    from datathor.generate import generate
    from datathor.generate.engine import GenerationError
    from datathor.server.app import build_app

    try:
        spec = loads(body.decode("utf-8"))
        _check_spec(spec)
        return build_app(spec, generate(spec, seed=seed))
    except UnicodeDecodeError as exc:
        raise SpecError([("<root>", "Use UTF-8 for the spec.")]) from exc
    except GenerationError as exc:
        raise SpecError([("entities", str(exc))]) from exc
    except (ValueError, ArithmeticError, RecursionError, AssertionError, KeyError, re.error) as exc:
        raise SpecError([("<root>", "Cannot start this spec. Check the field ranges, ID formats and route paths.")]) from exc


class SwitchConflictError(Exception):
    """The request refers to an old mock or another switch is in progress."""


@dataclass(frozen=True)
class ActiveMock:
    app: FastAPI
    revision: int


class LiveMock:
    """Pin each request to one complete app. Keep the startup app for Restore."""

    def __init__(self, app: FastAPI) -> None:
        self.original = app
        self.active = ActiveMock(app, 0)
        self._switching = Lock()

    @property
    def state(self) -> State:
        return self.active.app.state

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        current = self.active
        if scope["type"] == "http":
            scope["datathor.live"] = (self, current)
        await current.app(scope, receive, send)

    def describe(self, current: ActiveMock) -> dict[str, str | int]:
        return {"original": self.original.state.spec.name, "modified": current.app is not self.original, "revision": current.revision}

    def switch(self, revision: str | None, body: bytes | None) -> ActiveMock:
        """Prepare a new app off the event loop. Only a complete app can replace the current one."""
        if not self._switching.acquire(blocking=False):
            raise SwitchConflictError("Another spec is starting. Wait for it to finish and reload the dashboard.")
        try:
            current = self.active
            if revision != str(current.revision):
                raise SwitchConflictError("The running mock changed. Reload the dashboard before switching specs.")
            app = self.original if body is None else _prepare(body, self.original.state.dataset.seed)
            self.active = ActiveMock(app, current.revision + 1)
            return self.active
        finally:
            self._switching.release()
