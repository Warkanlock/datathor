from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datathor.spec.models import Spec


class CycleError(ValueError):
    """A loop in the entity graph. No order lets a child point at an id that already exists."""

    def __init__(self, names: tuple[str, ...]) -> None:
        self.names = names
        super().__init__(f"entity dependency cycle: {' -> '.join(names)}")


def order(spec: Spec) -> tuple[str, ...]:
    """Entity names in generation order. Every dependency comes before the entity that needs it."""
    # A copied spec can replace its entities, so derive the order from the current graph.
    by_name = {entity.name: entity for entity in spec.entities}
    done: dict[str, None] = {}
    active: list[str] = []

    def walk(name: str) -> None:
        if name in done:
            return
        if name in active:
            raise CycleError((*active[active.index(name) :], name))
        active.append(name)
        for dependency in by_name[name].depends_on:
            walk(dependency)
        active.pop()
        done[name] = None

    # Spec order drives the walk, so the result never depends on set or dict iteration
    # over an unordered source.
    for name in by_name:
        walk(name)
    return tuple(done)
