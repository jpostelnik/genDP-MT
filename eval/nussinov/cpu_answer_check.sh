#!/bin/bash
# CPU baselines' answers N(0,n-1) vs the Python reference (golden.py ref_bifurcation, L=3). Run from eval/nussinov.
for f in seqs/rand_64.txt seqs/rand_128.txt seqs/rand_256.txt seqs/rfam_*.txt; do
  n=$(tr -d '\n' < $f | wc -c)
  if [ $n -le 400 ]; then ref=$(python3 -c "import sys; sys.path.insert(0,'.'); import model; s=open('$f').read().strip(); print(model.ref_bifurcation(s,3)[0][len(s)-1])"); else ref="not run (n>400, slow)"; fi
  echo "$f  python_ref=$ref  cpu(n N seconds Gops)=$(./cpu_baseline $f 3 1)  omp=$(./cpu_baseline_omp $f 3 1)"
done
