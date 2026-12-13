#!/bin/bash
# POA summary from GenDP's own POA outputs (run from GenDP/gendp after run_poa.sh).
# Counts records per input (lines starting '>'), simulated alignments ('cycle' lines), non-empty correctness files.
tot=0; sim=0
for i in $(seq 1 100); do
  r=$(grep -c '^>' ../gendp-datasets/poa/input/input_$i); s=$(grep -c '^cycle' poa_sim_results/sim_result_$i.txt)
  tot=$((tot+r)); sim=$((sim+s)); [ $s -ne $((r-1)) ] && echo "task $i: records $r simulated $s (not records-1)"
done
echo "tasks 100, alignments (records) $tot, simulated $sim, skipped $((tot-sim)) (poa.cpp:285 loops i < poa_input_index, so the last record of each task never runs)"
echo "non-empty correctness files: $(find poa_correctness -type f -size +0 | wc -l)"
awk '/^cycle/{c+=$2} /^len_y/{cells+=$2*$4; n++} END{printf "simulated alignments %d  cells %d  cycles %d  cells/cycle (one 4-PE array) %.3f  cells/cycle/PE %.3f\n", n, cells, c, cells/c, cells/c/4}' poa_sim_results/sim_result_*.txt
