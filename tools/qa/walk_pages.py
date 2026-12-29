"""Walk every pagination style of a served spec, over a socket."""

from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from datathor.client import PageRequest, walk_pages
from datathor.spec import load

BASE_URL = sys.argv[1]
SPEC = Path(sys.argv[2])
TOKEN = "qa-static-token"
SIZE = 5

spec = load(SPEC)


def get(request: PageRequest):
    """Send one page request to the installed server."""
    url = request.url if request.url.startswith("http") else f"{BASE_URL}{request.url}"
    if request.params:
        url = f"{url}?{urllib.parse.urlencode(request.params)}"
    call = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}"})  # noqa: S310
    with urllib.request.urlopen(call, timeout=5) as response:  # noqa: S310
        return json.loads(response.read())


total = spec.entity(spec.endpoints[0].entity).count
failures = []

for endpoint in spec.endpoints:
    if endpoint.single or endpoint.path_params:
        # A next_route cursor endpoint is reached through a real cursor, never called directly.
        continue

    seen = []
    pages = 0
    for page in walk_pages(spec, endpoint, get, size=SIZE):
        pages = page.number
        seen.extend(row["id"] for row in page.rows)
    unique = set(seen)
    duplicates = len(seen) - len(unique)
    good = duplicates == 0 and len(unique) == total
    if not good:
        failures.append(endpoint.pagination.style.value)
    label = endpoint.pagination.style.value
    print(f"    {'ok  ' if good else 'FAIL'} {label:<13} pages={pages:<3} rows={len(seen):<3} unique={len(unique):<3} dupes={duplicates}")

sys.exit(1 if failures else 0)
