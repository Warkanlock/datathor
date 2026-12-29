from __future__ import annotations

import argparse
import gc
import json
import platform
import statistics
import sys
import tracemalloc
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING

from fastapi.testclient import TestClient

from datathor.client import PageRequest, walk_rows
from datathor.generate import Dataset, generate
from datathor.server import build_app
from datathor.spec import SpecError, load, loads

if TYPE_CHECKING:
    from collections.abc import Callable

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
SEED = 42
PAGE_SIZE = 100
ROWS = 10_000


def measure(name: str, run: Callable[[], object], repeats: int) -> None:
    """Time warm calls. Trace Python allocations in a separate call."""
    expected = run()
    samples = []
    for _ in range(repeats):
        gc.collect()
        start = perf_counter()
        result = run()
        samples.append((perf_counter() - start) * 1000)
        assert result == expected, name
        del result

    gc.collect()
    tracemalloc.start()
    try:
        result = run()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert result == expected, name
    print(f"{name:<35} {min(samples):>10.2f} {statistics.median(samples):>11.2f} {max(samples):>10.2f} {peak / 1024:>10.1f}")


def measure_sync(repeats: int) -> None:
    """Read every open invoice since the cutoff, in order, through the ASGI app."""
    fields = {"id": "integer", "updated": "iso_date", "status": "string"}
    endpoint = {
        "path": "/invoices",
        "entity": "invoice",
        "filters": {"since": "updated:gte", "status": "status"},
        "pagination": {"style": "offset", "param": "offset", "page_base": 0, "default_size": PAGE_SIZE},
    }
    spec = loads(json.dumps({"name": "sync", "entities": [{"name": "invoice", "fields": fields, "count": ROWS}], "endpoints": [endpoint]}))
    rows = [{"id": i, "updated": f"2024-{i % 12 + 1:02d}-01", "status": "OPEN" if i % 2 else "PAID"} for i in range(ROWS)]
    expected = [row for row in rows if row["updated"] >= "2024-07-01" and row["status"] == "OPEN"]
    with TestClient(build_app(spec, Dataset(seed=SEED, rows={"invoice": rows}))) as client:

        def get(request: PageRequest) -> dict:
            response = client.get(request.url, params={**request.params, "since": "2024-07-01", "status": "OPEN"})
            response.raise_for_status()
            return response.json()

        def sync() -> list[dict]:
            return walk_rows(spec, spec.endpoints[0], get)

        assert sync() == expected
        measure(f"sync {len(expected)} of {ROWS} invoices", sync, repeats)


def measure_validation(repeats: int) -> None:
    fields = {f"bad_{index}": "unknown_kind" for index in range(1000)}
    text = json.dumps({"name": "bulk", "entities": [{"name": "invoice", "fields": fields}]})

    def validate() -> list[tuple[str, str]]:
        try:
            loads(text)
        except SpecError as exc:
            return exc.problems
        raise AssertionError("invalid fields passed validation")

    assert [path for path, _ in validate()] == [f"entities.0.fields.{key}.type" for key in fields]
    measure(f"report {len(fields)} invalid fields", validate, repeats)


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure generation, a filtered sync and error reporting.")
    parser.add_argument("--repeat", type=int, default=9)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be positive")
    print(f"Python {sys.version.split()[0]} on {platform.machine()}, seed {SEED}, {args.repeat} timed calls per case, peak traced separately")
    print(f"{'Workload':<35} {'Min (ms)':>10} {'Median (ms)':>11} {'Max (ms)':>10} {'Peak (KiB)':>10}")
    for path in ("minimal.json", "connectors/ledger.json", "connectors/treasury.json"):
        spec = load(EXAMPLES / path)
        measure(f"generate {spec.name}", lambda spec=spec: generate(spec, seed=SEED), args.repeat)
    measure_sync(args.repeat)
    measure_validation(args.repeat)


if __name__ == "__main__":
    main()
