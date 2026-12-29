from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

Row = dict[str, Any]


@dataclass(frozen=True)
class Dataset:
    """Every row the server can serve, built once from `(spec, seed)`.

    Rows are plain dicts, ready to serialize. Embedded children sit inside their parent
    row, because that is how the vendor returns them, and so an embedded-only entity
    holds no rows of its own.
    """

    seed: int
    rows: dict[str, list[Row]] = field(default_factory=dict)

    def of(self, entity: str) -> list[Row]:
        """Rows for one entity, in generation order. Unknown entity gives an empty list."""
        return self.rows.get(entity, [])

    def find(self, entity: str, field_name: str, value: object) -> Row | None:
        """
        The first row whose field equals the value.

        A path parameter arrives as text, so `"7"` has to match `7`. The text compare is
        a fallback, never the first answer: an exact match anywhere in the collection
        wins over a text match earlier in it. The field must be present and not None,
        because a missing key used to compare equal to the text `"None"` and served row
        zero for a field name that does not exist.
        """
        for row in self.of(entity):
            if field_name in row and row[field_name] is not None and row[field_name] == value:
                return row
        for row in self.of(entity):
            if field_name in row and row[field_name] is not None and str(row[field_name]) == str(value):
                return row
        return None

    def count(self, entity: str) -> int:
        return len(self.of(entity))
