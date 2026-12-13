#!/bin/bash
# GenDP's own Chain (its simulator, 64-PE setting) on a cut of its dataset: c_elegans_40x.<TAG>.in with N reads.
# Golden: GenDP's chain_dp_accelerator (-s 4), the variant its simulator reproduces.
set -e
TAG=$1; N=$2
G=/mnt/r/code/570/GenDP/gendp; D=/mnt/r/code/570/GenDP/gendp-datasets; IN=$D/c_elegans_40x.$TAG.in
echo "input $IN: $(grep -c EOR $IN) reads, $(awk '/^EOR/{e=1;next} NF==6{n+=$1} END{print n}' $IN) anchors, md5 $(md5sum < $IN | cut -c1-12)"
export ASAN_OPTIONS=max_malloc_fill_size=0:detect_leaks=0
cd $G/kernel/chain && ./build/bin/chain -i $IN -o $D/chain_output_$TAG.txt -s 4 -n $N 2>&1 | tail -4
cd $G && mkdir -p chain_sim_results
./sim_chain -k 4 -i $IN -n $N -o chain_output_$TAG.txt -s > chain_sim_results/chain_sim_result_$TAG.txt
python3 scripts/chain_check_correctness.py $D/chain_output_$TAG.txt chain_output_$TAG.txt > chain_correctness_$TAG.txt || true
cat chain_correctness_$TAG.txt
python3 scripts/chain_throughput.py chain_sim_results/chain_sim_result_$TAG.txt chain_correctness_$TAG.txt
echo "per read: cells cycles"; grep -E '^(Cells|cycle)' chain_sim_results/chain_sim_result_$TAG.txt | awk '{print $NF}' | paste - -
