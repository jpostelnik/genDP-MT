#!/bin/bash
# PairHMM baseline, first attempt flow: build the reference, generate GenDP golden outputs, simulate (superseded by run_phmm_sim.sh after the reference was stopped).
set -x
W=/mnt/r/code/570; G=$W/GenDP/gendp; D=$W/GenDP/gendp-datasets; O=$W/eval/gendp_baseline
export ASAN_OPTIONS=max_malloc_fill_size=0:detect_leaks=0
cd $G
t() { echo "### $1: $(date +%H:%M:%S)"; }
t "PairHMM start"
make -C kernel/PairHMM > $O/phmm_build.log 2>&1
NP=100000
# stderr is unbuffered (one write per line to the slow Windows drive); piping both streams through cat batches the writes
[ -f $D/phmm_large_app_$NP.txt ] || { kernel/PairHMM/pairhmm $D/large.in $NP 2>&1 1>&3 | cat > $D/phmm_large_app_$NP.txt; } 1> >(cat > $D/phmm_large_output_$NP.txt) 3>&1
t "PairHMM reference done"
python3 scripts/phmm_instruction_generator.py
./sim -k 2 -i $D/phmm_large_app_$NP.txt -n $NP -o $O/phmm_${NP}_sim_output.txt -s > $O/phmm_${NP}_sim_result.txt
python3 scripts/phmm_check_correctness.py $D/phmm_large_output_$NP.txt $O/phmm_${NP}_sim_output.txt > $O/phmm_${NP}_correctness.txt
t "PairHMM done"
