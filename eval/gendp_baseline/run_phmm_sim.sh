#!/bin/bash
# Continues run_phmm.sh. The reference (kernel/PairHMM/pairhmm) always processes ALL of large.in
# (1,231 testcases = 1,420,266 pairs; its "100000" argument counts testcases, so it never triggers),
# but GenDP's sim only simulates pairs 0..100000 (-n 100000, loop is i <= n). Writing all 1.42M pairs
# through the R: drive was going to take ~6.5 h, so the reference was stopped after ~450k pairs
# and both files are cut to the first 100,001 pairs here. Each pair is independent, so this is
# the same data the full run would give for those pairs.
set -x
W=/mnt/r/code/570; G=$W/GenDP/gendp; D=$W/GenDP/gendp-datasets; O=$W/eval/gendp_baseline
export ASAN_OPTIONS=max_malloc_fill_size=0:detect_leaks=0
NP=100000; K=$((NP+1))
t() { echo "### $1: $(date +%H:%M:%S)"; }
t "PairHMM cut start"
# app file: every pair starts with a line beginning '>'; keep lines before the (K+1)-th '>'
awk -v k=$K '/^>/{n++; if(n>k) exit} {print}' $D/phmm_large_app_$NP.txt > $D/phmm_large_app_${NP}_cut.txt
head -n $K $D/phmm_large_output_$NP.txt > $D/phmm_large_output_${NP}_cut.txt
echo "pairs in cut app file: $(grep -c '^>' $D/phmm_large_app_${NP}_cut.txt)  lines in cut output: $(wc -l < $D/phmm_large_output_${NP}_cut.txt)"
cd $G
python3 scripts/phmm_instruction_generator.py
t "PairHMM sim start"
./sim -k 2 -i $D/phmm_large_app_${NP}_cut.txt -n $NP -o $O/phmm_${NP}_sim_output.txt -s > $O/phmm_${NP}_sim_result.txt
t "PairHMM sim end"
python3 scripts/phmm_check_correctness.py $D/phmm_large_output_${NP}_cut.txt $O/phmm_${NP}_sim_output.txt > $O/phmm_${NP}_correctness.txt
echo "sim output lines: $(wc -l < $O/phmm_${NP}_sim_output.txt)  mismatching lines: $(wc -l < $O/phmm_${NP}_correctness.txt)"
t "PairHMM done"
