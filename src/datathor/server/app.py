from __future__ import annotations

import operator
from copy import deepcopy
from typing import TYPE_CHECKING, Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from datathor.paths import set_path
from datathor.server.auth import TokenRegistry, check_request, mount_token_endpoint
from datathor.server.faults import Fault, FaultMode, FaultStore, apply_fault
from datathor.server.pagination import build_page
from datathor.server.ui import build_router as build_ui_router
from datathor.spec.models import FilterOp

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from typing import TypeAlias

    from datathor.generate.dataset import Dataset, Row
    from datathor.spec.models import Endpoint, Spec

    Handler: TypeAlias = Callable[[Request], Awaitable[Response]]

HTTP_NOT_FOUND = 404


def build_app(spec: Spec, dataset: Dataset, faults: FaultStore | None = None) -> FastAPI:
    """
    Build one app from a spec and a dataset.

    Every piece of state hangs off the app: `app.state.spec`, `app.state.dataset`,
    `app.state.faults` and `app.state.tokens`. No module holds mutable state, so two apps
    in one process never share a fault store.
    """
    app = FastAPI(title=spec.name, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.spec = spec
    app.state.dataset = dataset
    app.state.faults = faults if faults is not None else FaultStore()
    app.state.tokens = TokenRegistry()

    mount_token_endpoint(app, spec.auth, app.state.tokens)
    # The UI mounts first, so no spec route can shadow the control plane.
    app.include_router(build_ui_router())
    for endpoint in spec.endpoints:
        app.router.add_route(
            spec.base_path + endpoint.path,
            _make_handler(spec, dataset, endpoint),
            methods=[endpoint.method],
            name=f"datathor_{endpoint.method.lower()}_{endpoint.path}",
        )
    return app


def _make_handler(spec: Spec, dataset: Dataset, endpoint: Endpoint) -> Handler:
    entity = spec.entity(endpoint.entity)

    async def handler(request: Request) -> Response:
        refusal = check_request(spec.auth, request, request.app.state.tokens)
        if refusal is not None:
            return refusal

        # The fault gate runs after auth and before the handler body, so a `429` fault
        # needs correct credentials and does not read as an auth failure.
        fault = request.app.state.faults.take(endpoint.path)
        if fault is not None:
            forced = await apply_fault(fault)
            if forced is not None:
                return forced

        if endpoint.single:
            return _single(dataset, endpoint, spec, request)

        rows = _rows_for(dataset, endpoint, spec, request)
        if rows is None:
            return JSONResponse({"error": "not_found", "message": f"no {endpoint.parent_entity} matched the path"}, status_code=HTTP_NOT_FOUND)
        rows = _filtered(rows, endpoint, request)
        # A `next_route` page carries its cursor in the path, so both sources merge.
        params = {**request.query_params, **request.path_params}
        body, status = build_page(
            endpoint,
            rows,
            params,
            str(request.url),
            base_path=spec.base_path,
            id_field=entity.id_field,
            truncate_to=_truncate_to(fault),
        )
        return JSONResponse(body, status_code=status)

    return handler


def _truncate_to(fault: Fault | None) -> int | None:
    if fault is None or fault.mode is not FaultMode.TRUNCATE:
        return None
    return fault.truncate_to if fault.truncate_to is not None else 0


def _single(dataset: Dataset, endpoint: Endpoint, spec: Spec, request: Request) -> JSONResponse:
    param = endpoint.path_params[-1]
    wanted = request.path_params.get(param)
    if endpoint.from_embed:
        children = _rows_for(dataset, endpoint, spec, request)
        row = None if children is None else next((child for child in children if str(child.get(param)) == str(wanted)), None)
    else:
        row = dataset.find(endpoint.entity, param, wanted)
    if row is None:
        return JSONResponse({"error": "not_found", "message": f"no {endpoint.entity} with {param} '{wanted}'"}, status_code=HTTP_NOT_FOUND)
    if not endpoint.wraps_single:
        return JSONResponse(row)
    body: dict[str, Any] = deepcopy(endpoint.envelope.static)
    set_path(body, endpoint.envelope.items, row)
    return JSONResponse(body)


def _rows_for(dataset: Dataset, endpoint: Endpoint, spec: Spec, request: Request) -> list[Row] | None:
    """
    The collection this call serves. `None` means the parent in the path does not exist.

    A sub-collection route such as `/invoices/{id}/lines` reads the children out of the
    parent row, because that is where they live: an embedded entity holds no rows of its
    own, and the vendor serves the same objects at both the parent and the child route.
    """
    if not endpoint.from_embed:
        return dataset.of(endpoint.entity)
    parent_entity = endpoint.parent_entity or ""
    param = endpoint.path_params[0]
    parent_field = param if param in spec.entity(parent_entity).fields else spec.entity(parent_entity).id_field
    parent = dataset.find(parent_entity, parent_field, request.path_params.get(param))
    if parent is None:
        return None
    children = parent.get(endpoint.parent_embed_field or "")
    return children if isinstance(children, list) else []


def _filtered(rows: list[Row], endpoint: Endpoint, request: Request) -> list[Row]:
    """
    Narrow the collection by `endpoint.filters`.

    A query value arrives as text, so a comparison lines the two sides up before it runs:
    an ISO timestamp compares as text, a number as a number. Equality alone was wrong,
    because every incremental pull in a real connector sends a comparison, and an equality
    match on a timestamp never hits — the mock answered 200 with an empty page and the
    client read that as "nothing changed".
    """
    for query_param, target_field, op in endpoint.resolved_filters:
        wanted = request.query_params.get(query_param)
        if wanted is None:
            continue
        text_op = _TEXT_OPS.get(op)
        if text_op is not None:
            rows = [row for row in rows if text_op(str(row.get(target_field)), wanted)]
        else:
            compare = _ORDER_OPS[op]
            rows = [row for row in rows if _ordered(row.get(target_field), wanted, compare)]
    return rows


_TEXT_OPS: dict[FilterOp, Callable[[str, str], bool]] = {
    FilterOp.EQ: operator.eq,
    FilterOp.NE: operator.ne,
    FilterOp.CONTAINS: lambda held, wanted: wanted in held,
}

_ORDER_OPS: dict[FilterOp, Callable[[Any, Any], bool]] = {
    FilterOp.GT: operator.gt,
    FilterOp.GTE: operator.ge,
    FilterOp.LT: operator.lt,
    FilterOp.LTE: operator.le,
}


def _ordered(held: object, wanted: str, compare: Callable[[Any, Any], bool]) -> bool:
    if held is None:
        return False
    if isinstance(held, str):
        return compare(held, wanted)
    if isinstance(held, (int, float)) and not isinstance(held, bool):
        try:
            number = int(wanted) if isinstance(held, int) and wanted.lstrip("+-").isdecimal() else float(wanted)
        except ValueError:
            return compare(str(held), wanted)
        return compare(held, number)
    return compare(str(held), wanted)
