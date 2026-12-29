from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import cached_property
from random import Random
from typing import Any
from uuid import UUID

from faker import Faker

from datathor.generate.dataset import Dataset, Row
from datathor.generate.relationships import order
from datathor.spec.models import (
    NUMERIC_FORMAT,
    SLUG_FORMAT,
    UUID_FORMAT,
    DecimalField,
    EmbedField,
    Entity,
    EnumField,
    FieldSpec,
    FieldType,
    IntegerRangeField,
    ListField,
    ObjectField,
    RefField,
    ScalarField,
    Spec,
)

FAKER_LOCALE = "en_US"
ID_DIGITS = 4
RFC3339 = "%Y-%m-%dT%H:%M:%SZ"

# Dates come from a fixed epoch and span, never from the clock. A faker date relative to
# today gives a different value tomorrow, which breaks a committed test.
EPOCH = datetime(2020, 1, 1, tzinfo=UTC)
SPAN_SECONDS = 5 * 365 * 24 * 60 * 60

INTEGER_MAX = 1000
NUMBER_MAX = 1000.0
NUMBER_PLACES = 6
UUID_BITS = 128
UUID_VERSION = 4


class GenerationError(Exception):
    """A spec that loads but cannot produce rows."""


class _Draw:
    """One field has independent random and Faker streams with the same seed."""

    def __init__(self, seed: int) -> None:
        self.seed = seed
        self.rng = Random(seed)

    @cached_property
    def fake(self) -> Faker:
        """Only fields that use a provider pay for its setup."""
        fake = Faker(FAKER_LOCALE)
        fake.seed_instance(self.seed)
        return fake


def _moment(rng: Random) -> datetime:
    return EPOCH + timedelta(seconds=rng.randrange(SPAN_SECONDS))


def _uuid(rng: Random) -> str:
    return str(UUID(int=rng.getrandbits(UUID_BITS), version=UUID_VERSION))


_SCALARS: dict[FieldType, Callable[[_Draw], Any]] = {
    FieldType.STRING: lambda draw: draw.fake.word(),
    FieldType.INTEGER: lambda draw: draw.rng.randint(0, INTEGER_MAX),
    FieldType.NUMBER: lambda draw: round(draw.rng.uniform(0.0, NUMBER_MAX), NUMBER_PLACES),
    FieldType.BOOLEAN: lambda draw: draw.rng.random() < 0.5,
    FieldType.EMAIL: lambda draw: draw.fake.safe_email(),
    FieldType.UUID: lambda draw: _uuid(draw.rng),
    FieldType.SLUG: lambda draw: draw.fake.slug(),
    FieldType.WORD: lambda draw: draw.fake.word(),
    FieldType.SENTENCE: lambda draw: draw.fake.sentence(),
    FieldType.URL: lambda draw: f"https://{draw.fake.word()}.invalid/{draw.fake.slug()}",
    FieldType.PHONE: lambda draw: draw.fake.phone_number(),
    FieldType.ISO_DATE: lambda draw: _moment(draw.rng).date().isoformat(),
    FieldType.ISO_DATETIME: lambda draw: _moment(draw.rng).strftime(RFC3339),
    FieldType.UNIX_TIMESTAMP: lambda draw: int(_moment(draw.rng).timestamp()),
    FieldType.CURRENCY_CODE: lambda draw: draw.fake.currency_code(),
    FieldType.COUNTRY_CODE: lambda draw: draw.fake.country_code(),
    FieldType.LANGUAGE_CODE: lambda draw: draw.fake.language_code(),
    FieldType.COMPANY_NAME: lambda draw: draw.fake.company(),
    FieldType.PERSON_NAME: lambda draw: draw.fake.name(),
    FieldType.FIRST_NAME: lambda draw: draw.fake.first_name(),
    FieldType.LAST_NAME: lambda draw: draw.fake.last_name(),
    FieldType.JOB_TITLE: lambda draw: draw.fake.job(),
    FieldType.CITY: lambda draw: draw.fake.city(),
    FieldType.STREET_ADDRESS: lambda draw: draw.fake.street_address(),
    FieldType.POSTAL_CODE: lambda draw: draw.fake.postcode(),
    FieldType.IBAN: lambda draw: draw.fake.iban(),
    FieldType.BIC: lambda draw: draw.fake.swift(length=8),
}


def _is_null(rng: Random, nullable: bool, null_rate: float) -> bool:
    return nullable and rng.random() < null_rate


def _decimal_value(field: DecimalField, rng: Random) -> str | float:
    low, high = field.bounds
    drawn = Decimal(str(rng.uniform(field.min, field.max))).quantize(low, rounding=ROUND_HALF_UP)
    value = min(max(drawn, low), high)
    return str(value) if field.as_string else float(value)


def _plain_value(field: FieldSpec, draw: _Draw) -> Any:
    if isinstance(field, ScalarField):
        return None if _is_null(draw.rng, field.nullable, field.null_rate) else _SCALARS[field.type](draw)
    if isinstance(field, EnumField):
        return None if _is_null(draw.rng, field.nullable, field.null_rate) else draw.rng.choice(field.enum)
    if isinstance(field, DecimalField):
        return _decimal_value(field, draw.rng)
    if isinstance(field, IntegerRangeField):
        return draw.rng.randint(field.min, field.max)
    raise GenerationError(f"field kind '{field.kind}' has no generator")


