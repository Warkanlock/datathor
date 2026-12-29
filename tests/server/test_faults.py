from __future__ import annotations

import socket
import threading
import time
from contextlib import contextmanager
from http.client import HTTPConnection, IncompleteRead
from typing import TYPE_CHECKING

import httpx2
import pytest
import uvicorn
from fastapi.testclient import TestClient

from datathor.server.app import build_app
from datathor.server.faults import ANY_PATH, ConnectionDroppedError, Fault, FaultMode, FaultStore
from datathor.spec.models import Endpoint
from tests.server.conftest import PAGE_SIZE, dataset_of, payment_rows, payment_spec

if TYPE_CHECKING:
    from collections.abc import Iterator

    from fastapi import FastAPI

LIST_ENDPOINT = {
    "path": "/payments",
    "entity": "payment",
    "envelope": {"items": "items", "cursor": "cursor", "total": "total"},
    "pagination": {"style": "cursor", "param": "cursor", "size_param": "limit", "default_size": 10},
}
SECOND_ENDPOINT = {"path": "/refunds", "entity": "payment", "envelope": {"items": "items"}, "pagination": {"style": "none"}}


@contextmanager
def served(app: FastAPI) -> Iterator[str]:
    """Run one app under uvicorn, so a test can observe real socket behaviour."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    if not server.started:
        server.should_exit = True
        pytest.fail("uvicorn did not start")
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


@pytest.fixture
def store() -> FaultStore:
    return FaultStore()


@pytest.fixture
def client(store: FaultStore) -> TestClient:
    spec = payment_spec(LIST_ENDPOINT)
    return TestClient(build_app(spec, dataset_of(payment_rows()), store))


class TestStore:
    def test_take_gives_nothing_for_an_unknown_path(self, store: FaultStore):
        store.add(Fault(path="/payments"))
        assert store.take("/refunds") is None

    def test_take_counts_the_uses_down_and_removes_at_zero(self, store: FaultStore):
        store.add(Fault(path="/payments", times=2))
        assert store.take("/payments") is not None
        assert len(store) == 1
        assert store.take("/payments") is not None
        assert len(store) == 0
        assert store.take("/payments") is None

    def test_an_exact_path_wins_over_a_wildcard(self, store: FaultStore):
        store.add(Fault(path=ANY_PATH, status=500))
        store.add(Fault(path="/payments", status=429))
        assert store.take("/payments").status == 429

    def test_list_gives_a_copy(self, store: FaultStore):
        store.add(Fault(path="/payments"))
        store.list().clear()
        assert len(store) == 1

    def test_clear_removes_everything(self, store: FaultStore):
        store.add(Fault(path="/payments"))
        store.clear()
        assert store.list() == []

    def test_concurrent_takes_never_hand_out_more_than_declared(self):
        store = FaultStore()
        store.add(Fault(path="/payments", times=20))
        taken: list[object] = []
        lock = threading.Lock()

        def drain() -> None:
            for _ in range(20):
                claimed = store.take("/payments")
                if claimed is not None:
                    with lock:
                        taken.append(claimed)

        threads = [threading.Thread(target=drain) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert len(taken) == 20


class TestStatusMode:
    def test_a_fault_fires_once_and_then_clears(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", status=500))
        assert client.get("/payments").status_code == 500
        assert client.get("/payments").status_code == 200

    def test_a_fault_fires_on_the_nth_call(self, client: TestClient, store: FaultStore):
        assert client.get("/payments").status_code == 200
        assert client.get("/payments").status_code == 200
        store.add(Fault(path="/payments", status=503))
        assert client.get("/payments").status_code == 503
        assert client.get("/payments").status_code == 200

    def test_times_two_fires_exactly_twice(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", status=500, times=2))
        assert [client.get("/payments").status_code for _ in range(3)] == [500, 500, 200]

    def test_429_carries_retry_after(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", status=429, retry_after=7))
        response = client.get("/payments")
        assert response.status_code == 429
        assert response.headers["Retry-After"] == "7"

    def test_no_retry_after_header_when_it_is_not_declared(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", status=500))
        assert "Retry-After" not in client.get("/payments").headers

    @pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 422, 500, 502, 503, 504])
    def test_every_status_a_connector_reads_differently_arrives_verbatim(self, client: TestClient, store: FaultStore, status):
        store.add(Fault(path="/payments", status=status))
        response = client.get("/payments")
        assert response.status_code == status
        assert response.json()["error"] == "fault"

    def test_a_status_fault_needs_no_wrong_credentials(self):
        """The gate runs after auth, so a `429` reaches a caller that authenticated correctly."""
        store = FaultStore()
        spec = payment_spec(LIST_ENDPOINT, auth={"kind": "bearer_static"})
        client = TestClient(build_app(spec, dataset_of(payment_rows()), store))
        store.add(Fault(path="/payments", status=429, retry_after=1))
        assert client.get("/payments").status_code == 401
        assert client.get("/payments", headers={"Authorization": "Bearer x"}).status_code == 429

    def test_a_missing_status_falls_back_to_500(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", mode=FaultMode.STATUS))
        assert client.get("/payments").status_code == 500


class TestWildcardPath:
    def test_a_wildcard_matches_every_endpoint(self, store: FaultStore):
        spec = payment_spec(LIST_ENDPOINT)
        spec = spec.model_copy(update={"endpoints": (*spec.endpoints, Endpoint(**SECOND_ENDPOINT))})
        client = TestClient(build_app(spec, dataset_of(payment_rows()), store))
        store.add(Fault(path=ANY_PATH, status=429, times=2))
        assert client.get("/payments").status_code == 429
        assert client.get("/refunds").status_code == 429
        assert client.get("/payments").status_code == 200


class TestTruncateMode:
    def test_returns_a_short_page_and_keeps_the_paging_keys(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", mode=FaultMode.TRUNCATE, truncate_to=3))
        body = client.get("/payments").json()
        assert len(body["items"]) == 3
        assert body["cursor"]
        assert body["total"] == len(payment_rows())

    def test_the_status_stays_200(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", mode=FaultMode.TRUNCATE, truncate_to=2))
        assert client.get("/payments").status_code == 200

    def test_truncate_to_zero_gives_an_empty_page_with_paging_keys(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", mode=FaultMode.TRUNCATE, truncate_to=0))
        body = client.get("/payments").json()
        assert body["items"] == []
        assert body["cursor"]

    def test_the_next_page_is_whole_again(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", mode=FaultMode.TRUNCATE, truncate_to=3))
        assert len(client.get("/payments").json()["items"]) == 3
        assert len(client.get("/payments").json()["items"]) == PAGE_SIZE


class TestSlowMode:
    def test_answers_normally_after_the_delay(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", mode=FaultMode.SLOW, delay_ms=120))
        started = time.monotonic()
        response = client.get("/payments")
        elapsed_ms = (time.monotonic() - started) * 1000
        assert response.status_code == 200
        assert len(response.json()["items"]) == PAGE_SIZE
        assert elapsed_ms >= 100

    def test_a_slow_fault_without_a_delay_answers_at_once(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", mode=FaultMode.SLOW))
        assert client.get("/payments").status_code == 200


class TestCloseMode:
    """
    A dropped connection must not look like an auth failure.

    The answer carries `200` and then aborts the body: an ASGI app cannot hold back the
    status line, and a handler that raises before it writes gets a `500`, which is a
    different signal. What matters is that the client raises a transport error rather than
    reading a status it could mistake for a refusal.
    """

    def test_the_answer_aborts_instead_of_carrying_a_status(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", mode=FaultMode.CLOSE))
        with pytest.raises(ConnectionDroppedError):
            client.get("/payments")

    def test_the_next_call_answers_normally(self, client: TestClient, store: FaultStore):
        store.add(Fault(path="/payments", mode=FaultMode.CLOSE))
        with pytest.raises(ConnectionDroppedError):
            client.get("/payments")
        assert client.get("/payments").status_code == 200

    def test_a_real_client_reads_a_transport_failure_and_no_refusal(self, store: FaultStore):
        spec = payment_spec(LIST_ENDPOINT)
        app = build_app(spec, dataset_of(payment_rows()), store)
        with served(app) as base_url:
            store.add(Fault(path="/payments", mode=FaultMode.CLOSE))
            with pytest.raises(httpx2.TransportError) as caught:
                httpx2.get(f"{base_url}/payments", timeout=5, trust_env=False)
            # Not an HTTPStatusError: no 4xx or 5xx reaches the caller, so a client cannot
            # route this to its auth-failure branch.
            assert not isinstance(caught.value, httpx2.HTTPStatusError)
            assert httpx2.get(f"{base_url}/payments", timeout=5, trust_env=False).status_code == 200

    def test_the_aborted_body_is_unreadable_to_a_stdlib_client(self, store: FaultStore):
        spec = payment_spec(LIST_ENDPOINT)
        app = build_app(spec, dataset_of(payment_rows()), store)
        with served(app) as base_url:
            store.add(Fault(path="/payments", mode=FaultMode.CLOSE))
            host = base_url.removeprefix("http://")
            connection = HTTPConnection(host, timeout=5)
            connection.request("GET", "/payments")
            response = connection.getresponse()
            assert response.status == 200
            with pytest.raises(IncompleteRead):
                response.read()
            connection.close()


class TestStoreIsolation:
    def test_two_apps_do_not_share_a_fault_store(self):
        spec = payment_spec(LIST_ENDPOINT)
        rows = payment_rows()
        first_store = FaultStore()
        first = TestClient(build_app(spec, dataset_of(rows), first_store))
        second = TestClient(build_app(spec, dataset_of(rows)))
        first_store.add(Fault(path="/payments", status=500))
        assert first.get("/payments").status_code == 500
        assert second.get("/payments").status_code == 200

    def test_an_app_built_without_a_store_gets_its_own(self):
        spec = payment_spec(LIST_ENDPOINT)
        rows = payment_rows()
        first = build_app(spec, dataset_of(rows))
        second = build_app(spec, dataset_of(rows))
        assert first.state.faults is not second.state.faults

    def test_a_passed_store_is_the_one_on_state(self, store: FaultStore):
        app = build_app(payment_spec(LIST_ENDPOINT), dataset_of(payment_rows()), store)
        assert app.state.faults is store


def test_queue_order_counts_only_calls_that_reach_the_front_rule(store: FaultStore, client: TestClient) -> None:
    store.add(Fault(path=ANY_PATH, status=503))
    store.add(Fault(path="/payments", status=429, after=1))
    store.add(Fault(path="/payments", status=409, after=1))
    assert [client.get("/payments").status_code for _ in range(6)] == [200, 429, 200, 409, 503, 200]
