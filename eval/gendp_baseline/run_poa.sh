#!/bin/bash
# GenDP POA baseline: 100 consensus tasks, through GenDP's POA run scripts (edited to run 2 at a time; see the report, Appendix A.3).
# Attempt 2: poaV2 link needs the ASan runtime (simulator objects are built with -fsanitize=address), same fix setup_gendp.sh uses for bwa-mem.
set -x
# (attempt 1 waited here for PairHMM; it is done)
W=/mnt/r/code/570; G=$W/GenDP/gendp; D=$W/GenDP/gendp-datasets; O=$W/eval/gendp_baseline
export ASAN_OPTIONS=max_malloc_fill_size=0:detect_leaks=0
export GenDP_WORK_DIR=$W/GenDP
cd $G
t() { echo "### $1: $(date +%H:%M:%S)"; }
NPOA=100; NT=2   # was 8: 8 simulators x ~1.25 GB crashed WSL (15 GB) on Nov 12; 2 fits a 4 GB cap
t "POA start"
python3 scripts/poa_generate_script.py scripts/poa_throughput.sh kernel/poaV2/run.sh $NPOA $NT
[ -d $D/poa/input ] && [ -n "$(ls $D/poa/input 2>/dev/null)" ] || python3 scripts/preprocess_poa_datasets.py $D/poa_input.fasta $D/poa
(cd kernel/poaV2 && make -j LIBS="-llpo -fsanitize=address -static-libasan" > $O/poa_build.log 2>&1 && ./run.sh > $O/poa_kernel_log.txt 2>&1)
t "POA reference done"
bash scripts/poa_throughput.sh > $O/poa_throughput.txt 2>&1
t "POA done"
cp -r poa_sim_results poa_correctness $O/ 2>/dev/null
tail -5 $O/poa_throughput.txt
