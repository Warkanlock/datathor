# Authenticate a client

Use test credentials only. The mock checks the request format and, for `client_credentials`,
whether the running server issued the token. The control panel and token endpoint require no credentials.

## Get a token

Start the [starter spec](Install-and-Run.md) on port 9999.
Its `auth` object has these settings.

```json
{
  "kind": "client_credentials",
  "token_path": "/oauth/token",
  "expires_in": 1800
}
```

Run both requests in a second terminal.

```bash
TOKEN=$(curl -fsS localhost:9999/oauth/token \
  -H 'Content-Type: application/json' -d '{"grant_type":"client_credentials"}' \
  | jq -er '.access_token')

curl -fsS 'localhost:9999/api/v1/invoices?page-size=2' \
  -H "Authorization: Bearer $TOKEN" | jq '.items | length'
```

The second command prints `2`. A missing token or a token from a previous run gives `401`.
Use `token_path` exactly as written. The server adds `base_path` only to data routes.

## Choose a guard

| `auth.kind` | What the mock checks |
|---|---|
| `none` | All requests pass. This is the default. |
| `client_credentials` | The scheme matches and the running server issued the token. |
| `bearer_static` | The scheme matches and the token has a value. |
| `api_key` | The header or configured query parameter has a nonempty value. |
| `basic` | The header uses `Basic` and the payload decodes as base64 text. |

The mock accepts a `POST` to the token endpoint without checking the client ID, secret, or grant type.
Use it to test how your client obtains and sends a token.

## Configure the response

| Key | Purpose |
|---|---|
| `token_path` | Absolute path for the token request. Required for `client_credentials`. |
| `token_field` | Response key for the token. Defaults to `access_token`. |
| `refresh_token_field` | Include a second token under this key. Omit the key to leave it out. |
| `expires_in` | Advertised token lifetime in seconds. Defaults to `1800`. |
| `header` | Request header to check. Defaults to `Authorization`. |
| `scheme` | Token scheme. Defaults to `Bearer`. |
| `query_param` | Query parameter that can supply an API key. |
| `unauthorized_status` | Response status for a failed check. Defaults to `401`. |

For example, the following `auth` object adds a refresh token.

```json
{
  "kind": "client_credentials",
  "token_path": "/oauth/token",
  "refresh_token_field": "refresh_token"
}
```

## Exercise a refresh

The mock reports `expires_in` but keeps issued tokens in memory until the registry clears or the server restarts.
Validation warns about lifetimes below 300 seconds because clients may refresh early.

To test a client that refreshes on a `401`, add a fault after the first successful call.

```bash
curl -fsS localhost:9999/_datathor/api/faults \
  -H 'Content-Type: application/json' \
  -d '{"path":"/invoices","status":401,"times":1}'
```

Run the client again. Check that it requests a fresh token and retries the same invoice request.
The fault lasts for one request. A successful retry alone cannot prove that the client obtained a new token.
Check the token requests in the client test as well.
