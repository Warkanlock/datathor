from __future__ import annotations

import pytest

from datathor.server.pagination import HTTP_BAD_REQUEST, HTTP_OK, build_page, decode_cursor, encode_cursor, resolve_size
from datathor.server.paths import get_path, set_path
from datathor.spec.models import NEXT_PAGE_FIELDS, Endpoint, Envelope, Pagination, PaginationStyle
from tests.server.conftest import endpoint_named, payment_rows, payment_spec


def _endpoint(**paging: object) -> Endpoint:
    return Endpoint(path="/payments", entity="payment", envelope=Envelope(items="items", cursor="pageInfo.nextPageCursor", total="totalCount"), pagination=Pagination(**paging))


class TestPaths:
    def test_set_path_creates_intermediate_dicts(self):
        body: dict = {}
        set_path(body, "paging.next.after", "abc")
        assert body == {"paging": {"next": {"after": "abc"}}}

    def test_set_path_keeps_sibling_keys(self):
        body: dict = {"paging": {"total": 3}}
        set_path(body, "paging.next", None)
        assert body == {"paging": {"total": 3, "next": None}}

    def test_set_path_replaces_a_non_dict_step(self):
        body: dict = {"paging": "not a dict"}
        set_path(body, "paging.next", 1)
        assert body == {"paging": {"next": 1}}

    def test_set_path_rejects_an_empty_path(self):
        with pytest.raises(ValueError, match="non-empty path"):
            set_path({}, "", 1)

    def test_get_path_round_trips(self):
        body: dict = {}
        set_path(body, "pageInfo.nextPageCursor", "tok")
        assert get_path(body, "pageInfo.nextPageCursor") == "tok"

    def test_get_path_gives_the_default_for_a_missing_step(self):
        assert get_path({"a": {}}, "a.b.c", default="fallback") == "fallback"

    def test_get_path_gives_the_body_for_an_empty_path(self):
        assert get_path([1, 2], "") == [1, 2]


class TestCursorToken:
    def test_round_trips(self):
        assert decode_cursor(encode_cursor(30)) == 30

    def test_is_stable_for_the_same_offset(self):
        assert encode_cursor(20) == encode_cursor(20)

    def test_differs_per_offset(self):
        assert encode_cursor(20) != encode_cursor(30)

    def test_does_not_leak_the_offset(self):
        token = encode_cursor(20)
        assert token != "20"
        assert not token.isdigit()

    @pytest.mark.parametrize("token", ["", "20", "not-base64!!", "MjA", "!!!!"])
    def test_rejects_a_token_it_did_not_issue(self, token):
        assert decode_cursor(token) is None


class TestSize:
    def test_falls_back_to_the_default(self):
        assert resolve_size(Pagination(size_param="limit", default_size=10), {}) == 10

    def test_honours_a_caller_supplied_size(self):
        assert resolve_size(Pagination(size_param="limit", default_size=10), {"limit": "25"}) == 25

    def test_clamps_to_max_size(self):
        assert resolve_size(Pagination(size_param="limit", default_size=10, max_size=50), {"limit": "500"}) == 50

    @pytest.mark.parametrize("raw", ["", "abc", "0", "-5", "1.5"])
    def test_falls_back_when_the_value_is_not_a_positive_number(self, raw):
        assert resolve_size(Pagination(size_param="limit", default_size=10), {"limit": raw}) == 10

    def test_ignores_the_query_when_no_size_param_is_declared(self):
        assert resolve_size(Pagination(default_size=10), {"limit": "25"}) == 10


