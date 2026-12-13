#!/bin/bash
# Waits for the ablation runs to finish, then reruns the MT-off rows of RUN 0058 with GMT_CTX=1 (RUN 0062).
while pgrep -f "gendpmt_ablation.py|gendpmt_ablation_1row.py" >/dev/null; do sleep 60; done
cd /mnt/r/code/570/eval/nussinov
../run "Redo of RUN 0058's 'MT off' rows: GMT_CTX=1 so the kernel's SPM_SIZE matches the 1-context build (RUN 0058 passed 256 on a 512-word window); baseline rerun alongside" 'GMT_ONLY="MT off (I16, 1 ctx)" python3 gendpmt_ablation.py | tee gendpmt_ablation_mtfix.md'
