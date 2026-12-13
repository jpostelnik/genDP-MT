#!/usr/bin/env bash
# All system-level RTL test commands from run_all.sh, with separate coverage per build.
# Other simulators (Icarus, leaf C++ benches) and software-only tests are not instrumented.
set -euo pipefail
cd "$(dirname "$0")/../.."

PYTHON="${PYTHON:-python3}"
BUILD_JOBS="${BUILD_JOBS:-2}"
SCOPE="${1:-all}"
case "$SCOPE" in 4|16|params|all) ;; *) echo "Usage: bash coverage/scripts/run_full_coverage.sh [4|16|params|all]" >&2; exit 2 ;; esac

# Require a new output directory per invocation, so old sample files cannot inflate coverage.
COVERAGE_ROOT="${COVERAGE_ROOT:-build/coverage/full-$(date +%Y%m%d-%H%M%S)-$$}"
mkdir -p "$COVERAGE_ROOT"
COVERAGE_ROOT="$(cd "$COVERAGE_ROOT" && pwd)"
if find "$COVERAGE_ROOT" -name '*.dat' -print -quit | grep -q .; then
  echo "ERROR: Coverage .dat files already exist in $COVERAGE_ROOT" >&2
  exit 2
fi
export GMT_COVERAGE=1 GMT_COV_ROOT="$COVERAGE_ROOT" GMT_CTX=2 BUILD_JOBS PYTHON
unset GMT_COV_DIR GMT_VAR GMT_DEFS GMT_SIMARGS GMT_COV_CATEGORY || true
printf 'RTL coverage scope: %s\nResults directory: %s\n' "$SCOPE" "$COVERAGE_ROOT"
command -v verilator_coverage >/dev/null || { echo 'verilator_coverage not found' >&2; exit 1; }

run_test() {
  local category="$1"; shift
  local logfile="$COVERAGE_ROOT/logs/${category}.log"
  mkdir -p "$COVERAGE_ROOT/logs"
  echo
  printf '=== %s ===\n' "$category"
  printf '+ %q ' "$PYTHON" "$@"
  echo
  # tee preserves both the log and live output; pipefail preserves test failures.
  GMT_COV_CATEGORY="$category" "$PYTHON" "$@" 2>&1 | tee "$logfile"
}

if [[ "$SCOPE" == 4 || "$SCOPE" == all ]]; then
  run_test rtl_4             sw/test_rtl.py --pe 4
  run_test trace_4           sw/test_trace.py --pe 4
  run_test random_4          sw/test_random.py --pe 4 --n 1000
  GMT_SIMARGS='+verilator+rand+reset+2 +verilator+seed+11' \
    run_test random_init_4   sw/test_random.py --pe 4 --n 100
  GMT_SIMARGS='+verilator+rand+reset+2 +verilator+seed+12' \
    run_test rtl_init_4      sw/test_rtl.py --pe 4
  run_test host_4            sw/test_host.py 4
  run_test boundaries_4      sw/test_misc.py 4
  run_test directed_4        sw/test_directed.py --pe 4
  run_test multithreading_4  sw/test_mt.py --pe 4 --n 30
  run_test kernel_pairs_4    sw/test_mt.py --pe 4 --pairs --thrash
  run_test switch_every_4    sw/test_mt.py --pe 4 --boundary --bstep 1
  run_test prefetch_4        sw/test_perf.py --pe 4
fi

if [[ "$SCOPE" == 16 || "$SCOPE" == all ]]; then
  run_test rtl_16            sw/test_rtl.py --pe 16 --part nus,pol,bsw,ph,chain,poa,fault
  run_test directed_16       sw/test_directed.py --pe 16
  run_test trace_16          sw/test_trace.py --pe 16
  run_test random_16         sw/test_random.py --pe 16 --n 200
  run_test multithreading_16 sw/test_mt.py --pe 16 --n 9
  run_test prefetch_16       sw/test_perf.py --pe 16
fi

if [[ "$SCOPE" == params || "$SCOPE" == all ]]; then
  # sw/test_params.py selects 17 elaborated configurations itself via GMT_VAR/DEFS/CTX.
  # sw/rtl_run.py records each in its own configuration folder automatically.
  run_test parameters        sw/test_params.py
fi

echo
printf '=== Generate one report per elaborated RTL configuration ===\n'
"$PYTHON" coverage/scripts/report_full_coverage.py "$COVERAGE_ROOT"
printf '\nDONE: %s\n' "$COVERAGE_ROOT"
