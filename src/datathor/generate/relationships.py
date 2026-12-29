from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datathor.spec.models import Spec


class CycleError(Exception):
    """A loop in the entity graph. No order lets a child point at an id that already exists."""

    def __init__(self, names: tuple[str, ...]) -> None:
        self.names = names
        super().__init__(f"entity dependency cycle: {' -> '.join(names)}")


def order(spec: Spec) -> tuple[str, ...]:
    """Entity names in generation order. Every dependency comes before the entity that needs it."""
    done: dict[str, None] = {}
    active: list[str] = []

    def walk(name: str) -> None:
        if name in done:
            return
        if name in active:
            raise CycleError((*active[active.index(name) :], name))
        active.append(name)
        for dependency in spec.entity(name).depends_on:
            walk(dependency)
        active.pop()
        done[name] = None

    # Spec order drives the walk, so the result never depends on set or dict iteration
    # over an unordered source.
    for entity in spec.entities:
        walk(entity.name)
    return tuple(done)
