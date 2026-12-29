from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation
from enum import StrEnum
from functools import cached_property
from itertools import combinations
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, field_validator, model_serializer, model_validator

from datathor.spec.relationships import order as generation_order

SPEC_VERSION = "1"

SLUG_FORMAT = "slug:"
UUID_FORMAT = "uuid"
NUMERIC_FORMAT = "numeric:"

SUPPORTED_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})

DEFAULT_NULL_RATE = 0.1

DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 1000
DEFAULT_TOKEN_TTL_SECONDS = 1800

# A client that caches on `expires_in` refreshes on every call below this, and serves a
# dead token from cache above a real token's life. Both make the mock useless.
MIN_TOKEN_TTL_SECONDS = 300

# An id drawn from one of these repeats inside a few dozen rows, because the value set is
# small. `find()` and every single-record route read the first match, so a repeat makes one
# row unreachable. `uuid` and the `id_format` grammars are the collision-free choices.
NARROW_ID_TYPES = frozenset(
    {
        "currency_code",
        "country_code",
        "language_code",
        "word",
        "first_name",
        "last_name",
        "job_title",
        "city",
        "postal_code",
        "boolean",
        "bic",
    }
)


class FieldType(StrEnum):
    """The value set a field may take. Primitives first, then faker-backed formats."""

    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    OBJECT = "object"
    ARRAY = "array"

    EMAIL = "email"
    UUID = "uuid"
    SLUG = "slug"
    WORD = "word"
    SENTENCE = "sentence"
    URL = "url"
    PHONE = "phone"

    ISO_DATE = "iso_date"
    ISO_DATETIME = "iso_datetime"
    UNIX_TIMESTAMP = "unix_timestamp"

    CURRENCY_CODE = "currency_code"
    COUNTRY_CODE = "country_code"
    LANGUAGE_CODE = "language_code"

    COMPANY_NAME = "company_name"
    PERSON_NAME = "person_name"
    FIRST_NAME = "first_name"
    LAST_NAME = "last_name"
    JOB_TITLE = "job_title"

    CITY = "city"
    STREET_ADDRESS = "street_address"
    POSTAL_CODE = "postal_code"

    IBAN = "iban"
    BIC = "bic"


class PaginationStyle(StrEnum):
    """How a client requests the next page."""

    CURSOR = "cursor"
    PAGE = "page"
    OFFSET = "offset"
    LAST_ITEM_ID = "last_item_id"
    NEXT_URL = "next_url"
    NEXT_ROUTE = "next_route"
    NONE = "none"


class AuthKind(StrEnum):
    NONE = "none"
    CLIENT_CREDENTIALS = "client_credentials"
    API_KEY = "api_key"
    BEARER_STATIC = "bearer_static"
    BASIC = "basic"


