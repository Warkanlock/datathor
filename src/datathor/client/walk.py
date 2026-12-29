from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from datathor.paths import get_path
from datathor.spec.models import NEXT_PAGE_FIELDS, PaginationStyle

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from datathor.spec.models import Endpoint, Pagination, Spec

# A walk that reaches this many pages has looped. A real client has its own ceiling; this one
# exists so a bug ends as an error instead of a hang.
PAGE_CEILING = 200


@dataclass(frozen=True)
class PageRequest:
    """One call a walk wants made. `params` is empty when `url` already carries the query."""

    url: str
    params: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Page:
    """One answered page: the rows it carried, and the body they came from."""

    rows: list[dict[str, Any]]
    body: Any
    number: int


def walk_pages(
    spec: Spec,
    endpoint: Endpoint,
    get: Callable[[PageRequest], Any],
    size: int | None = None,
    ceiling: int = PAGE_CEILING,
) -> Iterator[Page]:
    """
    Follow every page of one endpoint, using only what each response body carries.

    `get` is the seam: it takes a `PageRequest` and returns the decoded body. An in-process
    caller passes a test client, a caller over a socket passes an HTTP library, and neither has
    to know how a style signals its next page.

    One implementation covers all seven styles, because every style has the same job: hand the
    caller a way to reach the next page, or say there is none. Three hand-written copies of this
    used to live outside the package, and they drifted: one double-prefixed a `next_route`
    cursor, which read as a broken route rather than as a walker bug.

    Raises `RuntimeError` when the walk passes `ceiling` pages, which means it looped.
    """
    paging = endpoint.pagination
    base = spec.base_path + endpoint.path
    asked = size if size is not None else paging.default_size
    params: dict[str, str] = {paging.size_param: str(asked)} if size is not None and paging.size_param else {}

    request = PageRequest(url=base, params=params)
    collected = 0
    number = 0

    while number < ceiling:
        body = get(request)
        rows = _items(endpoint, body)
        number += 1
        collected += len(rows)
        yield Page(rows=rows, body=body, number=number)

        following = _next_request(spec, endpoint, body, rows, collected, asked)
        if following is None:
            return
        request = following

    raise RuntimeError(f"the walk of '{endpoint.path}' passed {ceiling} pages, so it is looping")


def walk_rows(spec: Spec, endpoint: Endpoint, get: Callable[[PageRequest], Any], size: int | None = None) -> list[dict[str, Any]]:
    """Every row of one endpoint, in page order. The common case, on top of `walk_pages`."""
    return [row for page in walk_pages(spec, endpoint, get, size=size) for row in page.rows]


def _items(endpoint: Endpoint, body: Any) -> list[dict[str, Any]]:
    if endpoint.envelope.bare_array:
        return list(body) if isinstance(body, list) else []
    found = get_path(body, endpoint.envelope.items, [])
    return list(found) if isinstance(found, list) else []


def _next_request(spec: Spec, endpoint: Endpoint, body: Any, rows: list[dict[str, Any]], collected: int, asked: int) -> PageRequest | None:
    paging = endpoint.pagination
    envelope = endpoint.envelope
    base = spec.base_path + endpoint.path
    size_params = {paging.size_param: str(asked)} if paging.size_param else {}

    if paging.style is PaginationStyle.CURSOR:
        token = _follow(body, envelope.cursor)
        return PageRequest(base, {**size_params, paging.param: str(token)}) if token else None

    if paging.style is PaginationStyle.NEXT_ROUTE:
        route = None
        for name in NEXT_PAGE_FIELDS[paging.style]:
            route = _follow(body, getattr(envelope, name))
            if route:
                break
        return PageRequest(str(route), dict(size_params)) if route else None

    if paging.style is PaginationStyle.NEXT_URL:
        url = _follow(body, envelope.next_url)
        # An absolute URL already carries its query, so sending params too would duplicate it.
        return PageRequest(str(url)) if url else None

    if paging.style is PaginationStyle.LAST_ITEM_ID:
        if not rows or not _follow(body, envelope.has_more, default=False):
            return None
        last = rows[-1].get(spec.entity(endpoint.entity).id_field)
        return PageRequest(base, {**size_params, paging.param: str(last)})

    return _next_index_request(paging, base, size_params, rows, collected, paging.effective_size(asked))


def _follow(body: Any, path: str | None, default: Any = None) -> Any:
    """
    Read a declared envelope path, or return the default when the spec declares none.

    Never calls `get_path` with an empty path: that returns the whole body, and a null cursor on
    the last page then became a URL made of the response.
    """
    if not path:
        return default
    return get_path(body, path, default=default)


def _next_index_request(paging: Pagination, base: str, size_params: dict[str, str], rows: list[dict[str, Any]], collected: int, size: int) -> PageRequest | None:
    """OFFSET and PAGE. A short page is the only stop signal a real client reads."""
    if paging.style is PaginationStyle.NONE or len(rows) < size:
        return None
    if paging.style is PaginationStyle.PAGE:
        return PageRequest(base, {**size_params, paging.param: str(collected // size + paging.page_base)})
    return PageRequest(base, {**size_params, paging.param: str(collected + paging.page_base)})


def next_page_fields(style: PaginationStyle) -> tuple[str, ...]:
    """The envelope fields this style follows. The same table the server writes from."""
    return NEXT_PAGE_FIELDS[style]
