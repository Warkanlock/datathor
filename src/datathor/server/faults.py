from __future__ import annotations

import asyncio
import threading
from dataclasses import asdict, dataclass, replace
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
    Return a status, shorten a page, delay the response or interrupt the body.

    Use `STATUS` for an HTTP error such as a `401` or `429`. Use `CLOSE` to test a transport error after headers arrive.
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
    after: int = 0


class FaultRequest(BaseModel):
    """Check a fault before it enters the queue."""

    model_config = ConfigDict(extra="forbid")

    path: str = PydanticField(min_length=1)
    mode: FaultMode = FaultMode.STATUS
    status: int | None = PydanticField(default=None, ge=100, le=599)
    retry_after: int | None = PydanticField(default=None, ge=0)
    times: int = PydanticField(default=1, ge=1)
    delay_ms: int | None = PydanticField(default=None, ge=0)
    truncate_to: int | None = PydanticField(default=None, ge=0)
    body: dict[str, Any] | None = None
    after: int = PydanticField(default=0, ge=0, strict=True)

    def as_fault(self) -> Fault:
        return Fault(**self.model_dump())

    def view(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


def fault_view(fault: Fault) -> dict[str, Any]:
    """Report the remaining calls to skip and the remaining uses."""
    return {**asdict(fault), "mode": str(fault.mode)}


class ConnectionDroppedError(Exception):
    """Raised inside a started response to abort it. The client sees a transport failure."""


class FaultStore:
    """Each app keeps its own pending faults. One lock protects the queue and its counters."""

    def __init__(self) -> None:
        self._faults: list[Fault] = []
        self._lock = threading.Lock()

    def add(self, fault: Fault) -> Fault:
        with self._lock:
            self._faults.append(replace(fault))
        return fault

    def take(self, path: str) -> Fault | None:
        """
        Count the request against the first matching rule, even when `after` lets it pass.
        An exact path takes precedence over `*`.
        """
        with self._lock:
            match = next((fault for fault in self._faults if fault.path == path), None)
            if match is None:
                match = next((fault for fault in self._faults if fault.path == ANY_PATH), None)
            if match is None:
                return None
            if match.after > 0:
                match.after -= 1
                return None
            match.times -= 1
            if match.times <= 0:
                self._faults.remove(match)
            return replace(match)

    def list(self) -> list[Fault]:
        with self._lock:
            return [replace(fault) for fault in self._faults]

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
    Return a replacement response for `STATUS` or `CLOSE`.
    For `SLOW`, wait before the handler runs. The handler applies `TRUNCATE` when it builds the page.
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
    Start the response before raising the exception. Otherwise the server can return a complete `500` response.
    The incomplete body triggers a transport error when an HTTP client reads it.
    """

    async def body() -> AsyncIterator[bytes]:
        yield b""
        raise ConnectionDroppedError("a datathor fault dropped this connection")

    return StreamingResponse(body(), media_type="application/json")