# Which envelope field carries the signal a caller follows to reach page two, per style, in
# the order the server prefers them. An empty tuple means the style needs no field: `offset`
# and `page` stop on a short page, and `none` serves one page.
#
# One table, read by `Spec.warnings` and by `server.pagination`. The two used to hold separate
# tables and disagreed, which produced a silent failure rather than an error: a `last_item_id`
# endpoint declaring only a cursor path, and a `next_route` endpoint declaring only a next_url
# path, both validated with zero warnings and then served a body with no paging key at all. A
# client walked one page and stopped, and the call answered 200, so a test passed.
NEXT_PAGE_FIELDS: dict[PaginationStyle, tuple[str, ...]] = {
    PaginationStyle.CURSOR: ("cursor",),
    PaginationStyle.NEXT_ROUTE: ("cursor", "next_url"),
    PaginationStyle.NEXT_URL: ("next_url",),
    # The caller derives the cursor from the last row it received, so the only thing the body
    # has to carry is whether another page exists.
    PaginationStyle.LAST_ITEM_ID: ("has_more",),
    PaginationStyle.PAGE: (),
    PaginationStyle.OFFSET: (),
    PaginationStyle.NONE: (),
}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ScalarField(_Model):
    """A field with a single generated value."""

    kind: Literal["scalar"] = "scalar"
    type: FieldType
    nullable: bool = False
    null_rate: float = Field(default=DEFAULT_NULL_RATE, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _reject_container_scalar(self) -> ScalarField:
        if self.type in {FieldType.OBJECT, FieldType.ARRAY}:
            raise ValueError(f"type '{self.type}' needs an explicit shape: use 'embed' for arrays of children or 'object' with 'fields'")
        return self

    @model_validator(mode="after")
    def _null_rate_needs_nullable(self) -> ScalarField:
        # Setting null_rate and forgetting nullable produced no nulls at all, silently. A
        # rate at the default is not a request, so a full model dump still loads back.
        if not self.nullable and "null_rate" in self.model_fields_set and self.null_rate != DEFAULT_NULL_RATE:
            raise ValueError("null_rate has no effect unless 'nullable' is true")
        return self


class EnumField(_Model):
    """A field drawn from a closed set. `entities.json` never carries these, so they are hand-written."""

    kind: Literal["enum"] = "enum"
    enum: tuple[Any, ...] = Field(min_length=1)
    nullable: bool = False
    null_rate: float = Field(default=DEFAULT_NULL_RATE, ge=0.0, le=1.0)
    # Where the closed set comes from: a connector path, a documentation URL, anything a
    # reader can check. A hand-written enum is a guess until somebody names the source, and
    # a guess a test asserts on is worse than no enum at all, because it looks confirmed.
    source: str | None = None
    unconfirmed: bool = False

    @model_validator(mode="after")
    def _null_rate_needs_nullable(self) -> EnumField:
        if not self.nullable and "null_rate" in self.model_fields_set and self.null_rate != DEFAULT_NULL_RATE:
            raise ValueError("null_rate has no effect unless 'nullable' is true")
        return self

    @model_validator(mode="after")
    def _source_or_unconfirmed(self) -> EnumField:
        if self.source and self.unconfirmed:
            raise ValueError("an enum carries either 'source' or 'unconfirmed', not both: a named source is a confirmation")
        return self


class DecimalField(_Model):
    """A fixed-scale money value, rendered as a string so no float rounding reaches the client."""

    kind: Literal["decimal"] = "decimal"
    decimal: int = Field(default=2, ge=0, le=8)
    min: float = Field(default=0.0, allow_inf_nan=False)
    max: float = Field(default=1000.0, allow_inf_nan=False)
    as_string: bool = True

    @cached_property
    def bounds(self) -> tuple[Decimal, Decimal]:
        step = Decimal(1).scaleb(-self.decimal)
        try:
            low = Decimal(str(self.min)).quantize(step, rounding=ROUND_CEILING)
            high = Decimal(str(self.max)).quantize(step, rounding=ROUND_FLOOR)
        except InvalidOperation as exc:
            raise ValueError("decimal bounds exceed the available precision") from exc
        return low, high

    @model_validator(mode="after")
    def _check_range(self) -> DecimalField:
        if self.min > self.max:
            raise ValueError(f"min {self.min} is above max {self.max}")
        low, high = self.bounds
        if low > high:
            raise ValueError(f"no value between {self.min} and {self.max} has {self.decimal} decimal places")
        return self


class IntegerRangeField(_Model):
    kind: Literal["integer_range"] = "integer_range"
    integer: Literal[True] = True
    min: int = 0
    max: int = 1000

    @model_validator(mode="after")
    def _check_range(self) -> IntegerRangeField:
        if self.min > self.max:
            raise ValueError(f"min {self.min} is above max {self.max}")
        return self


class RefField(_Model):
    """A foreign key. `ref` is `<entity>.<field>`; the generator draws from values that already exist."""

    kind: Literal["ref"] = "ref"
    ref: str
    nullable: bool = False
    null_rate: float = Field(default=0.0, ge=0.0, le=1.0)

    @field_validator("ref")
    @classmethod
    def _dotted_pair(cls, value: str) -> str:
        parts = value.split(".")
        if len(parts) != 2 or not all(parts):
            raise ValueError(f"ref '{value}' must be '<entity>.<field>'")
        return value

    @property
    def entity(self) -> str:
        return self.ref.split(".", 1)[0]

    @property
    def field(self) -> str:
        return self.ref.split(".", 1)[1]


class EmbedField(_Model):
    """
    Nested children, held inside the parent row because that is how the vendor returns them.

    `cap` bounds the total children generated for the whole entity, so a large parent
    count cannot make the dataset explode.
    """

    kind: Literal["embed"] = "embed"
    embed: str
    count: tuple[int, int] = (1, 3)
    cap: int = Field(default=1000, ge=1)

    @field_validator("count")
    @classmethod
    def _ordered_count(cls, value: tuple[int, int]) -> tuple[int, int]:
        low, high = value
        if low < 0:
            raise ValueError("count lower bound must be zero or more")
        if low > high:
            raise ValueError(f"count lower bound {low} is above upper bound {high}")
        return value


class ListField(_Model):
    """An array of scalar values."""

    kind: Literal["list"] = "list"
    list: FieldType
    count: tuple[int, int] = (1, 3)

    @field_validator("list")
    @classmethod
    def _reject_container_member(cls, value: FieldType) -> FieldType:
        if value in {FieldType.OBJECT, FieldType.ARRAY}:
            raise ValueError(f"list member type '{value}' must be a scalar; nest with 'embed' for arrays of objects")
        return value

    @field_validator("count")
    @classmethod
    def _ordered_count(cls, value: tuple[int, int]) -> tuple[int, int]:
        low, high = value
        if low < 0:
            raise ValueError("count lower bound must be zero or more")
        if low > high:
            raise ValueError(f"count lower bound {low} is above upper bound {high}")
        return value


class ObjectField(_Model):
    """A nested object with a fixed shape, generated once per row."""

    kind: Literal["object"] = "object"
    fields: dict[str, FieldSpec]
    nullable: bool = False
    null_rate: float = Field(default=0.0, ge=0.0, le=1.0)


FieldSpec = Annotated[
    Union[ScalarField, EnumField, DecimalField, IntegerRangeField, RefField, EmbedField, ListField, ObjectField],
    Field(discriminator="kind"),
]


class Entity(_Model):
    name: str = Field(min_length=1)
    id_field: str = "id"
    id_format: str | None = None
    count: int = Field(default=10, ge=0)
    fields: dict[str, FieldSpec] = Field(min_length=1)
    embedded_only: bool = False

    @field_validator("name")
    @classmethod
    def _file_name(cls, value: str) -> str:
        if any(c in value for c in ("/", "\\", ":", "\x00")) or value in (".", ".."):
            raise ValueError("an entity name must fit in one fixture file name")
        return value

    @field_validator("id_format")
    @classmethod
    def _known_id_format(cls, value: str | None) -> str | None:
        # Without this guard 'slug=vendor' loaded clean and silently produced something
        # else, while 'vendor-0007' is the headline promise of a reproducible dataset.
        if value is None:
            return value
        if value.startswith(SLUG_FORMAT) and value.removeprefix(SLUG_FORMAT):
            return value
        if value == UUID_FORMAT:
            return value
        if value.startswith(NUMERIC_FORMAT) and value.removeprefix(NUMERIC_FORMAT).isdigit():
            return value
        raise ValueError(f"id_format '{value}' is not supported; use 'slug:<prefix>', '{UUID_FORMAT}' or 'numeric:<width>'")

    @model_validator(mode="after")
    def _id_field_declared(self) -> Entity:
        if not self.embedded_only and self.id_field not in self.fields:
            raise ValueError(f"id_field '{self.id_field}' is not in fields")
        return self

    @property
    def refs(self) -> tuple[RefField, ...]:
        return tuple(field for _, field in _walk_fields(self.fields) if isinstance(field, RefField))

    @property
    def embeds(self) -> tuple[EmbedField, ...]:
        return tuple(field for _, field in _walk_fields(self.fields) if isinstance(field, EmbedField))

    @property
    def depends_on(self) -> tuple[str, ...]:
        seen: dict[str, None] = {}
        for ref in self.refs:
            seen[ref.entity] = None
        for embed in self.embeds:
            seen[embed.embed] = None
        return tuple(seen)


class Envelope(_Model):
    """
    Where each part of the response body sits.

    Every path is dotted, because real cursors live nested: `pageInfo.nextPageCursor`,
    `pagination.endCursor`, `paging.next.after`. An empty `items` path means the body is
    a bare top-level array.
    """

    items: str = "items"
    cursor: str | None = None
    total: str | None = None
    next_url: str | None = None
    has_more: str | None = None
    static: dict[str, Any] = Field(default_factory=dict)

    @property
    def bare_array(self) -> bool:
        return self.items == ""


class Pagination(_Model):
    style: PaginationStyle = PaginationStyle.NONE
    param: str = "cursor"
    size_param: str | None = None
    default_size: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)
    max_size: int = Field(default=MAX_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)
    page_base: int = Field(default=1, ge=0, le=1)
    next_route: str | None = None

    def effective_size(self, requested: int | None) -> int:
        """The client and server must agree on what counts as a short page."""
        if not self.size_param or requested is None or requested <= 0:
            return self.default_size
        return min(requested, self.max_size)

    @model_validator(mode="after")
    def _style_needs(self) -> Pagination:
        if self.style is PaginationStyle.NEXT_ROUTE and not self.next_route:
            raise ValueError("style 'next_route' needs 'next_route' set, for example '/query/{cursor}'")
        if self.default_size > self.max_size:
            raise ValueError(f"default_size {self.default_size} is above max_size {self.max_size}")
        return self


