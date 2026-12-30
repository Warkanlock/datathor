from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from datathor.server.app import build_app
    from datathor.server.faults import Fault, FaultMode, FaultStore

__all__ = ["Fault", "FaultMode", "FaultStore", "build_app"]


def __getattr__(name: str) -> Any:
    # Reading the spec library does not require the HTTP server.
    if name == "build_app":
        from datathor.server.app import build_app

        return build_app
    if name in {"Fault", "FaultMode", "FaultStore"}:
        from datathor.server import faults

        return getattr(faults, name)
    raise AttributeError(name)
