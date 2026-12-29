# Measure datathor locally

Run the benchmark in a checkout. Keep the Python version and lockfile fixed when comparing changes.

```bash
uv sync --dev --locked
uv run --locked python tools/qa/benchmark.py --repeat 9
```

## Reference run

The [CSV](../site/measurements.csv) records one local run of datathor 0.2.0 on macOS arm64 with Python 3.13.18 and seed 42.
The script warms each case once, collects garbage before each timed call, and checks the complete result after it stops the timer.
Treat the ranges as examples of local variation. They are not service targets.

| Workload | Median, ms | Min to max, ms | Peak, KiB |
|---|---:|---:|---:|
| Generate the minimal dataset | 13.64 | 11.71 to 19.93 | 501.6 |
| Generate the ledger | 96.08 | 71.28 to 115.51 | 2918.8 |
| Generate the treasury | 76.34 | 60.27 to 94.67 | 2426.8 |
| Sync 2,499 of 10,000 invoices | 87.95 | 73.38 to 136.49 | 922.7 |
| Report 1,000 invalid fields | 6.30 | 4.99 to 9.80 | 2297.1 |

Generation starts with a loaded spec. It includes provider setup and embedded records.
The sync uses 25 in-process requests with two filters. Each request scans rows, builds a page, and decodes JSON.
The client compares the result with an independent selection. Validation checks the complete sequence of error paths.

A separate profile showed time in field generation, provider setup, and repeated filter scans.
Use `uv run python -m cProfile -s cumulative tools/qa/benchmark.py --repeat 1` to inspect the work on your machine.

Peak memory measures new Python allocations in a separate run with `tracemalloc`.
It excludes existing inputs and native allocations. The timings exclude network latency, process startup, and concurrency.
