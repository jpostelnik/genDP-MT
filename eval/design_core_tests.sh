#!/bin/sh
# Core checks from the design's run_all.sh, run one by one (no set -e) so one failure doesn't hide the rest.
# Skipped: lint (Verilator 5.032 warns), yosys (0.52 rejects file-scope import), icarus ALU bench (Icarus 12 lacks `break`).
cd /mnt/r/code/570/570_gendb_addition
r() { echo; echo "=== $* ($(date +%H:%M:%S))"; "$@"; echo "--- exit $?"; }
r python3 sw/test_iss.py
r python3 sw/test_rtl.py --pe 4
r python3 sw/test_trace.py --pe 4
r python3 sw/test_perf.py --pe 4
r python3 sw/test_rtl.py --pe 16 --part nus,pol,bsw,ph,chain,poa
r python3 sw/test_mt.py --pe 4 --n 30
echo "all done $(date +%H:%M:%S)"