class TestBuildPage:
    def test_cursor_page_carries_the_token_at_the_dotted_path(self):
        endpoint = _endpoint(style=PaginationStyle.CURSOR, param="cursor", size_param="limit", default_size=10)
        body, status = build_page(endpoint, payment_rows(47), {}, "http://mock/payments")
        assert status == HTTP_OK
        assert len(body["items"]) == 10
        assert body["totalCount"] == 47
        assert decode_cursor(body["pageInfo"]["nextPageCursor"]) == 10

    def test_cursor_is_none_on_the_last_page(self):
        endpoint = _endpoint(style=PaginationStyle.CURSOR, param="cursor", size_param="limit", default_size=10)
        body, _ = build_page(endpoint, payment_rows(47), {"cursor": encode_cursor(40)}, "http://mock/payments")
        assert len(body["items"]) == 7
        assert body["pageInfo"]["nextPageCursor"] is None

    def test_a_forged_cursor_is_a_client_error(self):
        endpoint = _endpoint(style=PaginationStyle.CURSOR, param="cursor", default_size=10)
        body, status = build_page(endpoint, payment_rows(47), {"cursor": "10"}, "http://mock/payments")
        assert status == HTTP_BAD_REQUEST
        assert body["error"] == "invalid_request"

    def test_total_is_the_full_count_not_the_page_count(self):
        endpoint = _endpoint(style=PaginationStyle.CURSOR, default_size=10)
        body, _ = build_page(endpoint, payment_rows(47), {}, "http://mock/payments")
        assert body["totalCount"] == 47

    def test_static_keys_merge_in_and_declared_paths_win(self):
        endpoint = Endpoint(
            path="/payments",
            entity="payment",
            envelope=Envelope(items="Items", total="Total", static={"ApiVersion": "2", "Total": 0}),
            pagination=Pagination(style=PaginationStyle.NONE),
        )
        body, _ = build_page(endpoint, payment_rows(3), {}, "http://mock/payments")
        assert body["ApiVersion"] == "2"
        assert body["Total"] == 3
        assert len(body["Items"]) == 3

    def test_truncate_shortens_the_page_and_keeps_the_paging_keys(self):
        endpoint = _endpoint(style=PaginationStyle.CURSOR, default_size=10)
        body, _ = build_page(endpoint, payment_rows(47), {}, "http://mock/payments", truncate_to=3)
        assert len(body["items"]) == 3
        assert decode_cursor(body["pageInfo"]["nextPageCursor"]) == 10

    def test_an_offset_past_the_end_gives_an_empty_page(self):
        endpoint = _endpoint(style=PaginationStyle.OFFSET, param="startIndex", page_base=1, default_size=10)
        body, status = build_page(endpoint, payment_rows(40), {"startIndex": "41"}, "http://mock/payments")
        assert status == HTTP_OK
        assert body["items"] == []


class TestValidatorAndWriterShareOneTable:
    """
    A style that validates clean must serve a way to reach page two.

    The validator and the writer once held separate tables of which envelope field carries the
    next page, and they disagreed. The failure was silent, which is the worst shape: a
    `last_item_id` endpoint declaring only a cursor path, and a `next_route` endpoint declaring
    only a next_url path, both validated with zero warnings and then answered 200 with no
    paging key at all. A client walked one page, stopped, and the test passed.
    """

    def test_the_table_covers_every_style(self):
        # A new style with no entry raises KeyError in both readers, which is the point: the
        # table is the one place a style is declared, so it cannot be forgotten silently.
        assert set(NEXT_PAGE_FIELDS) == set(PaginationStyle)

    def test_every_field_the_table_names_exists_on_the_envelope(self):
        for style, fields in NEXT_PAGE_FIELDS.items():
            for field in fields:
                assert field in Envelope.model_fields, f"{style.value} names envelope field {field!r}, which does not exist"

    @pytest.mark.parametrize(
        ("style", "envelope", "param"),
        [
            ("last_item_id", {"items": "data", "cursor": "next"}, "starting_after"),
            # next_route accepts cursor OR next_url, so it is only wrong with neither.
            ("next_route", {"items": "records", "total": "totalSize"}, "cursor"),
            ("cursor", {"items": "items", "next_url": "page.next"}, "cursor"),
            ("next_url", {"items": "data", "cursor": "next"}, "start"),
        ],
    )
    def test_a_style_with_the_wrong_envelope_field_is_flagged(self, style: str, envelope: dict, param: str):
        paging = {"style": style, "param": param, "size_param": "limit"}
        if style == "next_route":
            paging["next_route"] = "/payments"
        spec = payment_spec({"path": "/payments", "entity": "payment", "envelope": envelope, "pagination": paging})
        assert any("cannot reach the next page" in warning for warning in spec.warnings), spec.warnings

    @pytest.mark.parametrize(
        ("style", "envelope", "param", "expected_key"),
        [
            ("last_item_id", {"items": "data", "has_more": "has_more"}, "starting_after", "has_more"),
            ("next_route", {"items": "records", "cursor": "nextRecordsUrl"}, "cursor", "nextRecordsUrl"),
            ("next_route", {"items": "records", "next_url": "nextRecordsUrl"}, "cursor", "nextRecordsUrl"),
            ("cursor", {"items": "items", "cursor": "next"}, "cursor", "next"),
            ("next_url", {"items": "data", "next_url": "next"}, "start", "next"),
        ],
    )
    def test_a_style_that_validates_clean_serves_its_paging_key(self, style: str, envelope: dict, param: str, expected_key: str):
        paging = {"style": style, "param": param, "size_param": "limit"}
        if style == "next_route":
            paging["next_route"] = "/payments"
        endpoint = {"path": "/payments", "entity": "payment", "envelope": envelope, "pagination": paging}
        spec = payment_spec(endpoint)
        assert spec.warnings == (), spec.warnings

        body, status = build_page(endpoint_named(spec, "/payments"), payment_rows(), {"limit": "5"}, "http://t/payments")
        assert status == HTTP_OK
        assert get_path(body, expected_key) is not None, f"{style} validated clean and served no {expected_key}: {body}"
