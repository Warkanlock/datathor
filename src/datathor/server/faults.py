from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict
from pydantic import Field as PydanticField

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from fastapi import Response

ANY_PATH = "*"
DEFAULT_FAULT_STATUS = 500
MILLISECONDS_PER_SECOND = 1000


class FaultMode(StrEnum):
    """
    What a fault does to one call.

    A real connector reads each of these very differently, so the mock keeps them apart:

    | Emit | Effect in a client |
    |---|---|
    | `429` with `Retry-After` | often the only retried status |
    | `401` or `403` | auth failure; the integration is marked in error |
    | `500` to `504` | raises, and commonly no retry |
    | `400` | permanent error |
    | `404`, `409`, `422` | sometimes passed through as success |
    | dropped connection | "provider unreachable", and never an auth failure |

    The last row is the subtle one. A dropped connection and a `401` look the same to a
    user, and they must leave different state. `CLOSE` answers `200` and then aborts the
    body, so the client raises a transport error and no status it can read as an auth
    failure ever arrives.
    """

    STATUS = "status"
    TRUNCATE = "truncate"
    SLOW = "slow"
    CLOSE = "close"


@dataclass
class Fault:
    """One pending failure. `path` is the endpoint path, matched after `base_path`."""

    path: str
    mode: FaultMode = FaultMode.STATUS
    status: int | None = None
    retry_after: int | None = None
    times: int = 1
    delay_ms: int | None = None
    truncate_to: int | None = None
    body: dict[str, Any] | None = None


class FaultRequest(BaseModel):
    """
    A fault as the control plane accepts it, validated once.

    The eight fields used to be written three times: this shape, a hand-written parser, and a
    hand-written serializer. Only `mode` had a gate, and only as a side effect of `StrEnum`, so
    `{"status": "not-an-int"}` was accepted and then raised `TypeError` inside the response
    writer on the next guarded call.
    """

    model_config = ConfigDict(extra="forbid")

    path: str = PydanticField(min_length=1)
    mode: FaultMode = FaultMode.STATUS
    status: int | None = PydanticField(default=None, ge=100, le=599)
    retry_after: int | None = PydanticField(default=None, ge=0)
    times: int = PydanticField(default=1, ge=1)
    delay_ms: int | None = PydanticField(default=None, ge=0)
    truncate_to: int | None = PydanticField(default=None, ge=0)
    body: dict[str, Any] | None = None

    def as_fault(self) -> Fault:
        return Fault(
            path=self.path,
            mode=self.mode,
            status=self.status,
            retry_after=self.retry_after,
            times=self.times,
            delay_ms=self.delay_ms,
            truncate_to=self.truncate_to,
            body=self.body,
        )

    def view(self) -> dict[str, Any]:
        return {"mode": str(self.mode), **self.model_dump(exclude={"mode"})}


def fault_view(fault: Fault) -> dict[str, Any]:
    """The wire shape of a pending fault. One serializer, used by every fault route."""
    return {
        "path": fault.path,
        "mode": str(fault.mode),
        "status": fault.status,
        "retry_after": fault.retry_after,
        "times": fault.times,
        "delay_ms": fault.delay_ms,
        "truncate_to": fault.truncate_to,
        "body": fault.body,
    }


class ConnectionDroppedError(Exception):
    """Raised inside a started response to abort it. The client sees a transport failure."""


class FaultStore:
    """
    Pending faults, held per app.

    uvicorn serves calls at the same time, so every read and write holds one lock. The
    store keeps no module-level state: two apps in one process own two stores.
    """

    def __init__(self) -> None:
        self._faults: list[Fault] = []
        self._lock = threading.Lock()

    def add(self, fault: Fault) -> Fault:
        with self._lock:
            self._faults.append(fault)
        return fault

    def take(self, path: str) -> Fault | None:
        """
        Claim one fault for this path, and count the use down.

        A fault declared for the exact path wins over a `*` fault, so one wildcard can
        cover the whole API while a single endpoint keeps its own behaviour. A fault at
        zero uses left removes itself.
        """
        with self._lock:
            match = next((fault for fault in self._faults if fault.path == path), None)
            if match is None:
                match = next((fault for fault in self._faults if fault.path == ANY_PATH), None)
            if match is None:
                return None
            match.times -= 1
            if match.times <= 0:
                self._faults.remove(match)
            return match

    def list(self) -> list[Fault]:
        with self._lock:
            return list(self._faults)

    def clear(self) -> None:
        with self._lock:
            self._faults.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._faults)

    def __iter__(self) -> Iterator[Fault]:
        return iter(self.list())


async def apply_fault(fault: Fault) -> Response | None:
    """
    Act on one claimed fault.

    A response replaces the answer. `None` means the handler answers as normal, which is
    what `SLOW` does after it waits, and what `TRUNCATE` does with a short page.
    """
    if fault.mode is FaultMode.STATUS:
        return _status_response(fault)
    if fault.mode is FaultMode.CLOSE:
        return _dropped_response()
    if fault.mode is FaultMode.SLOW and fault.delay_ms:
        await asyncio.sleep(fault.delay_ms / MILLISECONDS_PER_SECOND)
    return None


def _status_response(fault: Fault) -> JSONResponse:
    status = fault.status or DEFAULT_FAULT_STATUS
    headers = {"Retry-After": str(fault.retry_after)} if fault.retry_after is not None else None
    payload = fault.body if fault.body is not None else {"error": "fault", "message": f"datathor fault returned status {status}"}
    return JSONResponse(payload, status_code=status, headers=headers)


def _dropped_response() -> StreamingResponse:
    """
    Abort the answer after it starts, so the client sees a transport failure.

    An ASGI app cannot hold back the status line: a handler that raises before it writes
    gets a `500` from the server, and `500` is a different signal. So the body starts and
    then stops early. Over a socket the client reads an incomplete chunked body and
    raises a transport error, with no status it can read as an auth failure.
    """

    async def body() -> AsyncIterator[bytes]:
        yield b""
        raise ConnectionDroppedError("a datathor fault dropped this connection")

    return StreamingResponse(body(), media_type="application/json")
