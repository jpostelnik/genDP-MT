#!/bin/bash
# CPU baselines on real Rfam sequences.
cd /mnt/r/code/570/eval/nussinov
echo "start $(date +%H:%M:%S)"
for f in seqs/rfam_*.txt; do
  echo "single   $f $(./cpu_baseline $f 3 20)"
  echo "omp16    $f $(OMP_NUM_THREADS=16 ./cpu_baseline_omp $f 3 20)"
  for c in $(seq 0 2 30); do taskset -c $c ./cpu_baseline $f 3 20 > batch_$c.tmp & done; wait
  awk -v f=$f '{s+=$4} END {printf "batch16  %s  %.3f Gops/s (sum of 16 cores)\n", f, s}' batch_*.tmp; rm -f batch_*.tmp
done
echo "end $(date +%H:%M:%S)"
