# Measure datathor locally

Run the benchmark in a checkout. Keep the Python version and lockfile fixed when comparing changes.

```bash
uv sync --dev --locked
uv run --locked python tools/qa/benchmark.py --repeat 9
```

## Reference run

The [CSV](../site/measurements.csv) records one local run of datathor 0.3.0 on macOS arm64 with Python 3.13.18 and seed 42.
The script warms each case once, collects garbage before each timed call, and checks the complete result after it stops the timer.
The ranges show how much the times varied on this machine.

| Workload | Median, ms | Min to max, ms | Peak, KiB |
|---|---:|---:|---:|
| Generate the minimal dataset | 43.73 | 32.53 to 57.98 | 445.5 |
| Generate the tracker dataset | 42.14 | 39.14 to 48.68 | 1530.8 |
| Generate the monitoring dataset | 19.00 | 17.78 to 22.20 | 797.4 |
| Sync 2,499 of 10,000 tasks | 72.10 | 55.81 to 94.62 | 925.4 |
| Report 1,000 invalid fields | 3.81 | 3.08 to 4.40 | 2297.1 |

Generation starts with a loaded spec. It includes provider setup and embedded records.
The sync uses 25 in-process requests with two filters. Each request scans rows, builds a page, and decodes JSON.
The client compares the result with an independent selection. Validation checks the complete sequence of error paths.

Use `uv run python -m cProfile -s cumulative tools/qa/benchmark.py --repeat 1` to inspect the work on your machine.

Peak memory measures new Python allocations in a separate run with `tracemalloc`.
It excludes existing inputs and native allocations. The timings exclude network latency, process startup, and concurrency.
