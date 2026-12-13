#!/usr/bin/env bash
# Reruns every validation model behind spec/spec.md. Run from anywhere.
# Exits non-zero if a pass/fail check fails. Override the interpreter with PYTHON=/path/to/python.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

# The models need NumPy, and plain python3 may not have it.
PY=""
for c in "${PYTHON:-}" python3.11 python3; do
    if [ -n "$c" ] && command -v "$c" >/dev/null 2>&1 && "$c" -c 'import numpy' 2>/dev/null; then
        PY="$c"
        break
    fi
done
if [ -z "$PY" ]; then
    echo "error: no Python with NumPy found; set PYTHON=/path/to/python" >&2
    exit 2
fi
echo "using $("$PY" --version) at $(command -v "$PY")"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
FAIL=0

# Runs a check, shows its output, and fails if any regex in $2 is absent from that output.
check() {
    local name="$1" want="$2"
    shift 2
    echo
    echo "=== $name ==="
    "$@" 2>&1 | tee "$TMP/out"
    if ! "$PY" -c 'import re,sys; t=open(sys.argv[1]).read(); sys.exit(0 if all(re.search(p,t) for p in sys.argv[2:]) else 1)' "$TMP/out" $want; then
        echo "FAILED: $name"
        FAIL=1
    fi
}

check "Mapping model and recurrence agreement" 'mapped_mismatch=0' \
    "$PY" -I nussinov_strip.py
check "Spec listings executed literally" 'cases=400.failures=0 all.pass bit-identical.across.N_PE:.True' \
    "$PY" -I spec_iss.py
check "I32 and F16 Nussinov variants" 'cases.300.mismatches.0 cases.120.mismatches.0' \
    "$PY" -I nuss_variants.py
check "Scheduler liveness, with negative controls" 'all.rules.on.*deadlocking_mixes=0.starvation=False fills.need.the.array.*deadlocking_mixes=51 no.delivery.*starvation=True quantum.before.*starvation=True' \
    "$PY" -I sched_live.py
check "L1 ordering, with negative controls" 'all.rules.on.*stale=0 no.read-after-write.*stale=[1-9] no.no-install.*stale=[1-9] merge.after.store.*stale=[1-9]' \
    "$PY" -I l1_ordering.py
check "Conformance vectors and column store layout" 'closed.form.ok:.True' \
    "$PY" -I vectors.py
check "Policy Evaluation vectors and sweep cost" 'spec-order.sweeps.101' \
    "$PY" -I pe_vectors.py
check "Structural checks on spec.md" 'ISSUES.0' \
    "$PY" -I validate_spec.py ../spec.md

echo
echo "=== Precision and stopping error (measurements, no pass/fail) ==="
"$PY" -I floors_spec.py
"$PY" -I floors.py 2>/dev/null

echo
echo "=== Nussinov cycle model: n N_PE LINK_DEPTH T_TAIL strip_gap ==="
cc -O2 -o "$TMP/nuss_timing" nuss_timing.c
for n in 64 128 256 510 1022; do "$TMP/nuss_timing" "$n" 16 20 16 256; done
for p in 4 8 32 64; do "$TMP/nuss_timing" 510 "$p" 20 16 256; done
for d in 2 4 8 12 14 16 18 20; do "$TMP/nuss_timing" 512 16 "$d" 16 256; done

echo
echo "=== Nussinov through L1: n N_PE LINK_DEPTH T_TAIL strip_gap L2_latency HS_PF_LINES HS_QUEUE ==="
cc -O2 -o "$TMP/nuss_cache" nuss_cache.c
for pf in 0 4 8 16 32; do "$TMP/nuss_cache" 510 16 20 16 256 200 "$pf" 8; done
for l in 100 200 400 800; do "$TMP/nuss_cache" 510 16 20 16 256 "$l" 32 8; done
for q in 1 2 4 8; do "$TMP/nuss_cache" 510 16 20 16 256 200 16 "$q"; done
"$TMP/nuss_cache" 1022 16 20 16 256 200 32 8

echo
echo "=== L1 bank conflicts and context interference ==="
"$PY" -I l1_contention.py

echo
if [ "$FAIL" -ne 0 ]; then
    echo "RESULT: FAILED"
    exit 1
fi
echo "RESULT: all pass/fail checks passed"
