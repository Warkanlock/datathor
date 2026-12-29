# Authenticate a client

Set `auth` once for all data routes. The token endpoint and the control panel accept requests without credentials.
Use test credentials only. The mock checks request formats and keeps a record of tokens it issues.

## Request a token

Start the [starter spec](Install-and-Run.md) on port `9999`. Its `auth` object defines the token endpoint.

```json
{
  "kind": "client_credentials",
  "token_path": "/oauth/token",
  "expires_in": 1800
}
```

In a second terminal, request a token and read two tasks.

```bash
TOKEN=$(curl -fsS localhost:9999/oauth/token \
  -H 'Content-Type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -er '.access_token')

curl -fsS 'localhost:9999/api/v1/tasks?page-size=2' \
  -H "Authorization: Bearer $TOKEN" | jq '.items | length'
```

The second command prints `2`. The server adds `base_path` only to data routes.
Call `POST /oauth/token` directly, even when your data routes start with `/api/v1`.

## Check a rejected token

Send a token that the server never issued. Keep the error body so you can check the reason for the `401`.

```bash
curl -sS 'localhost:9999/api/v1/tasks?page-size=2' \
  -H 'Authorization: Bearer unknown' | jq
```

```json
{
  "error": "unauthorized",
  "message": "the token is not one this server issued; call '/oauth/token' first"
}
```

Request a new token after a restart. Even with the same seed, the new server has an empty token registry.

## Choose a method

| `auth.kind` | What the mock checks | Example with default settings |
|---|---|---|
| `none` | No checks. This is the default. | Omit `auth`. |
| `client_credentials` | The scheme matches and this server issued the token. | `Authorization: Bearer <issued token>` |
| `bearer_static` | The scheme matches and the token has a value. | `Authorization: Bearer demo` |
| `api_key` | The header or configured query parameter has a value. | `Authorization: demo` |
| `basic` | The header uses `Basic` and the payload decodes as base64 text. | `curl -u demo:test` |

The token endpoint accepts a `POST` without checking the client ID, secret or grant type.

### Use a custom API key header

To accept either `X-API-Key: demo` or `?api_key=demo`, replace the spec's `auth` object and restart the server.

```json
{
  "kind": "api_key",
  "header": "X-API-Key",
  "query_param": "api_key",
  "unauthorized_status": 403
}
```

This setup accepts any nonempty key. If both values are missing, the server returns `403`.
Set `header` to `""` to accept only the query parameter.

## Test a token refresh

Use the original starter spec with `client_credentials`. Fetch a token and make one successful request before you add a fault.

```bash
curl -fsS -o /dev/null localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/tasks","status":401,"times":1}'
```

Run the client again and check its request log for this sequence.

| Request | Expected response |
|---|---|
| `GET /api/v1/tasks?page-size=2` with the first token | `401` from the fault. |
| `POST /oauth/token` | `200` with a new token. |
| `GET /api/v1/tasks?page-size=2` with the new token | `200` with the same two tasks. |

The fault applies only once. A retry with the original token also succeeds, so verify the token request and the new header.
[Make the API fail](Make-the-API-Fail.md) explains how to check and clear pending faults.

## Token and request settings

| Key | Default | Purpose |
|---|---|---|
| `token_path` | None | Local path for the token request. Required for `client_credentials`. |
| `token_field` | `"access_token"` | Response key for the token. |
| `refresh_token_field` | None | Response key for an additional refresh token. |
| `expires_in` | `1800` | Advertised token lifetime in seconds. |
| `header` | `"Authorization"` | Request header to check. |
| `scheme` | `"Bearer"` | Scheme for static and issued tokens. |
| `query_param` | None | Query parameter that can supply an API key. |
| `unauthorized_status` | `401` | HTTP status for a failed check, from `400` to `599`. |

Set `refresh_token_field` to `"refresh_token"` if your client reads that key.
The server reports `expires_in` but keeps tokens until the registry clears or the server restarts.
Validation warns about lifetimes below 300 seconds because some clients refresh early.
