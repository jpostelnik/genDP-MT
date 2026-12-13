#!/bin/bash
# MT best case #2: pairs of the most memory-stalled kernel (Policy Evaluation), L2 latency 800, 1 vs 2 contexts, 64 PEs.
R=/mnt/r/code/570/eval/run
cd /mnt/r/code/570/eval/mt
for c in 1 2; do
  $R "MT best case 2: Policy-with-Policy pairs (pairs~'policy F16 + policy'), 64 PEs, N_CTX=$c, L2 latency 800" "GMT_L2LAT=800 python3 eval_mix_lat.py '' '' $c 'pairs~policy F16 + policy' | tee pairs_policy_ctx${c}_lat800.md" &
done
wait
