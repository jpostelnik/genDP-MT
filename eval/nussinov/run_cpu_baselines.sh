#!/bin/bash
# Nussinov CPU baselines on the test machine (Ryzen 9 5900XT, 16 cores / 32 threads).
# Run with nothing else heavy running (rerun_all.sh runs everything one at a time).
#  1. single thread (AdaptiveGenDP cpu_baseline.c, unchanged)
#  2. one fold split across threads (OpenMP over cells of the same span)
#  3. batch: 16 independent folds at once, one per physical core (throughput, like GenDP's batching)
cd /mnt/r/code/570/eval/nussinov
echo "start $(date +%H:%M:%S)"
echo "# n  N(0,n-1)  seconds  Gops/s"
for n in 64 128 256 512 1024 2048; do
  echo "single   $(./cpu_baseline seqs/rand_$n.txt 3 5)"
  for t in 16 32; do echo "omp$t    $(OMP_NUM_THREADS=$t ./cpu_baseline_omp seqs/rand_$n.txt 3 5)"; done
  # batch: 16 copies at once, each pinned to its own physical core (even logical CPUs 0,2,..,30: lscpu -e shows CPUs 2k and 2k+1 share core k)
  for c in $(seq 0 2 30); do taskset -c $c ./cpu_baseline seqs/rand_$n.txt 3 5 > batch_$c.tmp & done; wait
  awk -v n=$n '{s+=$4} END {printf "batch16  %d  -  -  %.3f (sum of 16 cores)\n", n, s}' batch_*.tmp; rm -f batch_*.tmp
done
echo "end $(date +%H:%M:%S)"
