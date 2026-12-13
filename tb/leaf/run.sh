#!/bin/sh
# Build and run the FIFO leaf bench. Usage: tb/leaf/run.sh [cycles]
set -e
cd "$(dirname "$0")/../.."
N=${1:-2000000}
mkdir -p build/leaf
verilator --cc --exe --build -j 8 -O2 --assert -DGMT_ASSERT -DGMT_N_PE=4 -Wno-fatal -Wno-lint -Wno-style -Wno-UNOPTFLAT -Wno-IMPORTSTAR \
  --x-assign unique --x-initial unique --top-module leaf_wrap --Mdir build/leaf rtl/gmt_pkg.sv rtl/gmt_sram_1rw.sv rtl/gmt_skid.sv \
  rtl/gmt_link_fifo.sv rtl/gmt_loop_fifo.sv tb/leaf/leaf_wrap.sv tb/leaf/tb_fifo.cpp -CFLAGS "-O2 -std=c++17" > build/leaf/build.log 2>&1 || { tail -20 build/leaf/build.log; exit 1; }
build/leaf/Vleaf_wrap "$N"
