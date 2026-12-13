#!/bin/bash
# Multithreading per workload: every program type paired with itself, N_CTX 1 vs 2, L2 latency 200 and 800, 64 PEs.
R=/mnt/r/code/570/eval/run; cd /mnt/r/code/570/eval/mt
$R "MT per workload: diff of eval_mix_lat.py vs design's eval_mix.py (adds latency param + 'self' pairs mode)" "diff /mnt/r/code/570/570_gendb_addition/sw/eval_mix.py eval_mix_lat.py; true"
for lat in 200 800; do for c in 1 2; do
  $R "MT per workload: 11 self-pairs, 64 PEs, N_CTX=$c, L2 latency $lat" "GMT_L2LAT=$lat python3 eval_mix_lat.py '' '' $c self | tee self_ctx${c}_lat${lat}.md" &
done; done; wait
