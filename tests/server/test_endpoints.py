from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from datathor.server.pagination import HTTP_BAD_REQUEST, decode_cursor
from datathor.server.paths import get_path
from tests.server.conftest import PAGE_SIZE, PAYMENT_COUNT, client_for, endpoint_named, items_of, payment_rows, payment_spec, walk

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

STYLE_PATHS = [
    "/payments/cursor",
    "/payments/page",
    "/payments/offset",
    "/payments/last-item-id",
    "/payments/next-url",
    "/payments/next-route",
    "/payments/all",
]


class TestEveryStyleWalksTheWholeCollection:
    """The one acceptance test every style passes: 47 rows, page size 10, no duplicate and no gap."""

    @pytest.mark.parametrize("path", STYLE_PATHS)
    def test_walk_collects_every_row_exactly_once(self, styles_client: TestClient, styles_spec, path):
        endpoint = endpoint_named(styles_spec, path)
        collected, pages = walk(styles_client, styles_spec, endpoint)
        ids = [row["id"] for row in collected]
        assert ids == [row["id"] for row in payment_rows()]
        assert len(set(ids)) == PAYMENT_COUNT
        assert pages <= PAYMENT_COUNT // PAGE_SIZE + 2


class TestShortPageStops:
    @pytest.mark.parametrize("path", ["/payments/offset", "/payments/page"])
    def test_the_final_page_is_shorter_than_the_size_asked_for(self, styles_client: TestClient, styles_spec, path):
        endpoint = endpoint_named(styles_spec, path)
        paging = endpoint.pagination
        last_page_start = (PAYMENT_COUNT // PAGE_SIZE) * PAGE_SIZE
        param = str(last_page_start // PAGE_SIZE + paging.page_base) if path.endswith("page") else str(last_page_start + paging.page_base)
        response = styles_client.get(styles_spec.base_path + endpoint.path, params={paging.param: param})
        page = items_of(endpoint, response.json())
        assert 0 < len(page) < PAGE_SIZE

    @pytest.mark.parametrize("path", STYLE_PATHS)
    def test_an_exactly_divisible_collection_still_terminates(self, styles_spec, path):
        """40 rows and page size 10 divides exactly. The walk ends on an empty final page."""
        endpoint = endpoint_named(styles_spec, path)
        client = client_for(styles_spec, rows=payment_rows(40))
        client.headers.update({"Authorization": "Bearer test-token"})
        collected, pages = walk(client, styles_spec, endpoint)
        assert [row["id"] for row in collected] == [row["id"] for row in payment_rows(40)]
        assert pages <= 6

    @pytest.mark.parametrize("path", ["/payments/offset", "/payments/page"])
    def test_the_page_after_an_exactly_divisible_collection_is_empty(self, styles_spec, path):
        """`offset` and `page` carry no next pointer, so the stop signal is an empty page one step past the end."""
        endpoint = endpoint_named(styles_spec, path)
        paging = endpoint.pagination
        client = client_for(styles_spec, rows=payment_rows(40))
        client.headers.update({"Authorization": "Bearer test-token"})
        past_end = "4" if path.endswith("page") else "40"
        response = client.get(styles_spec.base_path + endpoint.path, params={paging.param: str(int(past_end) + paging.page_base)})
        assert response.status_code == 200
        assert items_of(endpoint, response.json()) == []

    @pytest.mark.parametrize("path", ["/payments/cursor", "/payments/next-route"])
    def test_a_full_final_page_closes_the_pointer_instead(self, styles_spec, path):
        """A style that carries a next pointer needs no empty page: the pointer goes `None` on a full final page."""
        endpoint = endpoint_named(styles_spec, path)
        client = client_for(styles_spec, rows=payment_rows(40))
        client.headers.update({"Authorization": "Bearer test-token"})
        body = client.get(styles_spec.base_path + endpoint.path, params={"limit": "40"}).json()
        assert len(items_of(endpoint, body)) == 40
        assert get_path(body, endpoint.envelope.cursor or "") is None


class TestPageSize:
    def test_a_caller_supplied_size_is_honoured(self, styles_client: TestClient, styles_spec):
        endpoint = endpoint_named(styles_spec, "/payments/cursor")
        response = styles_client.get(styles_spec.base_path + endpoint.path, params={"limit": "25"})
        assert len(items_of(endpoint, response.json())) == 25

    def test_a_size_above_max_size_is_clamped(self):
        spec = payment_spec(
            {
                "path": "/payments",
                "entity": "payment",
                "envelope": {"items": "items", "cursor": "cursor"},
                "pagination": {"style": "cursor", "param": "cursor", "size_param": "limit", "default_size": 10, "max_size": 20},
            }
        )
        client = client_for(spec)
        body = client.get("/payments", params={"limit": "500"}).json()
        assert len(body["items"]) == 20

    def test_a_caller_supplied_size_holds_across_the_whole_walk(self, styles_client: TestClient, styles_spec):
        endpoint = endpoint_named(styles_spec, "/payments/cursor")
        collected, pages = walk(styles_client, styles_spec, endpoint, size=20)
        assert len(collected) == PAYMENT_COUNT
        assert pages == 3


class TestCursorStyle:
    def test_writes_to_the_declared_dotted_path(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/cursor").json()
        assert decode_cursor(body["pageInfo"]["nextPageCursor"]) == PAGE_SIZE

    def test_the_cursor_is_none_on_the_last_page(self, styles_client: TestClient, styles_spec):
        url = styles_spec.base_path + "/payments/cursor"
        body = styles_client.get(url).json()
        token = body["pageInfo"]["nextPageCursor"]
        while token:
            body = styles_client.get(url, params={"cursor": token}).json()
            token = body["pageInfo"]["nextPageCursor"]
        assert get_path(body, "pageInfo.nextPageCursor", default="absent") is None

    def test_the_token_is_stable_for_the_same_offset(self, styles_client: TestClient, styles_spec):
        url = styles_spec.base_path + "/payments/cursor"
        first = styles_client.get(url).json()["pageInfo"]["nextPageCursor"]
        again = styles_client.get(url).json()["pageInfo"]["nextPageCursor"]
        assert first == again

    def test_a_raw_offset_is_refused(self, styles_client: TestClient, styles_spec):
        response = styles_client.get(styles_spec.base_path + "/payments/cursor", params={"cursor": "10"})
        assert response.status_code == HTTP_BAD_REQUEST


class TestPageStyle:
    def test_page_base_zero_starts_at_page_zero(self, styles_client: TestClient, styles_spec):
        url = styles_spec.base_path + "/payments/page"
        first = styles_client.get(url, params={"page_num": "0"}).json()
        implicit = styles_client.get(url).json()
        assert get_path(first, "data.payments") == get_path(implicit, "data.payments")
        assert get_path(first, "data.payments")[0]["id"] == "pay-0000"

    def test_page_one_is_the_second_page(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/page", params={"page_num": "1"}).json()
        assert get_path(body, "data.payments")[0]["id"] == "pay-0010"

    def test_page_base_one_starts_at_page_one(self):
        spec = payment_spec(
            {
                "path": "/payments",
                "entity": "payment",
                "envelope": {"items": "items"},
                "pagination": {"style": "page", "param": "page", "size_param": "per_page", "default_size": 10, "page_base": 1},
            }
        )
        client = client_for(spec)
        assert client.get("/payments", params={"page": "1"}).json()["items"][0]["id"] == "pay-0000"
        assert client.get("/payments", params={"page": "2"}).json()["items"][0]["id"] == "pay-0010"


class TestOffsetStyle:
    def test_page_base_one_starts_at_index_one(self, styles_client: TestClient, styles_spec):
        url = styles_spec.base_path + "/payments/offset"
        first = styles_client.get(url, params={"startIndex": "1"}).json()
        assert first["Resources"][0]["id"] == "pay-0000"
        assert first["totalResults"] == PAYMENT_COUNT

    def test_the_index_is_a_row_index_not_a_page_number(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/offset", params={"startIndex": "11"}).json()
        assert body["Resources"][0]["id"] == "pay-0010"


class TestLastItemIdStyle:
    def test_resolves_the_previous_pages_last_id(self, styles_client: TestClient, styles_spec):
        url = styles_spec.base_path + "/payments/last-item-id"
        first = styles_client.get(url).json()
        assert first["has_more"] is True
        second = styles_client.get(url, params={"starting_after": first["data"][-1]["id"]}).json()
        assert second["data"][0]["id"] == "pay-0010"

    def test_an_unknown_id_is_a_client_error(self, styles_client: TestClient, styles_spec):
        response = styles_client.get(styles_spec.base_path + "/payments/last-item-id", params={"starting_after": "pay-9999"})
        assert response.status_code == HTTP_BAD_REQUEST
        assert "pay-9999" in response.json()["message"]

    def test_has_more_is_false_on_the_last_page(self, styles_client: TestClient, styles_spec):
        url = styles_spec.base_path + "/payments/last-item-id"
        body = styles_client.get(url, params={"starting_after": "pay-0039"}).json()
        assert len(body["data"]) == 7
        assert body["has_more"] is False


class TestNextUrlStyle:
    def test_returns_an_absolute_url_that_yields_the_next_page(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/next-url").json()
        next_url = get_path(body, "page.next")
        assert next_url.startswith("http")
        second = styles_client.get(next_url).json()
        assert second["data"][0]["id"] == "pay-0010"

    def test_the_url_keeps_a_caller_supplied_size(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/next-url", params={"page_size": "20"}).json()
        next_url = get_path(body, "page.next")
        assert "page_size=20" in next_url
        assert len(styles_client.get(next_url).json()["data"]) == 20

    def test_the_url_is_none_on_the_last_page(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/next-url", params={"start": "40"}).json()
        assert get_path(body, "page.next") is None


class TestNextRouteStyle:
    def test_returns_a_path_that_is_mounted_and_yields_the_next_page(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/next-route").json()
        route = body["nextRecordsUrl"]
        assert route.startswith(styles_spec.base_path + "/payments/query/")
        second = styles_client.get(route)
        assert second.status_code == 200
        assert second.json()["records"][0]["id"] == "pay-0010"

    def test_the_route_is_none_on_the_last_page(self, styles_client: TestClient, styles_spec):
        route = styles_client.get(styles_spec.base_path + "/payments/next-route").json()["nextRecordsUrl"]
        body = styles_client.get(route).json()
        while body["nextRecordsUrl"]:
            body = styles_client.get(body["nextRecordsUrl"]).json()
        assert body["nextRecordsUrl"] is None


class TestNoneStyle:
    def test_returns_the_whole_collection_in_one_response(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/all").json()
        assert len(body) == PAYMENT_COUNT

    def test_carries_no_paging_keys(self):
        spec = payment_spec({"path": "/payments", "entity": "payment", "envelope": {"items": "items", "total": "total"}, "pagination": {"style": "none"}})
        body = client_for(spec).get("/payments").json()
        assert set(body) == {"items", "total"}


class TestEnvelope:
    def test_an_empty_items_path_returns_a_bare_array(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/all").json()
        assert isinstance(body, list)

    def test_items_land_at_a_dotted_path(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/page").json()
        assert isinstance(body["data"]["payments"], list)
        assert body["meta"]["total"] == PAYMENT_COUNT

    def test_total_is_the_full_count_not_the_page_count(self, styles_client: TestClient, styles_spec):
        body = styles_client.get(styles_spec.base_path + "/payments/cursor").json()
        assert len(body["items"]) == PAGE_SIZE
        assert body["totalCount"] == PAYMENT_COUNT

    def test_vendor_key_casing_is_preserved(self):
        spec = payment_spec(
            {
                "path": "/payments",
                "entity": "payment",
                "envelope": {"items": "Items", "total": "startIndex", "has_more": "page-size", "static": {"NextPage": None}},
                "pagination": {"style": "offset", "param": "startIndex", "default_size": 10},
            }
        )
        body = client_for(spec).get("/payments").json()
        assert set(body) == {"Items", "startIndex", "page-size", "NextPage"}


class TestSingleEndpoint:
    def test_returns_the_bare_record(self):
        spec = payment_spec({"path": "/payments/{id}", "entity": "payment", "single": True})
        body = client_for(spec).get("/payments/pay-0003").json()
        assert body["id"] == "pay-0003"
        assert "items" not in body

    def test_an_unknown_id_gives_404(self):
        spec = payment_spec({"path": "/payments/{id}", "entity": "payment", "single": True})
        response = client_for(spec).get("/payments/pay-9999")
        assert response.status_code == 404
        assert response.json()["error"] == "not_found"


class TestFilters:
    def test_narrow_the_collection_and_the_total_reflects_the_filtered_count(self):
        spec = payment_spec(
            {
                "path": "/payments",
                "entity": "payment",
                "envelope": {"items": "items", "total": "total"},
                "filters": {"status": "state"},
                "pagination": {"style": "cursor", "param": "cursor", "size_param": "limit", "default_size": 100},
            }
        )
        client = client_for(spec)
        expected = sum(1 for row in payment_rows() if row["state"] == "SETTLED")
        body = client.get("/payments", params={"status": "SETTLED"}).json()
        assert body["total"] == expected
        assert all(row["state"] == "SETTLED" for row in body["items"])
        assert client.get("/payments").json()["total"] == PAYMENT_COUNT

    def test_an_unmatched_filter_value_gives_an_empty_collection(self):
        spec = payment_spec(
            {
                "path": "/payments",
                "entity": "payment",
                "envelope": {"items": "items", "total": "total"},
                "filters": {"status": "state"},
                "pagination": {"style": "cursor", "param": "cursor", "default_size": 10},
            }
        )
        body = client_for(spec).get("/payments", params={"status": "REFUNDED"}).json()
        assert body == {"items": [], "total": 0}


class TestAppState:
    def test_spec_dataset_and_faults_are_reachable(self, styles_client: TestClient, styles_spec, faults):
        app = styles_client.app
        assert app.state.spec is styles_spec
        assert app.state.faults is faults
        assert app.state.dataset.count("payment") == PAYMENT_COUNT


def test_a_nested_single_response_keeps_the_spec_unchanged() -> None:
    envelope = {"items": "data.result", "static": {"data": {"source": "local"}}}
    spec = payment_spec({"path": "/payments/{id}", "entity": "payment", "single": True, "envelope": envelope})
    client = client_for(spec)
    before = client.get("/_datathor/api/spec").json()
    for row in payment_rows(2):
        assert client.get(f"/payments/{row['id']}").json() == {"data": {"source": "local", "result": row}}
        assert client.get("/_datathor/api/spec").json() == before
