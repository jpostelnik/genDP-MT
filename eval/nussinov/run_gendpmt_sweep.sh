#!/bin/sh
# Waits for design_core_tests.sh to finish (they share the design's build dirs), then runs the RTL Nussinov sweep.
while ! grep -q "all done" /mnt/r/code/570/eval/design_core_tests.log; do sleep 30; done
echo "start $(date +%H:%M:%S)"
nice -n 5 python3 /mnt/r/code/570/eval/nussinov/gendpmt_rtl_sweep.py
echo "end $(date +%H:%M:%S)"
