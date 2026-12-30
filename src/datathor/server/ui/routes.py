from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from datathor.server.faults import ANY_PATH, FaultRequest, fault_view
from datathor.server.live import SwitchConflictError, is_loopback
from datathor.spec import SpecError, loads

if TYPE_CHECKING:
    from fastapi import FastAPI

    from datathor.server.live import ActiveMock, LiveMock
    from datathor.spec.models import Spec

STATIC = Path(__file__).parent / "static"
UI_PREFIX = "/_datathor"
ASSETS = {
    "app.css": "text/css",
    "app.js": "text/javascript",
    "api.js": "text/javascript",
    "views.js": "text/javascript",
    "explorer.js": "text/javascript",
    "spec-editor.js": "text/javascript",
    "spec-lint.js": "text/javascript",
    "response-spec.js": "text/javascript",
    "response-builder.js": "text/javascript",
    "datathor.svg": "image/svg+xml",
    "geist.woff2": "font/woff2",
    "geist-mono.woff2": "font/woff2",
    "assets-license.txt": "text/plain",
}
PANEL_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)

PREVIEW_ROWS = 50
MAX_SPEC_BYTES = 1024 * 1024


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


async def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin != f"{request.url.scheme}://{request.url.netloc}":
        raise HTTPException(status_code=403, detail="Use the control panel on the mock origin.")


def _local_session(request: Request) -> tuple[LiveMock, ActiveMock] | None:
    session = request.scope.get("datathor.live")
    if not session or not request.client or not is_loopback(request.client.host) or not is_loopback(request.url.hostname):
        return None
    return session


def _live_summary(runtime: LiveMock, current: ActiveMock) -> JSONResponse:
    return JSONResponse({**_summary(current.app), "runtime": runtime.describe(current)}, headers={"Cache-Control": "no-store"})


def _invalid_spec(exc: SpecError) -> JSONResponse:
    return JSONResponse({"ok": False, "problems": [{"path": path, "message": message} for path, message in exc.problems]}, status_code=422)


async def _switch(request: Request, *, restore: bool) -> JSONResponse:
    session = _local_session(request)
    if not session or not request.headers.get("origin"):
        raise HTTPException(status_code=403, detail="Run specs from the dashboard on a local CLI server.")
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Send the spec as application/json.")
    runtime, _ = session
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_SPEC_BYTES:
            raise HTTPException(status_code=413, detail="Use a spec of 1 MiB or less in the dashboard.")
        data.extend(chunk)

    try:
        current = await run_in_threadpool(runtime.switch, request.headers.get("x-datathor-revision"), None if restore else bytes(data))
    except SwitchConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SpecError as exc:
        return _invalid_spec(exc)
    return _live_summary(runtime, current)


