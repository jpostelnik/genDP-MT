#!/bin/bash
# Multithreading best case: all7fit4 mix (design's eval_mix), N_CTX 1/2/4, L2 latency 200 and 800, 64 PEs.
# Waits for RUN 0062 (PID given as $1) to finish; runs 3 simulations at a time; every run through eval/run.
E=/mnt/r/code/570/eval; R=$E/run
while kill -0 "$1" 2>/dev/null; do sleep 30; done
cd $E/mt
$R "MT best case: diff of eval_mix_lat.py vs the design's sw/eval_mix.py (copy, latency made a parameter)" "diff /mnt/r/code/570/570_gendb_addition/sw/eval_mix.py eval_mix_lat.py; true"
for lat in 200 800; do
  for c in 1 2 4; do
    $R "MT best case: all7fit4 mix, 64 PEs, N_CTX=$c, L2 latency $lat" "GMT_L2LAT=$lat python3 eval_mix_lat.py '' '' $c all7fit4 | tee mix_all7fit4_ctx${c}_lat${lat}.md" &
  done
  wait
done
echo "mt bestcase done $(date '+%F %T')"
