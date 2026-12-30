from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from datathor.server import library
from datathor.server.live import MAX_SPEC_BYTES, SpecTooLargeError, is_loopback
from datathor.spec import SpecError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from fastapi import FastAPI

    from datathor.server.live import ActiveMock, LiveMock
    from datathor.spec.models import Spec

session_router = APIRouter(prefix="/api")
NO_STORE = {"Cache-Control": "no-store"}
# A JSON string can escape each input byte as six ASCII characters.
MAX_SAVE_BYTES = MAX_SPEC_BYTES * 6 + 2048
MAX_INTEGER = 2**63 - 1


def _endpoint_view(spec: Spec) -> list[dict[str, Any]]:
    id_fields = {entity.name: entity.id_field for entity in spec.entities}
    return [
        {
            "method": endpoint.method,
            "url": f"{spec.base_path}{endpoint.path}",
            "entity": endpoint.entity,
            "id_field": id_fields[endpoint.entity],
            "filters": list(endpoint.filters),
            "single": endpoint.single,
            "style": endpoint.pagination.style.value,
            "items_path": "<bare record>" if endpoint.single and not endpoint.wraps_single else endpoint.envelope.items or "<bare array>",
            "cursor_path": endpoint.envelope.cursor,
            "continuation_path": getattr(endpoint.envelope, field) if (field := endpoint.continuation_field) else None,
            "size_param": endpoint.pagination.size_param,
            "default_size": endpoint.pagination.default_size,
            "max_size": endpoint.pagination.max_size,
            "page_param": endpoint.pagination.param,
            "next_route": endpoint.pagination.next_route,
            "page_base": endpoint.pagination.page_base,
        }
        for endpoint in spec.endpoints
    ]


def _summary(app: FastAPI) -> dict[str, Any]:
    spec: Spec = app.state.spec
    dataset = app.state.dataset
    return {
        "name": spec.name,
        "pid": os.getpid(),
        "base_path": spec.base_path,
        "seed": dataset.seed,
        "auth": spec.auth.model_dump(mode="json"),
        "warnings": list(spec.warnings),
        "entities": [
            {
                "name": entity.name,
                "id_field": entity.id_field,
                "rows": dataset.count(entity.name),
                "embedded_only": entity.embedded_only,
                "fields": list(entity.fields),
                "depends_on": list(entity.depends_on),
            }
            for entity in spec.entities
        ],
        "endpoints": _endpoint_view(spec),
    }


def _local_session(request: Request) -> tuple[LiveMock, ActiveMock] | None:
    session = request.scope.get("datathor.live")
    if not session or not request.client or not is_loopback(request.client.host) or not is_loopback(request.url.hostname):
        return None
    return session


def _live_summary(runtime: LiveMock, current: ActiveMock) -> JSONResponse:
    return JSONResponse({**_summary(current.app), "runtime": runtime.describe(current)}, headers=NO_STORE)


def invalid_spec(exc: SpecError) -> JSONResponse:
    return JSONResponse({"ok": False, "problems": [{"path": path, "message": message} for path, message in exc.problems]}, status_code=422)


class _Save(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str
    spec: str | None = None

    _label = field_validator("name")(library.label)

    @field_validator("spec")
    @classmethod
    def _require_text(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Send the spec as JSON text or omit it to save the running mock.")
        return value


class _Version(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: int = Field(gt=0, le=MAX_INTEGER)


class _Replace(_Save, _Version):
    pass


@dataclass(frozen=True)
class _Session:
    runtime: LiveMock
    revision: int
    body: bytes


async def _session(request: Request) -> AsyncIterator[_Session]:
    session = _local_session(request)
    if not session or (request.method != "GET" and not request.headers.get("origin")):
        raise HTTPException(status_code=403, detail="Use the dashboard on a local CLI server.")
    runtime, current = session
    if request.headers.get("x-datathor-revision") != str(current.revision):
        raise HTTPException(status_code=409, detail="The running mock changed. Reload the dashboard before continuing.")
    data = bytearray()
    if request.method != "GET":
        if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
            raise HTTPException(status_code=415, detail="Send the spec as application/json.")
        limit = MAX_SAVE_BYTES if request.method == "PUT" or request.url.path.endswith("/specs") else MAX_SPEC_BYTES
        async for chunk in request.stream():
            if len(data) + len(chunk) > limit:
                raise HTTPException(status_code=413, detail="Use a spec of 1 MiB or less in the dashboard.")
            data.extend(chunk)
    try:
        yield _Session(runtime, current.revision, bytes(data))
    except ValidationError as exc:
        first = exc.errors(include_input=False)[0]
        field = ".".join(map(str, first["loc"])) or "request"
        message = first["msg"].removeprefix("Value error, ")
        raise HTTPException(status_code=422, detail=f"{field}: {message}") from exc
    except SpecTooLargeError as exc:
        raise HTTPException(status_code=413, detail="Use a spec of 1 MiB or less in the dashboard.") from exc
    except library.ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except library.MissingSpecError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except library.LibraryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


Session = Annotated[_Session, Depends(_session)]
EntryID = Annotated[int, Path(gt=0, le=MAX_INTEGER)]


@session_router.get("/summary")
def summary(request: Request) -> JSONResponse:
    session = _local_session(request)
    return _live_summary(*session) if session else JSONResponse(_summary(request.app))


def _switch(session: _Session, body: bytes | None, target: tuple[int, int] | None = None) -> JSONResponse:
    try:
        current = session.runtime.switch(session.revision, body, target=target)
    except SpecError as exc:
        return invalid_spec(exc)
    return _live_summary(session.runtime, current)


@session_router.post("/run")
def run(session: Session) -> JSONResponse:
    return _switch(session, session.body)


@session_router.post("/restore")
def restore(session: Session) -> JSONResponse:
    return _switch(session, None)


@session_router.get("/specs")
def saved_specs(_session: Session) -> JSONResponse:
    return JSONResponse({"specs": [asdict(entry) for entry in library.list_specs()]}, headers=NO_STORE)


@session_router.get("/specs/{entry_id}")
def saved_spec(_session: Session, entry_id: EntryID) -> JSONResponse:
    entry, text = library.read_spec(entry_id)
    return JSONResponse({**asdict(entry), "spec": text}, headers=NO_STORE)


def _save(session: _Session, draft: _Save, target: tuple[int, int] | None = None) -> JSONResponse:
    try:
        entry = session.runtime.save(session.revision, draft.name, draft.spec, target)
    except SpecError as exc:
        return invalid_spec(exc)
    return JSONResponse(asdict(entry), status_code=201 if target is None else 200, headers=NO_STORE)


@session_router.post("/specs")
def create_spec(session: Session) -> JSONResponse:
    return _save(session, _Save.model_validate_json(session.body))


@session_router.put("/specs/{entry_id}")
def replace_spec(session: Session, entry_id: EntryID) -> JSONResponse:
    draft = _Replace.model_validate_json(session.body)
    return _save(session, draft, (entry_id, draft.version))


@session_router.delete("/specs/{entry_id}")
def delete_spec(session: Session, entry_id: EntryID) -> JSONResponse:
    version = _Version.model_validate_json(session.body).version
    session.runtime.delete(session.revision, entry_id, version)
    return JSONResponse({"ok": True}, headers=NO_STORE)


@session_router.post("/specs/{entry_id}/run")
def run_saved_spec(session: Session, entry_id: EntryID) -> JSONResponse:
    version = _Version.model_validate_json(session.body).version
    return _switch(session, None, (entry_id, version))