def _local_path(value: str) -> bool:
    return value.startswith("/") and not value.startswith("//") and "\\" not in value


class Auth(_Model):
    kind: AuthKind = AuthKind.NONE
    token_path: str | None = None
    expires_in: int = Field(default=DEFAULT_TOKEN_TTL_SECONDS, ge=1)
    token_field: str = "access_token"  # noqa: S105 — the response key that holds the token, not a token
    refresh_token_field: str | None = None
    header: str = "Authorization"
    scheme: str = "Bearer"
    query_param: str | None = None
    unauthorized_status: int = Field(default=401, ge=400, le=599)

    @model_validator(mode="after")
    def _handshake_is_reachable(self) -> Auth:
        if self.kind is AuthKind.CLIENT_CREDENTIALS and not self.token_path:
            raise ValueError("kind 'client_credentials' needs 'token_path'")
        if self.token_path is not None and not _local_path(self.token_path):
            raise ValueError("token_path must be a local path such as /oauth/token")
        if self.kind is AuthKind.API_KEY and not (self.header or self.query_param):
            raise ValueError("kind 'api_key' needs 'header' or 'query_param'")
        return self

    @property
    def ttl_is_realistic(self) -> bool:
        return self.expires_in >= MIN_TOKEN_TTL_SECONDS


