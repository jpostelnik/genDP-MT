#!/bin/bash
# Rerun of run_mt_self.sh with the image-address fix (GMT_SAME_IMG=1): repeated kernels share one image address, so the
# 1-context runs no longer reload the program for the second copy. Same pairs, builds and latencies; outputs self_fix_*.md.
R=/mnt/r/code/570/eval/run; cd /mnt/r/code/570/eval/mt
for lat in 200 800; do for c in 1 2; do
  $R "MT per workload, image-address fix: 11 self-pairs, 64 PEs, N_CTX=$c, L2 latency $lat" "cd /mnt/r/code/570/eval/mt && GMT_SAME_IMG=1 GMT_L2LAT=$lat python3 eval_mix_lat.py '' '' $c self | tee self_fix_ctx${c}_lat${lat}.md" &
done; done; wait
