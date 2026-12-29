# Measure performance

Measure generation, a filtered task sync and spec validation. The benchmark reports elapsed time and peak Python memory use separately.

## Run the benchmark

Use a [project checkout](Change-datathor.md) and Python 3.11 or newer. Run the benchmark on an idle machine.

```bash
uv sync --dev --locked
uv run --locked python tools/qa/benchmark.py --repeat 9
```

The script uses seed `42`. It warms up each case before timing nine calls, then measures peak Python allocations in a separate call.
Use `--repeat 1` for a quick check that the workloads run.

## What the script measures

| Workload | Timed work |
|---|---|
| Generation | Set up providers and generate all rows, including embedded rows, from a loaded spec. |
| Task sync | Filter 10,000 tasks by date and status. Read 2,499 matching tasks across 25 pages in memory. |
| Validation | Report the paths and messages for 1,000 invalid fields. |

The script runs generation for the minimal, tracker and monitoring specs. Each timed call excludes result checks, network latency and server startup.

## Compare two runs

Keep the Python version, package versions and machine fixed. Save the first result before you change the code.

```bash
uv run --locked python tools/qa/benchmark.py --repeat 9 | tee before.txt
```

After the change, repeat the command with `after.txt` and compare the same workload in both files.

| Column | How to read it |
|---|---|
| `Median (ms)` | Compare the middle elapsed time for each workload. |
| `Min (ms)` and `Max (ms)` | Check how much the times vary. Repeat the run if the spread obscures the difference. |
| `Peak (KiB)` | Compare peak traced Python allocations. This value excludes memory outside the Python allocation tracker. |

See the [reference run](https://github.com/Warkanlock/datathor/blob/main/docs/benchmarks.md) and
[download the measurements](https://blog.ignaciobrasca.com/datathor/measurements.csv) to compare the workloads.
