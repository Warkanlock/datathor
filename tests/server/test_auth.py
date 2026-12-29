from __future__ import annotations

import base64
from typing import TYPE_CHECKING

from tests.server.conftest import client_for, payment_spec

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

LIST_ENDPOINT = {
    "path": "/payments",
    "entity": "payment",
    "envelope": {"items": "items", "cursor": "cursor"},
    "pagination": {"style": "cursor", "param": "cursor", "size_param": "limit", "default_size": 10},
}


def _spec(auth: dict[str, object]) -> object:
    return payment_spec(LIST_ENDPOINT, auth=auth)


class TestNoAuth:
    def test_every_call_passes(self):
        assert client_for(_spec({"kind": "none"})).get("/payments").status_code == 200


class TestClientCredentials:
    def test_an_unauthenticated_call_returns_the_declared_status(self):
        client = client_for(_spec({"kind": "client_credentials", "token_path": "/oauth/token", "unauthorized_status": 403}))
        response = client.get("/payments")
        assert response.status_code == 403
        assert response.json()["error"] == "unauthorized"

    def test_the_token_endpoint_states_expires_in_explicitly(self):
        client = client_for(_spec({"kind": "client_credentials", "token_path": "/oauth/token", "expires_in": 1800}))
        body = client.post("/oauth/token").json()
        assert body["expires_in"] == 1800
        assert body["token_type"] == "Bearer"
        assert body["access_token"]

    def test_the_token_endpoint_needs_no_credentials(self):
        client = client_for(_spec({"kind": "client_credentials", "token_path": "/oauth/token"}))
        assert client.post("/oauth/token").status_code == 200

    def test_a_token_the_server_issued_is_accepted(self):
        client = client_for(_spec({"kind": "client_credentials", "token_path": "/oauth/token"}))
        token = client.post("/oauth/token").json()["access_token"]
        assert client.get("/payments", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    def test_a_made_up_token_is_rejected(self):
        client = client_for(_spec({"kind": "client_credentials", "token_path": "/oauth/token"}))
        response = client.get("/payments", headers={"Authorization": "Bearer i-made-this-up"})
        assert response.status_code == 401

    def test_two_apps_do_not_share_issued_tokens(self):
        spec = _spec({"kind": "client_credentials", "token_path": "/oauth/token"})
        first = client_for(spec)
        second = client_for(spec)
        token = first.post("/oauth/token").json()["access_token"]
        assert first.get("/payments", headers={"Authorization": f"Bearer {token}"}).status_code == 200
        assert second.get("/payments", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    def test_the_token_field_name_follows_the_spec(self):
        client = client_for(_spec({"kind": "client_credentials", "token_path": "/oauth/token", "token_field": "accessToken"}))
        assert "accessToken" in client.post("/oauth/token").json()

    def test_a_custom_scheme_is_required_on_the_header(self):
        client = client_for(_spec({"kind": "client_credentials", "token_path": "/oauth/token", "scheme": "Token"}))
        token = client.post("/oauth/token").json()["access_token"]
        assert client.get("/payments", headers={"Authorization": f"Bearer {token}"}).status_code == 401
        assert client.get("/payments", headers={"Authorization": f"Token {token}"}).status_code == 200


class TestBearerStatic:
    def test_any_non_empty_token_is_accepted(self):
        client = client_for(_spec({"kind": "bearer_static"}))
        assert client.get("/payments", headers={"Authorization": "Bearer anything"}).status_code == 200

    def test_a_missing_header_is_refused(self):
        assert client_for(_spec({"kind": "bearer_static"})).get("/payments").status_code == 401

    def test_a_header_with_no_token_is_refused(self):
        client = client_for(_spec({"kind": "bearer_static"}))
        assert client.get("/payments", headers={"Authorization": "Bearer "}).status_code == 401

    def test_no_token_endpoint_is_mounted_without_token_path(self):
        client = client_for(_spec({"kind": "bearer_static"}))
        assert client.post("/oauth/token").status_code == 404


class TestApiKey:
    def test_the_header_is_accepted(self):
        client = client_for(_spec({"kind": "api_key", "header": "X-Api-Key"}))
        assert client.get("/payments", headers={"X-Api-Key": "abc123"}).status_code == 200

    def test_the_query_parameter_is_accepted(self):
        client = client_for(_spec({"kind": "api_key", "header": "X-Api-Key", "query_param": "api_key"}))
        assert client.get("/payments", params={"api_key": "abc123"}).status_code == 200

    def test_neither_gives_the_declared_status(self):
        client = client_for(_spec({"kind": "api_key", "header": "X-Api-Key", "query_param": "api_key", "unauthorized_status": 403}))
        assert client.get("/payments").status_code == 403

    def test_an_empty_value_is_refused(self):
        client = client_for(_spec({"kind": "api_key", "header": "X-Api-Key"}))
        assert client.get("/payments", headers={"X-Api-Key": " "}).status_code == 401


class TestBasic:
    def test_a_header_that_decodes_is_accepted(self):
        client = client_for(_spec({"kind": "basic"}))
        payload = base64.b64encode(b"user:secret").decode()
        assert client.get("/payments", headers={"Authorization": f"Basic {payload}"}).status_code == 200

    def test_a_header_that_does_not_decode_is_refused(self):
        client = client_for(_spec({"kind": "basic"}))
        assert client.get("/payments", headers={"Authorization": "Basic not-base64!!"}).status_code == 401

    def test_a_bearer_header_is_refused(self):
        client = client_for(_spec({"kind": "basic"}))
        assert client.get("/payments", headers={"Authorization": "Bearer abc"}).status_code == 401

    def test_a_missing_header_is_refused(self):
        assert client_for(_spec({"kind": "basic"})).get("/payments").status_code == 401


class TestSingleEndpointIsGuarded:
    def test_the_guard_covers_a_single_record_route(self):
        spec = payment_spec({"path": "/payments/{id}", "entity": "payment", "single": True}, auth={"kind": "bearer_static"})
        client: TestClient = client_for(spec)
        assert client.get("/payments/pay-0001").status_code == 401
        assert client.get("/payments/pay-0001", headers={"Authorization": "Bearer x"}).status_code == 200
