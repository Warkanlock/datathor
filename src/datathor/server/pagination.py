from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
from copy import deepcopy
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from datathor.paths import set_path
from datathor.spec.models import PaginationStyle

if TYPE_CHECKING:
    from collections.abc import Mapping

    from datathor.generate.dataset import Row
    from datathor.spec.models import Endpoint, Pagination

HTTP_OK = 200
HTTP_BAD_REQUEST = 400

CURSOR_SALT = b"datathor.cursor.v1"
CURSOR_DIGEST_BYTES = 4

_TOKEN_STYLES = frozenset({PaginationStyle.CURSOR, PaginationStyle.NEXT_ROUTE})
_INDEX_STYLES = frozenset({PaginationStyle.OFFSET, PaginationStyle.NEXT_URL})


def encode_cursor(offset: int) -> str:
    """
    Turn an offset into a short opaque token.

    The fixed key makes cursors reproducible for local tests. It provides no access control.
    """
    digest = _digest(offset)
    return base64.urlsafe_b64encode(f"{offset}:{digest}".encode()).decode().rstrip("=")


def decode_cursor(token: str) -> int | None:
    """Read the offset back out of a token. An unknown or changed token gives `None`."""
    padded = token + "=" * (-len(token) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode()).decode()
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    offset_text, separator, digest = raw.partition(":")
    if not separator or not offset_text.isdigit():
        return None
    offset = int(offset_text)
    if not hmac.compare_digest(digest, _digest(offset)):
        return None
    return offset


def _digest(offset: int) -> str:
    return hashlib.blake2s(str(offset).encode(), key=CURSOR_SALT, digest_size=CURSOR_DIGEST_BYTES).hexdigest()


def resolve_size(paging: Pagination, params: Mapping[str, str]) -> int:
    """
    The page size for this call.

    A caller-supplied size wins over `default_size`, because a real client sets it. A
    value that is not a positive number falls back to `default_size` instead of raising:
    a vendor answers such a call, it does not reject it. `max_size` clamps the result.
    """
    requested = _read_int(params, paging.size_param) if paging.size_param else None
    return paging.effective_size(requested)


def build_page(
    endpoint: Endpoint,
    rows: list[Row],
    params: Mapping[str, str],
    request_url: str,
    base_path: str = "",
    id_field: str = "id",
    truncate_to: int | None = None,
) -> tuple[object, int]:
    """
    Assemble one response body for any pagination style.

    Returns `(body, status)`. The status is `HTTP_OK`, or `HTTP_BAD_REQUEST` with a small
    JSON body when the caller sends a cursor or a last item id this server cannot place.

    `truncate_to` serves a page shorter than the size asked for and keeps the paging keys
    of the full page, which is what the `truncate` fault reproduces.
    """
    paging = endpoint.pagination
    size = resolve_size(paging, params)
    offset, problem = _resolve_offset(endpoint, rows, params, size, id_field)
    if problem is not None:
        return {"error": "invalid_request", "message": problem}, HTTP_BAD_REQUEST

    total = len(rows)
    page = rows if paging.style is PaginationStyle.NONE else rows[offset : offset + size]
    next_offset = offset + len(page)
    has_next = next_offset < total
    served = page if truncate_to is None else page[:truncate_to]
    return _assemble(endpoint, served, total, next_offset, has_next, request_url, base_path), HTTP_OK


def _assemble(
    endpoint: Endpoint,
    page: list[Row],
    total: int,
    next_offset: int,
    has_next: bool,
    request_url: str,
    base_path: str,
) -> object:
    envelope = endpoint.envelope
    if envelope.bare_array:
        return page

    body: dict[str, Any] = deepcopy(envelope.static)
    set_path(body, envelope.items, page)
    if envelope.total:
        set_path(body, envelope.total, total)
    if envelope.has_more:
        set_path(body, envelope.has_more, has_next)
    _attach_next(body, endpoint, next_offset, has_next, request_url, base_path)
    return body


def _attach_next(
    body: dict[str, Any],
    endpoint: Endpoint,
    next_offset: int,
    has_next: bool,
    request_url: str,
    base_path: str,
) -> None:
    field = endpoint.continuation_field
    if not field or field == "has_more":
        return
    paging = endpoint.pagination
    path = getattr(endpoint.envelope, field)
    if paging.style is PaginationStyle.CURSOR:
        set_path(body, path, encode_cursor(next_offset) if has_next else None)
    elif paging.style is PaginationStyle.NEXT_ROUTE:
        set_path(body, path, _next_route(paging, base_path, next_offset) if has_next else None)
    elif paging.style is PaginationStyle.NEXT_URL:
        set_path(body, path, _with_param(request_url, paging.param, str(next_offset + paging.page_base)) if has_next else None)


def _next_route(paging: Pagination, base_path: str, next_offset: int) -> str:
    token = encode_cursor(next_offset)
    route = paging.next_route or ""
    return base_path + route.replace("{" + paging.param + "}", token).replace("{cursor}", token)


def _with_param(url: str, name: str, value: str) -> str:
    parts = urlsplit(url)
    query = [(key, held) for key, held in parse_qsl(parts.query, keep_blank_values=True) if key != name]
    query.append((name, value))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def _resolve_offset(
    endpoint: Endpoint,
    rows: list[Row],
    params: Mapping[str, str],
    size: int,
    id_field: str,
) -> tuple[int, str | None]:
    paging = endpoint.pagination
    if paging.style in _TOKEN_STYLES:
        return _offset_from_token(paging, params)
    if paging.style is PaginationStyle.PAGE:
        return _offset_from_number(paging, params, size), None
    if paging.style in _INDEX_STYLES:
        return _offset_from_number(paging, params, 1), None
    if paging.style is PaginationStyle.LAST_ITEM_ID:
        return _offset_from_last_id(paging, rows, params, id_field)
    return 0, None


def _offset_from_token(paging: Pagination, params: Mapping[str, str]) -> tuple[int, str | None]:
    token = params.get(paging.param)
    if not token:
        return 0, None
    offset = decode_cursor(token)
    if offset is None:
        return 0, f"'{paging.param}' does not carry a cursor this server issued"
    return offset, None


def _offset_from_number(paging: Pagination, params: Mapping[str, str], step: int) -> int:
    """`page_base` says which number the first page carries: `0` for `page_num`, `1` for `startIndex`."""
    asked = _read_int(params, paging.param)
    if asked is None:
        return 0
    return max(asked - paging.page_base, 0) * step


def _offset_from_last_id(paging: Pagination, rows: list[Row], params: Mapping[str, str], id_field: str) -> tuple[int, str | None]:
    """The caller sends the previous page's last item id, so the next page starts after that row."""
    last_id = params.get(paging.param)
    if not last_id:
        return 0, None
    for index, row in enumerate(rows):
        if str(row.get(id_field)) == str(last_id):
            return index + 1, None
    return 0, f"'{paging.param}' names an id this collection does not hold: {last_id}"


def _read_int(params: Mapping[str, str], name: str) -> int | None:
    raw = params.get(name)
    if raw is None:
        return None
    try:
        return int(str(raw).strip())
    except ValueError:
        return None
