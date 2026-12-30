from __future__ import annotations

import json
import re
from contextlib import contextmanager
from dataclasses import dataclass
from ipaddress import ip_address
from threading import Lock
from typing import TYPE_CHECKING

from datathor.server import library
from datathor.server.library import ConflictError, SavedSpec
from datathor.spec import SpecError, loads
from datathor.spec.models import NUMERIC_FORMAT, SLUG_FORMAT, EmbedField, ListField, ObjectField

if TYPE_CHECKING:
    from collections.abc import Iterator

    from fastapi import FastAPI
    from starlette.datastructures import State
    from starlette.types import Receive, Scope, Send

    from datathor.spec.models import FieldSpec, Spec

MAX_SPEC_BYTES = 1024 * 1024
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


class SpecTooLargeError(Exception):
    """The submitted or stored spec exceeds the dashboard limit."""


def _prepare(body: bytes, seed: int) -> FastAPI:
    from datathor.generate import generate
    from datathor.generate.engine import GenerationError
    from datathor.server.app import build_app

    if len(body) > MAX_SPEC_BYTES:
        raise SpecTooLargeError
    try:
        spec = loads(body.decode("utf-8"))
        _check_spec(spec)
        app = build_app(spec, generate(spec, seed=seed))
    except UnicodeDecodeError as exc:
        raise SpecError([("<root>", "Use UTF-8 for the spec.")]) from exc
    except GenerationError as exc:
        raise SpecError([("entities", str(exc))]) from exc
    except (ValueError, ArithmeticError, RecursionError, AssertionError, KeyError, re.error) as exc:
        raise SpecError([("<root>", "Cannot start this spec. Check the field ranges, ID formats and route paths.")]) from exc
    app.state.spec_body = body
    return app


def _save(name: str, body: bytes, seed: int, target: tuple[int, int] | None) -> SavedSpec:
    # Check that the saved copy can run before we replace a working spec.
    candidate = _prepare(body, seed)
    return library.save_spec(name, body.decode("utf-8"), seed, len(candidate.state.spec.endpoints), target)


def save_named_spec(name: str, body: bytes, *, seed: int | None = None, replace: bool = False) -> SavedSpec:
    """Save without a running server. A replacement keeps the previous seed unless the caller supplies one."""
    name = library.label(name)
    if replace:
        try:
            previous, _ = library.read_by_name(name)
        except library.MissingSpecError:
            pass
        else:
            # Check the version again at commit time in case a dashboard saved during generation.
            target = (previous.id, previous.version)
            return _save(previous.name, body, previous.seed if seed is None else seed, target)
    return _save(name, body, 0 if seed is None else seed, None)


def build_saved_app(entry: SavedSpec, text: str, *, seed: int | None = None) -> FastAPI:
    """Use the same validation and generation limits for both ways to run a saved spec."""
    app = _prepare(text.encode("utf-8"), entry.seed if seed is None else seed)
    app.state.saved = entry
    return app


@dataclass(frozen=True)
class ActiveMock:
    app: FastAPI
    revision: int

    def spec_bytes(self) -> bytes:
        if body := getattr(self.app.state, "spec_body", None):
            return body
        spec = self.app.state.spec
        pretty = spec.model_dump_json(indent=2).encode("utf-8")
        return pretty if len(pretty) <= MAX_SPEC_BYTES else spec.model_dump_json().encode("utf-8")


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

    def describe(self, current: ActiveMock) -> dict[str, object]:
        original = getattr(self.original.state, "saved", None) or self.original.state.spec
        info: dict[str, object] = {"original": original.name, "modified": current.app is not self.original, "revision": current.revision}
        if saved := getattr(current.app.state, "saved", None):
            info["saved"] = {"id": saved.id, "name": saved.name, "version": saved.version}
        return info

    @contextmanager
    def _change(self, revision: int) -> Iterator[ActiveMock]:
        if not self._switching.acquire(blocking=False):
            raise ConflictError("Another spec operation is in progress. Wait for it to finish and reload the dashboard.")
        try:
            current = self.active
            if revision != current.revision:
                raise ConflictError("The running mock changed. Reload the dashboard before continuing.")
            yield current
        finally:
            self._switching.release()

    def switch(self, revision: int, body: bytes | None, *, target: tuple[int, int] | None = None) -> ActiveMock:
        """Only a complete app can replace the current one."""
        with self._change(revision) as current:
            if target is not None:
                app = build_saved_app(*library.read_spec(*target))
            elif body is not None:
                app = _prepare(body, current.app.state.dataset.seed)
            else:
                app = self.original
            self.active = ActiveMock(app, current.revision + 1)
            return self.active

    def save(self, revision: int, name: str, text: str | None, target: tuple[int, int] | None) -> SavedSpec:
        with self._change(revision) as current:
            seed = current.app.state.dataset.seed
            body = current.spec_bytes() if text is None else text.encode("utf-8")
            return _save(name, body, seed, target)

    def delete(self, revision: int, entry_id: int, version: int) -> None:
        with self._change(revision):
            library.delete_spec(entry_id, version)
