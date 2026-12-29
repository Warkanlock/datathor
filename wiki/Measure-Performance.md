# Measure performance

Use a [project checkout](Change-datathor.md) and Python 3.11 or newer.
Run the benchmark on an idle machine. Keep the Python version, seed and dependencies fixed when comparing two commits.

```bash
uv sync --dev --locked
uv run --locked python tools/qa/benchmark.py --repeat 9
```

## Read the results

The script warms up each workload before the timed runs. Compare the median first. The range shows how much the times varied.

- Generation starts with a loaded spec. It includes provider setup and the creation of embedded rows.
- The invoice sync reads 25 pages in memory. It filters 10,000 records and checks all 2,499 matching invoices in order.
- Validation checks the locations of 1,000 invalid fields.

The script checks results outside the timed section. It measures peak Python allocations in a separate run.
The timings exclude network latency and server startup.

See the [reference run](https://github.com/Warkanlock/datathor/blob/main/docs/benchmarks.md) and
[download the measurements](https://blog.ignaciobrasca.com/datathor/measurements.csv) to compare the workloads.
