# RTL Coverage

Scripts for collecting Verilator line coverage over the system-level regression, and for finding
RTL that no test executes.

## Structure

- `scripts/run_full_coverage.sh` runs the system tests from `run_all.sh` on coverage builds.
- `scripts/report_full_coverage.py` makes one report per build, then one per hardware configuration.
- `scripts/report_coverage.py` merges and annotates one build.
- `results/coverage_summary.csv` holds the numbers from the last recorded run.

## Running

From the repository root:

```bash
PYTHON=python3 bash coverage/scripts/run_full_coverage.sh 4
```

Replace `4` with `16`, `params`, or `all`. `BUILD_JOBS=2` lowers compile parallelism on machines
short of memory. Output goes to a new `build/coverage/full-<time>/` folder per run, so old samples
cannot inflate the numbers.

Verilator cannot build in a directory whose path contains a space (a GNU Make limitation), so keep
the repository at a path without spaces.

## Reading the results

- **Merged rows** (`pe4c2 (merged)`) are the numbers to quote. The random-program and RTL-vs-ISS
  tests run only on trace builds (`pe4c2tcov`), which are the same hardware as `pe4c2cov` plus
  GMT_TRACE print code, so the two are merged. Builds with different parameters are never merged.
- **`uncovered.txt`** in each report lists every source line with code that never ran:
  `never` means nothing on the line ran, `partly` means some of it did.
- **Annotated sources**: a line starting with `%` never ran, `~` partly ran. The count is the
  number of times the line executed.
- Percentages count a point as covered after one execution.

## Scope

Line coverage of the Verilator system builds only. The Icarus ALU and leaf benches, the L1 ordering
bench, and the FP16 bench are not instrumented, so code they exercise may still show as uncovered.
The parameter sweep includes a 64-PE build, which needs substantial memory.