class _Builder:
    def __init__(self, spec: Spec, seed: int) -> None:
        self.spec = spec
        self.seed = seed
        self.rows: dict[str, list[Row]] = {}
        self._draws: dict[str, _Draw] = {}
        self._counters: dict[str, int] = {}
        self._embedded: dict[str, int] = {}
        self._pools: dict[str, list[Any]] = {}

    def build(self) -> Dataset:
        for name in order(self.spec):
            entity = self.spec.entity(name)
            self.rows[name] = [] if entity.embedded_only else [self._row(entity) for _ in range(entity.count)]
        return Dataset(seed=self.seed, rows=self.rows)

    def _subseed(self, key: str) -> int:
        # blake2b, not hash(): hash() is salted per process, so the same key gives a
        # different number in the next run.
        return int.from_bytes(hashlib.blake2b(f"{self.seed}:{key}".encode(), digest_size=8).digest(), "big")

    def _draw(self, key: str) -> _Draw:
        found = self._draws.get(key)
        if found is None:
            found = _Draw(self._subseed(key))
            self._draws[key] = found
        return found

    def _next_index(self, name: str) -> int:
        following = self._counters.get(name, 0) + 1
        self._counters[name] = following
        return following

    def _row(self, entity: Entity, stream: str | None = None) -> Row:
        """
        One row. `stream` names the value streams, and defaults to the entity name.

        An embedded child passes the parent's embed path instead, so two parents that
        embed the same entity draw from separate streams. Sharing one stream made the
        children of one parent depend on how many children the other parent asked for.
        """
        index = self._next_index(entity.name)
        prefix = stream or entity.name
        row: Row = {}
        for name, field in entity.fields.items():
            row[name] = self._id_value(entity, index) if name == entity.id_field else self._value(prefix, name, field)
        return row

    def _id_value(self, entity: Entity, index: int) -> Any:
        if entity.id_format is not None:
            # The models validate the grammar, so only the supported forms arrive here.
            if entity.id_format.startswith(SLUG_FORMAT):
                return f"{entity.id_format.removeprefix(SLUG_FORMAT)}-{index:0{ID_DIGITS}d}"
            if entity.id_format == UUID_FORMAT:
                return _uuid(self._draw(f"{entity.name}.{entity.id_field}").rng)
            width = int(entity.id_format.removeprefix(NUMERIC_FORMAT))
            return f"{index:0{width}d}"
        declared = entity.fields.get(entity.id_field)
        if isinstance(declared, ScalarField) and declared.type is FieldType.INTEGER:
            return index
        # A declared format wins over the positional fallback. Ignoring it silently produced
        # `balance-0001` for an id field declared `currency_code`, which is not a currency
        # code and not what the spec asked for. `Spec.warnings` reports the id types that
        # cannot promise uniqueness.
        if isinstance(declared, ScalarField) and declared.type is not FieldType.STRING:
            return _SCALARS[declared.type](self._draw(f"{entity.name}.{entity.id_field}"))
        return f"{entity.name}-{index:0{ID_DIGITS}d}"

    def _value(self, entity: str, path: str, field: FieldSpec) -> Any:
        draw = self._draw(f"{entity}.{path}")
        if isinstance(field, RefField):
            return self._reference(entity, path, field, draw)
        if isinstance(field, EmbedField):
            return self._children(entity, path, field, draw)
        if isinstance(field, ObjectField):
            return self._object(entity, path, field, draw)
        if isinstance(field, ListField):
            low, high = field.count
            return [_SCALARS[field.list](draw) for _ in range(draw.rng.randint(low, high))]
        return _plain_value(field, draw)

    def _reference(self, entity: str, path: str, field: RefField, draw: _Draw) -> Any:
        if _is_null(draw.rng, field.nullable, field.null_rate):
            return None
        pool = self._pools.get(field.ref)
        if pool is None:
            pool = [row[field.field] for row in self.rows.get(field.entity, []) if field.field in row]
            self._pools[field.ref] = pool
        if not pool:
            raise GenerationError(f"field '{entity}.{path}' points at '{field.ref}', and entity '{field.entity}' generated no rows")
        return draw.rng.choice(pool)

    def _children(self, entity: str, path: str, field: EmbedField, draw: _Draw) -> list[Row]:
        key = f"{entity}.{path}"
        used = self._embedded.get(key, 0)
        remaining = field.cap - used
        if remaining <= 0:
            return []
        low, high = field.count
        wanted = min(draw.rng.randint(low, high), remaining)
        self._embedded[key] = used + wanted
        child = self.spec.entity(field.embed)
        return [self._row(child, stream=key) for _ in range(wanted)]

    def _object(self, entity: str, path: str, field: ObjectField, draw: _Draw) -> Row | None:
        if _is_null(draw.rng, field.nullable, field.null_rate):
            return None
        return {name: self._value(entity, f"{path}.{name}", nested) for name, nested in field.fields.items()}


def generate(spec: Spec, seed: int = 0) -> Dataset:
    """Build every row for a spec. The same `(spec, seed)` always gives the same rows."""
    return _Builder(spec, seed).build()
