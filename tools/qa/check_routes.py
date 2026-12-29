"""Call every route a spec declares, and prove each one answers."""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SPEC_PATH = Path(sys.argv[1])
BASE_URL = sys.argv[2]
PLACEHOLDER = re.compile(r"\{([^}]+)\}")

spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
base_path = spec.get("base_path", "")
auth = spec.get("auth", {})


def call(path: str, headers: dict[str, str], method: str = "GET") -> int:
    data = b"{}" if method == "POST" else None
    request = urllib.request.Request(f"{BASE_URL}{path}", headers=headers, method=method, data=data)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except OSError:
        return 0


headers: dict[str, str] = {}
token_path = auth.get("token_path")
if token_path:
    request = urllib.request.Request(  # noqa: S310
        f"{BASE_URL}{token_path}",
        data=b'{"grant_type":"client_credentials"}',
        headers={"content-type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
        body = json.loads(response.read())
    field = auth.get("token_field", "access_token")
    headers["Authorization"] = f"{auth.get('scheme', 'Bearer')} {body[field]}"
elif auth.get("kind") not in (None, "none"):
    headers["Authorization"] = "Bearer qa-static-token"

# A collection answers first, so a path parameter can be filled with a real id instead of
# an invented one. An invented id is a legitimate 404 and would prove nothing.
#
# Ids are held per entity, not in one flat map: every entity here names its key `id`, so a
# flat map hands /documents/{id} whichever entity answered last. That produced a 404 that read
# like a broken route.
ids: dict[str, dict[str, str]] = {}
failures: list[str] = []


def collection_rows(endpoint: dict) -> list[dict]:
    items_path = (endpoint.get("envelope") or {}).get("items", "items")
    method = endpoint.get("method", "GET")
    data = b"{}" if method == "POST" else None
    request = urllib.request.Request(f"{BASE_URL}{base_path}{endpoint['path']}", headers=headers, method=method, data=data)  # noqa: S310
    with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
        body = json.loads(response.read())
    node = body
    for part in filter(None, items_path.split(".")):
        node = node.get(part, []) if isinstance(node, dict) else []
    return node if isinstance(node, list) else []


for endpoint in spec["endpoints"]:
    path = endpoint["path"]
    if PLACEHOLDER.search(path):
        continue
    method = endpoint.get("method", "GET")
    status = call(base_path + path, headers, method)
    if status != 200:
        failures.append(f"{method} {path} answered {status}")
        continue
    rows = collection_rows(endpoint)
    if rows:
        held = ids.setdefault(endpoint["entity"], {})
        for key, value in rows[0].items():
            if not isinstance(value, (dict, list)):
                held.setdefault(key, str(value))

for endpoint in spec["endpoints"]:
    path = endpoint["path"]
    parameters = PLACEHOLDER.findall(path)
    if not parameters:
        continue
    # A next_route cursor endpoint is reached only through a real cursor, never directly.
    if (endpoint.get("pagination") or {}).get("style") == "next_route":
        continue

    # A sub-collection path names the PARENT, so its id comes from the parent entity.
    from_embed = endpoint.get("from_embed")
    owner = from_embed.split(".", 1)[0] if from_embed else endpoint["entity"]
    known = dict(ids.get(owner, {}))

    # An entity whose collection is embedded, or served only under another name, has no row
    # in `ids`. Read one straight from the dataset through the control plane instead of
    # calling the route a 404 away.
    if not known:
        try:
            with urllib.request.urlopen(f"{BASE_URL}/_datathor/api/records/{owner}?limit=1", timeout=5) as response:  # noqa: S310
                rows = json.loads(response.read()).get("rows") or []
        except OSError:
            rows = []
        if rows:
            known = {key: str(value) for key, value in rows[0].items() if not isinstance(value, (dict, list))}

    filled = path
    unknown = [name for name in parameters if name not in known]
    if unknown:
        failures.append(f"{path} has no known {owner} value for {unknown}")
        continue
    for name in parameters:
        filled = filled.replace("{" + name + "}", known[name])
    status = call(base_path + filled, headers, endpoint.get("method", "GET"))
    if status != 200:
        failures.append(f"{filled} answered {status}")

for failure in failures:
    print(f"    FAIL {failure}")
sys.exit(1 if failures else 0)
