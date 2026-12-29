from __future__ import annotations

import json

from fastapi.testclient import TestClient

from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import loads

SPEC = {
    "datathor": "1",
    "name": "t",
    "base_path": "/v1",
    "auth": {"kind": "client_credentials", "token_path": "/oauth/token", "expires_in": 1800},
    "entities": [{"name": "a", "id_field": "id", "count": 3, "fields": {"id": "string"}}],
    "endpoints": [{"path": "/a", "entity": "a", "envelope": {"items": "items"}, "pagination": {"style": "none"}}],
}


def _client(**auth_overrides) -> TestClient:
    body = json.loads(json.dumps(SPEC))
    body["auth"].update(auth_overrides)
    spec = loads(json.dumps(body))
    return TestClient(build_app(spec, generate(spec, seed=1)))


def test_no_refresh_token_by_default():
    body = _client().post("/oauth/token", json={}).json()
    assert set(body) == {"access_token", "token_type", "expires_in"}


def test_a_declared_refresh_token_field_is_answered():
    body = _client(refresh_token_field="refresh_token").post("/oauth/token", json={}).json()
    assert body["refresh_token"]
    assert body["refresh_token"] != body["access_token"]
    assert body["expires_in"] == 1800


def test_a_custom_refresh_token_key_is_honoured():
    body = _client(refresh_token_field="renewal").post("/oauth/token", json={}).json()
    assert "renewal" in body
    assert "refresh_token" not in body


def test_every_handshake_answers_a_fresh_pair():
    client = _client(refresh_token_field="refresh_token")
    first = client.post("/oauth/token", json={}).json()
    second = client.post("/oauth/token", json={}).json()
    assert first["access_token"] != second["access_token"]
    assert first["refresh_token"] != second["refresh_token"]


def test_a_refresh_token_is_accepted_as_an_access_token():
    # A client that swaps a refresh token for an access token sends whatever the server
    # last issued. Both come from the same registry, so a second cycle keeps working.
    client = _client(refresh_token_field="refresh_token")
    issued = client.post("/oauth/token", json={}).json()
    assert client.get("/v1/a", headers={"Authorization": f"Bearer {issued['refresh_token']}"}).status_code == 200