class FilterOp(StrEnum):
    """How a query parameter compares with a field."""

    EQ = "eq"
    NE = "ne"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    CONTAINS = "contains"


class Endpoint(_Model):
    path: str = Field(min_length=1)
    entity: str = Field(min_length=1)
    method: str = "GET"
    single: bool = False
    from_embed: str | None = None
    envelope: Envelope = Field(default_factory=Envelope)
    pagination: Pagination = Field(default_factory=Pagination)
    filters: dict[str, str] = Field(default_factory=dict)

    @field_validator("from_embed")
    @classmethod
    def _dotted_parent(cls, value: str | None) -> str | None:
        if value is None:
            return value
        parts = value.split(".")
        if len(parts) != 2 or not all(parts):
            raise ValueError(f"from_embed '{value}' must be '<parent_entity>.<embed_field>'")
        return value

    @property
    def parent_entity(self) -> str | None:
        return self.from_embed.split(".", 1)[0] if self.from_embed else None

    @property
    def parent_embed_field(self) -> str | None:
        return self.from_embed.split(".", 1)[1] if self.from_embed else None

    @property
    def continuation_field(self) -> str | None:
        """Select the first declared field that can carry the next page."""
        return next((field for field in NEXT_PAGE_FIELDS[self.pagination.style] if getattr(self.envelope, field)), None)

    def envelope_warnings(self) -> Iterator[str]:
        if self.single:
            return
        required = NEXT_PAGE_FIELDS[self.pagination.style]
        continuation = self.continuation_field
        if required and not continuation:
            names = " or ".join(f"'{field}'" for field in required)
            yield f"paginates by {self.pagination.style.value} but the envelope declares no {names} path, so a caller cannot reach the next page"
        if self.envelope.bare_array:
            if required:
                yield f"cannot carry a {self.pagination.style.value} continuation in a bare array. Set envelope.items to a field name"
            return

        fields = ["items", "total", "has_more"]
        if continuation and continuation not in fields:
            fields.append(continuation)
        paths = {field: getattr(self.envelope, field) for field in fields if getattr(self.envelope, field)}
        for (first, left), (second, right) in combinations(paths.items(), 2):
            if left == right or left.startswith(right + ".") or right.startswith(left + "."):
                yield f"has overlapping envelope paths for {first} ({left}) and {second} ({right}). Give each field its own path"

    @property
    def wraps_single(self) -> bool:
        """Only an explicit, nonempty items path wraps a single record."""
        return "envelope" in self.model_fields_set and not self.envelope.bare_array

    @model_serializer(mode="wrap")
    def _export(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        body = handler(self)
        if self.single and "envelope" not in self.model_fields_set:
            body.pop("envelope", None)
        return body

    @field_validator("path")
    @classmethod
    def _leading_slash(cls, value: str) -> str:
        if not _local_path(value):
            raise ValueError(f"path '{value}' must start with '/' and stay on the mock host")
        return value

    @field_validator("method")
    @classmethod
    def _upper(cls, value: str) -> str:
        # A typo used to mount a route nobody calls, and the mock looked healthy.
        upper = value.upper()
        if upper not in SUPPORTED_METHODS:
            supported = ", ".join(sorted(SUPPORTED_METHODS))
            raise ValueError(f"method '{value}' is not supported; use one of {supported}")
        return upper

    @property
    def path_params(self) -> tuple[str, ...]:
        parts = []
        for chunk in self.path.split("{")[1:]:
            name, _, _ = chunk.partition("}")
            if name:
                parts.append(name)
        return tuple(parts)

    @property
    def resolved_filters(self) -> tuple[tuple[str, str, FilterOp], ...]:
        """Each filter as `(query_param, field, op)`. A spec writes `"field"` or `"field:op"`."""
        resolved = []
        for query_param, target in self.filters.items():
            field_name, _, op = target.partition(":")
            resolved.append((query_param, field_name, FilterOp(op) if op else FilterOp.EQ))
        return tuple(resolved)

    @field_validator("filters")
    @classmethod
    def _known_filter_ops(cls, value: dict[str, str]) -> dict[str, str]:
        for query_param, target in value.items():
            _, _, op = target.partition(":")
            if op and op not in set(FilterOp):
                supported = ", ".join(sorted(FilterOp))
                raise ValueError(f"filter '{query_param}' names comparison '{op}'; supported comparisons are {supported}")
        return value


class Spec(_Model):
    datathor: str = SPEC_VERSION
    name: str = Field(min_length=1)
    base_path: str = ""
    auth: Auth = Field(default_factory=Auth)
    entities: tuple[Entity, ...] = Field(min_length=1)
    endpoints: tuple[Endpoint, ...] = Field(default_factory=tuple)

    @field_validator("datathor")
    @classmethod
    def _known_version(cls, value: str) -> str:
        if value != SPEC_VERSION:
            raise ValueError(f"spec version '{value}' is not supported; this build reads version '{SPEC_VERSION}'")
        return value

    @field_validator("base_path")
    @classmethod
    def _no_trailing_slash(cls, value: str) -> str:
        if value and not _local_path(value):
            raise ValueError(f"base_path '{value}' must start with '/' and stay on the mock host")
        return value.rstrip("/")

    @model_validator(mode="after")
    def _cross_references_resolve(self) -> Spec:
        by_name = {entity.name: entity for entity in self.entities}
        if len(by_name) != len(self.entities):
            counts = Counter(entity.name for entity in self.entities)
            duplicates = sorted(name for name, count in counts.items() if count > 1)
            raise ValueError(f"duplicate entity names: {', '.join(duplicates)}")

        for entity in self.entities:
            for field_name, field in _walk_fields(entity.fields):
                if isinstance(field, RefField):
                    target = by_name.get(field.entity)
                    if target is None:
                        raise ValueError(f"entities.{entity.name}.fields.{field_name}.ref points at unknown entity '{field.entity}'")
                    if field.field not in target.fields:
                        raise ValueError(f"entities.{entity.name}.fields.{field_name}.ref points at unknown field '{field.field}' on entity '{field.entity}'")
                if isinstance(field, EmbedField) and field.embed not in by_name:
                    raise ValueError(f"entities.{entity.name}.fields.{field_name}.embed points at unknown entity '{field.embed}'")

        self._check_reference_pools(by_name)

        for index, endpoint in enumerate(self.endpoints):
            if endpoint.entity not in by_name:
                raise ValueError(f"endpoints.{index}.entity points at unknown entity '{endpoint.entity}'")
            if endpoint.single and not endpoint.path_params:
                raise ValueError(f"endpoints.{index} is 'single' but path '{endpoint.path}' carries no path parameter")

            # With from_embed the path names the parent, as in /invoices/{id}/lines: the id
            # belongs to the invoice, and the rows come from that invoice's embed list.
            owner = by_name[endpoint.entity]
            if endpoint.from_embed:
                parent = by_name.get(endpoint.parent_entity or "")
                if parent is None:
                    raise ValueError(f"endpoints.{index}.from_embed points at unknown entity '{endpoint.parent_entity}'")
                embed = parent.fields.get(endpoint.parent_embed_field or "")
                if not isinstance(embed, EmbedField):
                    raise ValueError(f"endpoints.{index}.from_embed names '{endpoint.parent_embed_field}' on entity '{parent.name}', which is not an embed field")
                if embed.embed != endpoint.entity:
                    raise ValueError(f"endpoints.{index}.from_embed embeds '{embed.embed}', and the endpoint serves entity '{endpoint.entity}'")
                if not endpoint.path_params:
                    raise ValueError(f"endpoints.{index} reads from an embed, so path '{endpoint.path}' must carry the parent's id as a path parameter")
                if endpoint.single and len(endpoint.path_params) != 2:
                    raise ValueError(f"endpoints.{index} needs separate parent and child path parameters")
                owner = parent

            cursor_in_path = {endpoint.pagination.param} if endpoint.pagination.style is PaginationStyle.NEXT_ROUTE else set()
            for position, param in enumerate(endpoint.path_params):
                if endpoint.single and endpoint.from_embed and position == 1:
                    owner = by_name[endpoint.entity]
                if param not in owner.fields and param not in cursor_in_path:
                    raise ValueError(f"endpoints.{index} path parameter '{param}' is not a field on entity '{owner.name}'")
            for query_param, target_field in endpoint.filters.items():
                field_name, _, _ = target_field.partition(":")
                if field_name not in by_name[endpoint.entity].fields:
                    raise ValueError(f"endpoints.{index}.filters.{query_param} points at unknown field '{field_name}' on entity '{endpoint.entity}'")

        return self

    def _check_reference_pools(self, by_name: dict[str, Entity]) -> None:
        standalone = {entity.name for entity in self.entities if entity.count and not entity.embedded_only}
        active = standalone.copy()
        # A child with no standalone rows can still draw references when a parent embeds it.
        for name in reversed(generation_order(self)):
            if name not in active:
                continue
            entity = by_name[name]
            for path, field in _walk_fields(entity.fields, generated_only=True):
                if isinstance(field, EmbedField) and field.count[1]:
                    active.add(field.embed)
                if isinstance(field, RefField) and field.entity not in standalone:
                    raise ValueError(f"entities.{name}.fields.{path}.ref points at '{field.ref}', which has no standalone rows")

    @property
    def reference_count(self) -> int:
        return sum(len(entity.refs) for entity in self.entities)

    def entity(self, name: str) -> Entity:
        for candidate in self.entities:
            if candidate.name == name:
                return candidate
        raise KeyError(name)

    def _enum_warnings(self) -> list[str]:
        """
        Report an enum that names no source and is not marked unconfirmed.

        A hand-written closed set is a guess. A guess a test asserts on is the worst kind of
        wrong, because the mock answers 200 and the test passes: nothing tells the reader the
        set never came from the vendor. So a spec states where each set came from, or admits
        it does not know.
        """
        found: list[str] = []
        for entity in self.entities:
            for path, field in _walk_fields(entity.fields):
                if isinstance(field, EnumField) and not field.source and not field.unconfirmed:
                    found.append(
                        f"entities.{entity.name}.fields.{path} declares a closed set with no 'source'; "
                        f"name where the values came from, or set 'unconfirmed': true so a reader does not assert on a guess"
                    )
        return found

    @property
    def unconfirmed_enums(self) -> tuple[str, ...]:
        """Every enum the spec admits it cannot confirm, as `entity.field` paths."""
        return tuple(f"{entity.name}.{path}" for entity in self.entities for path, field in _walk_fields(entity.fields) if isinstance(field, EnumField) and field.unconfirmed)

    @property
    def warnings(self) -> tuple[str, ...]:
        found: list[str] = []
        if self.auth.kind is not AuthKind.NONE and not self.auth.ttl_is_realistic:
            found.append(f"auth.expires_in is {self.auth.expires_in}s; a client that caches on it refreshes on almost every call below {MIN_TOKEN_TTL_SECONDS}s")
        found.extend(self._enum_warnings())
        for entity in self.entities:
            if entity.embedded_only or entity.id_format is not None:
                continue
            declared = entity.fields.get(entity.id_field)
            if not (isinstance(declared, ScalarField) and declared.type.value in NARROW_ID_TYPES):
                continue
            looked_up = any(other.entity == entity.name and other.single for other in self.endpoints) or any(
                field.ref == f"{entity.name}.{entity.id_field}" for other in self.entities for field in other.refs
            )
            if looked_up:
                found.append(
                    f"entity '{entity.name}' identifies rows by '{entity.id_field}', typed '{declared.type.value}', which draws from a small set; "
                    f"two rows can share an id, and a single-record route then serves only the first. Set id_format, or use 'uuid'"
                )
        for index, endpoint in enumerate(self.endpoints):
            paging = endpoint.pagination
            found.extend(f"endpoints.{index} {message}" for message in endpoint.envelope_warnings())
            if paging.style is PaginationStyle.NEXT_ROUTE and paging.next_route and not any(other.path == paging.next_route for other in self.endpoints):
                found.append(f"endpoints.{index} sends the next page to '{paging.next_route}', and no endpoint serves that path")
            if paging.style is not PaginationStyle.NONE and not endpoint.single and not paging.size_param:
                found.append(f"endpoints.{index} declares no size_param, so it always pages at {paging.default_size} and ignores the size a caller asks for")
            if endpoint.single and paging.style is not PaginationStyle.NONE:
                found.append(f"endpoints.{index} returns one record, so its pagination style is ignored")
        return tuple(found)


def _walk_fields(fields: dict[str, FieldSpec], prefix: str = "", *, generated_only: bool = False) -> Iterator[tuple[str, FieldSpec]]:
    """Every field in a shape, including the ones nested inside an object."""
    for name, field in fields.items():
        if generated_only and isinstance(field, (RefField, ObjectField)) and field.nullable and field.null_rate == 1:
            continue
        path = f"{prefix}{name}"
        yield path, field
        if isinstance(field, ObjectField):
            yield from _walk_fields(field.fields, f"{path}.", generated_only=generated_only)


ObjectField.model_rebuild()
Entity.model_rebuild()
