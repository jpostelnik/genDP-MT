#!/bin/bash
# CPU Nussinov baselines on the Rfam RNAs with 16-bit scores (cpu_baseline_i16.c), 1 core, 16 cores (one RNA per core) and all
# 32 hardware threads (16 cores x 2 SMT). Answers (2nd column) must equal the 32-bit run's (cpu_rfam.txt).
cd /mnt/r/code/570/eval/nussinov
for f in seqs/rfam_*.txt; do
  echo "single16b  $f $(./cpu_baseline_i16 $f 3 20)"
  for c in $(seq 0 2 30); do taskset -c $c ./cpu_baseline_i16 $f 3 20 > b_$c.tmp & done; wait
  awk -v f=$f '{s+=$4} END {printf "batch16_16b  %s  %.3f Gops/s (sum of 16 cores)\n", f, s}' b_*.tmp; rm -f b_*.tmp
  for c in $(seq 0 31); do taskset -c $c ./cpu_baseline_i16 $f 3 20 > b_$c.tmp & done; wait
  awk -v f=$f '{s+=$4} END {printf "batch32_16b  %s  %.3f Gops/s (sum of 32 hardware threads)\n", f, s}' b_*.tmp; rm -f b_*.tmp
done
