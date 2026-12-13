#!/bin/bash
# GenDP baseline on the test machine: BSW (51,200 pairs) then PairHMM (first 100,001 pairs).
# Same steps as GenDP's run-gendp-simulation.sh / scripts/*_throughput.sh, but outputs go to eval/gendp_baseline/.
# Run from anywhere. Log: eval/gendp_baseline/run_bsw_phmm.log
set -x
W=/mnt/r/code/570; G=$W/GenDP/gendp; D=$W/GenDP/gendp-datasets; O=$W/eval/gendp_baseline
export ASAN_OPTIONS=max_malloc_fill_size=0:detect_leaks=0
cd $G
t() { echo "### $1: $(date +%H:%M:%S)"; }

t "BSW start"
[ -f $D/bsw_147_1m_8bit_input_512.txt ] || python3 scripts/preprocess_bsw_datasets.py $D/bsw_147_1m_8bit_input.txt $D/bsw_147_1m_8bit_input_character.txt
[ -f $D/bsw_147_1m_8bit_output.txt ] || (cd kernel/bwa-mem && ./ksw-test -i $D/bsw_147_1m_8bit_input_character.txt -o $D/bsw_147_1m_8bit_output.txt -x -n 2000000)
python3 scripts/bsw_instruction_generator.py
N=51200
./sim -k 1 -i $D/bsw_147_1m_8bit_input_512.txt -o $O/bsw_${N}_sim_output.txt -s -n $N > $O/bsw_${N}_sim_result.txt
python3 scripts/bsw_check_correctness.py $O/bsw_${N}_sim_output.txt $D/bsw_147_1m_8bit_output.txt > $O/bsw_${N}_correctness.txt
t "BSW done"

t "PairHMM start"
make -C kernel/PairHMM > $O/phmm_build.log 2>&1
NP=100000
[ -f $D/phmm_large_app_$NP.txt ] || kernel/PairHMM/pairhmm $D/large.in $NP > $D/phmm_large_output_$NP.txt 2> $D/phmm_large_app_$NP.txt
t "PairHMM reference done"
python3 scripts/phmm_instruction_generator.py
./sim -k 2 -i $D/phmm_large_app_$NP.txt -n $NP -o $O/phmm_${NP}_sim_output.txt -s > $O/phmm_${NP}_sim_result.txt
python3 scripts/phmm_check_correctness.py $D/phmm_large_output_$NP.txt $O/phmm_${NP}_sim_output.txt > $O/phmm_${NP}_correctness.txt
t "PairHMM done"
