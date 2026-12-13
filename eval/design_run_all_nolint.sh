#!/bin/sh
# Full regression. Needs Verilator, Icarus, Yosys, Python 3.11 with NumPy.
# PYTHON=/path/to/python ./run_all.sh [quick]
set -e
cd /mnt/r/code/570/570_gendb_addition
PY=${PYTHON:-/opt/homebrew/bin/python3.11}
QUICK=$1
step() { echo; echo "=== $1"; }
# Last n lines of a command's output. "cmd | tail" would lose the exit status, even under set -e.
tailed() {
  n=$1; shift
  "$@" > build/step.log 2>&1 || { cat build/step.log; echo "FAILED: $*"; exit 1; }
  tail -n "$n" build/step.log
}
mkdir -p build



step "icarus: leaf modules, 4-state"
iverilog -g2012 -o build/leaf.vvp rtl/gmt_pkg.sv rtl/gmt_f16_add.sv rtl/gmt_f16_mul.sv rtl/gmt_mul.sv tb/icarus/tb_leaf.sv 2>/dev/null
tailed 1 vvp build/leaf.vvp

step "icarus: ALU, multiplier, FP16 flags, 4-state, against the ISS and exact arithmetic"
V=20000; [ -n "$QUICK" ] && V=4000
(cd sw && $PY gen_alu_vectors.py $V) > build/alu_vectors.txt
iverilog -g2012 -o build/alu.vvp rtl/gmt_pkg.sv rtl/gmt_f16_add.sv rtl/gmt_f16_mul.sv rtl/gmt_mul.sv rtl/gmt_alu.sv tb/icarus/tb_alu.sv 2>/dev/null
tailed 2 vvp build/alu.vvp

step "FIFO leaf bench against shadow queues"
tailed 1 tb/leaf/run.sh 2000000

step "FP16 units vs native binary16 and NumPy"
N=100000000; [ -n "$QUICK" ] && N=5000000
(cd tb/f16 && verilator --cc --exe --build -j 8 -O3 --Mdir ../../build/f16 -Wno-fatal -Wno-WIDTH --top-module f16_wrap \
  ../../rtl/gmt_f16_add.sv ../../rtl/gmt_f16_mul.sv f16_wrap.sv tb_f16.cpp -CFLAGS -O2 >/dev/null 2>&1)
build/f16/Vf16_wrap $N build/f16.bin
$PY sw/check_f16_oracle.py build/f16.bin

step "ISS vs golden, all six kernels, with race detection"
tailed 7 $PY sw/test_iss.py

step "L1 ordering, with negative controls"
tb/l1/run.sh 300000

step "RTL kernels and faults, 4 PEs"
$PY sw/test_rtl.py --pe 4
step "RTL vs ISS: reference programs, 4 PEs"
tailed 1 $PY sw/test_trace.py --pe 4
step "RTL vs ISS: random programs, 4 PEs"
R=1000; [ -n "$QUICK" ] && R=200
tailed 1 $PY sw/test_random.py --pe 4 --n $R
step "Random initial state: nothing depends on an unreset register"
GMT_SIMARGS='+verilator+rand+reset+2 +verilator+seed+11' tailed 1 $PY sw/test_random.py --pe 4 --n 100
GMT_SIMARGS='+verilator+rand+reset+2 +verilator+seed+12' tailed 1 $PY sw/test_rtl.py --pe 4
step "Host interface and error paths, 4 PEs"
tailed 1 $PY sw/test_host.py 4
step "Boundary checks, 4 PEs"
tailed 1 $PY sw/test_misc.py 4
step "Multithreading, 4 PEs"
tailed 1 $PY sw/test_mt.py --pe 4 --n 30
step "Every pair of kernels against solo runs, QUANTUM = 1 beside a thrashing competitor, 4 PEs"
tailed 1 $PY sw/test_mt.py --pe 4 --pairs --thrash
step "Switch at every bundle boundary, 4 PEs"
B=1; [ -n "$QUICK" ] && B=17
tailed 4 $PY sw/test_mt.py --pe 4 --boundary --bstep $B
step "HS prefetch guard, 4 PEs"
$PY sw/test_perf.py --pe 4
if [ -z "$QUICK" ]; then
  step "RTL kernels, 16 PEs"
  $PY sw/test_rtl.py --pe 16 --part nus,pol,bsw,ph,chain,poa
  step "RTL vs ISS, 16 PEs"
  tailed 1 $PY sw/test_trace.py --pe 16
  tailed 1 $PY sw/test_random.py --pe 16 --n 200
  step "Multithreading, 16 PEs"
  tailed 1 $PY sw/test_mt.py --pe 16 --n 9
  step "HS prefetch guard, 16 PEs"
  $PY sw/test_perf.py --pe 16
  step "Legal parameter values, N_PE 4 to 64, N_CTX 1 to 4"
  tailed 18 $PY sw/test_params.py
fi
echo; echo "ALL PASSED"
