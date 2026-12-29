from __future__ import annotations

import base64
import binascii
import secrets
import threading
from typing import TYPE_CHECKING

from fastapi.responses import JSONResponse

from datathor.spec.models import AuthKind

if TYPE_CHECKING:
    from fastapi import FastAPI, Request

    from datathor.spec.models import Auth

TOKEN_BYTES = 24
BASIC_SCHEME = "Basic"


class TokenRegistry:
    """
    The tokens this server issued.

    A `client_credentials` guard accepts one of these and nothing else, so a test can
    prove that a client runs the handshake instead of sending a token it invented.
    """

    def __init__(self) -> None:
        self._issued: set[str] = set()
        self._lock = threading.Lock()

    def issue(self) -> str:
        token = secrets.token_urlsafe(TOKEN_BYTES)
        with self._lock:
            self._issued.add(token)
        return token

    def knows(self, token: str) -> bool:
        with self._lock:
            return token in self._issued

    def clear(self) -> None:
        with self._lock:
            self._issued.clear()


def token_body(auth: Auth, registry: TokenRegistry) -> dict[str, object]:
    """Include the configured expiry and any refresh token the client expects."""
    body: dict[str, object] = {auth.token_field: registry.issue(), "token_type": auth.scheme, "expires_in": auth.expires_in}
    if auth.refresh_token_field:
        body[auth.refresh_token_field] = registry.issue()
    return body


def mount_token_endpoint(app: FastAPI, auth: Auth, registry: TokenRegistry) -> None:
    """
    Mount the handshake when the spec declares `token_path`.

    The path is not under `base_path`: a vendor serves `/oauth/token` next to its
    versioned API, not inside it. The endpoint carries no guard, because a caller has no
    token before it answers.
    """
    if not auth.token_path:
        return

    async def issue(_: Request) -> JSONResponse:
        return JSONResponse(token_body(auth, registry))

    app.router.add_route(auth.token_path, issue, methods=["POST"], name="datathor_token")


def check_request(auth: Auth, request: Request, registry: TokenRegistry) -> JSONResponse | None:
    """The guard. `None` means the call passes; a response means it is refused."""
    if auth.kind is AuthKind.NONE:
        return None
    if auth.kind is AuthKind.API_KEY:
        return None if _has_api_key(auth, request) else _refuse(auth, f"send the api key in header '{auth.header}' or query parameter '{auth.query_param}'")
    if auth.kind is AuthKind.BASIC:
        return None if _basic_decodes(auth, request) else _refuse(auth, f"header '{auth.header}' must carry '{BASIC_SCHEME} <base64>'")
    token = _scheme_token(auth, request)
    if not token:
        return _refuse(auth, f"header '{auth.header}' must carry '{auth.scheme} <token>'")
    if auth.kind is AuthKind.CLIENT_CREDENTIALS and not registry.knows(token):
        return _refuse(auth, f"the token is not one this server issued; call '{auth.token_path}' first")
    return None


def _refuse(auth: Auth, message: str) -> JSONResponse:
    return JSONResponse({"error": "unauthorized", "message": message}, status_code=auth.unauthorized_status)


def _scheme_token(auth: Auth, request: Request) -> str | None:
    raw = request.headers.get(auth.header, "")
    scheme, _, token = raw.partition(" ")
    if scheme.lower() != auth.scheme.lower():
        return None
    return token.strip() or None


def _has_api_key(auth: Auth, request: Request) -> bool:
    if auth.header and request.headers.get(auth.header, "").strip():
        return True
    return bool(auth.query_param and request.query_params.get(auth.query_param, "").strip())


def _basic_decodes(auth: Auth, request: Request) -> bool:
    raw = request.headers.get(auth.header, "")
    scheme, _, payload = raw.partition(" ")
    if scheme.lower() != BASIC_SCHEME.lower() or not payload.strip():
        return False
    try:
        base64.b64decode(payload.strip(), validate=True).decode()
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return False
    return True