def build_router() -> APIRouter:
    router = APIRouter(prefix=UI_PREFIX, tags=["datathor"], dependencies=[Depends(_check_origin)])
    files = StaticFiles(directory=STATIC)

    async def dashboard_file(request: Request, name: str, media_type: str) -> Response:
        response = await files.get_response(name, request.scope)
        response.headers["Cache-Control"] = "no-cache"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if response.status_code == 200:
            # ES modules require the correct MIME type even on hosts with a custom MIME registry.
            response.headers["Content-Type"] = f"{media_type}; charset=utf-8" if media_type.startswith("text/") else media_type
        return response

    @router.get("", response_class=HTMLResponse)
    @router.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> Response:
        response = await dashboard_file(request, "index.html", "text/html")
        response.headers["Content-Security-Policy"] = PANEL_POLICY
        return response

    @router.get("/static/{name}")
    async def asset(request: Request, name: str) -> Response:
        media_type = ASSETS.get(name)
        if media_type is None:
            raise HTTPException(status_code=404, detail="Unknown dashboard asset.")
        return await dashboard_file(request, name, media_type)

    @router.get("/api/summary")
    def summary(request: Request) -> JSONResponse:
        session = _local_session(request)
        return _live_summary(*session) if session else JSONResponse(_summary(request.app))

    @router.post("/api/run")
    async def run(request: Request) -> JSONResponse:
        return await _switch(request, restore=False)

    @router.post("/api/restore")
    async def restore(request: Request) -> JSONResponse:
        return await _switch(request, restore=True)

    @router.get("/api/records/{entity}")
    def records(request: Request, entity: str, limit: int = PREVIEW_ROWS, offset: Annotated[int, Query(ge=0)] = 0) -> JSONResponse:
        dataset = request.app.state.dataset
        spec: Spec = request.app.state.spec
        if entity not in {candidate.name for candidate in spec.entities}:
            return JSONResponse({"error": f"unknown entity '{entity}'"}, status_code=404)
        rows = dataset.of(entity)
        window = rows[offset : offset + max(1, min(limit, PREVIEW_ROWS))]
        return JSONResponse({"entity": entity, "total": len(rows), "offset": offset, "rows": window})

    @router.post("/api/validate")
    async def validate(request: Request) -> JSONResponse:
        body = await request.body()
        try:
            spec = loads(body.decode("utf-8"))
        except UnicodeDecodeError:
            return JSONResponse({"ok": False, "problems": [{"path": "<root>", "message": "the spec must use UTF-8"}]}, status_code=422)
        except SpecError as exc:
            return _invalid_spec(exc)
        return JSONResponse(
            {
                "ok": True,
                "name": spec.name,
                "entities": len(spec.entities),
                "endpoints": len(spec.endpoints),
                "references": spec.reference_count,
                "warnings": list(spec.warnings),
            },
        )

    @router.get("/api/spec")
    def spec_body(request: Request) -> JSONResponse:
        spec: Spec = request.app.state.spec
        return JSONResponse(spec.model_dump(mode="json"))

    @router.get("/api/faults")
    def list_faults(request: Request) -> JSONResponse:
        store = getattr(request.app.state, "faults", None)
        if store is None:
            return JSONResponse({"faults": []})
        return JSONResponse({"faults": [fault_view(fault) for fault in store.list()]})

    @router.post("/api/faults")
    async def add_fault(request: Request) -> JSONResponse:
        store = getattr(request.app.state, "faults", None)
        if store is None:
            return JSONResponse({"error": "this server was built with no fault store"}, status_code=409)

        raw = await request.body()
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except UnicodeDecodeError:
            return JSONResponse({"error": "the fault must use UTF-8"}, status_code=400)
        except json.JSONDecodeError as exc:
            return JSONResponse({"error": f"body is not JSON: {exc.msg}"}, status_code=400)

        try:
            wanted = FaultRequest.model_validate(body)
        except ValidationError as exc:
            problems = [{"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]} for error in exc.errors()]
            return JSONResponse({"error": "the fault is not valid", "problems": problems}, status_code=400)

        spec: Spec = request.app.state.spec
        known = {endpoint.path for endpoint in spec.endpoints}
        if wanted.path != ANY_PATH and wanted.path not in known:
            # Faults use the endpoint path without the base path. A full request path would never match.
            hint = f"; a fault path drops the base path '{spec.base_path}'" if spec.base_path and wanted.path.startswith(spec.base_path) else ""
            return JSONResponse(
                {
                    "error": f"no endpoint serves '{wanted.path}', so this fault could never fire{hint}",
                    "known_paths": sorted(known),
                },
                status_code=400,
            )

        fault = wanted.as_fault()
        store.add(fault)
        return JSONResponse({"added": fault_view(fault), "pending": len(store)}, status_code=201)

    @router.delete("/api/faults")
    def clear_faults(request: Request) -> JSONResponse:
        store = getattr(request.app.state, "faults", None)
        if store is not None:
            store.clear()
        return JSONResponse({"faults": []})

    return router
