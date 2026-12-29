# Measure performance

Use a [project checkout](Change-datathor.md) and Python 3.11 or newer.
Run the benchmark on an idle machine. Keep the Python version, seed and dependencies fixed when comparing two commits.

```bash
uv sync --dev --locked
uv run --locked python tools/qa/benchmark.py --repeat 9
```

## Read the results

The script warms up each workload before timing it. Compare median times first.
Use the minimum and maximum to see how much the times vary.

- Generation starts with a loaded spec. The script times provider setup and generation of all rows, including embedded rows.
- The invoice sync reads 25 pages in memory. It filters 10,000 records and checks all 2,499 matching invoices in order.
- Validation checks the locations of 1,000 invalid fields.

The script checks results outside the timed section. It measures peak Python allocations in a separate run.
The timings exclude network latency and server startup.

See the [reference run](https://github.com/Warkanlock/datathor/blob/main/docs/benchmarks.md) and
[download the measurements](https://blog.ignaciobrasca.com/datathor/measurements.csv) to compare the workloads.
