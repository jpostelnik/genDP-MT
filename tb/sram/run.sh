#!/bin/sh
# Macro mapping check for rtl/gmt_sram_1rw.sv (see tb_sram_macros.sv). Needs flow/gen_macros.sh's
# Verilog models and VCS (Xcelium 23.03 and 24.03 crash at time 0 on this host, on any design).
#   tb/sram/run.sh        expect: TOTAL MISMATCHES 0
set -e
cd "$(dirname "$0")/../.."
OUT=build/tb_sram
mkdir -p $OUT
# The reference: the wrapper without its GMT_MACROS block, under another name.
sed -e '/^`ifdef GMT_MACROS/,/^`endif/d' -e 's/^module gmt_sram_1rw #(/module gmt_sram_1rw_ref #(/' \
  rtl/gmt_sram_1rw.sv > $OUT/ref.sv
command -v vcs > /dev/null || module load vcs/2023.12-SP2-1
vcs -full64 -sverilog +define+GMT_MACROS -timescale=1ns/1ps -Mdir=$OUT/csrc -o $OUT/simv \
  tb/sram/tb_sram_macros.sv $OUT/ref.sv rtl/gmt_sram_1rw.sv flow/sram/gmt_*/gmt_*.v -top tb \
  -l $OUT/vcs.log > /dev/null
$OUT/simv -l $OUT/sim.log > /dev/null
grep -E "geometry|TOTAL|MISMATCH" $OUT/sim.log
grep -q "TOTAL MISMATCHES 0" $OUT/sim.log
