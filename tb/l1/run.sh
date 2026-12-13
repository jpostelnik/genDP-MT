#!/bin/sh
# Build and run the L1 ordering test, then each negative control. Usage: tb/l1/run.sh [cycles]
set -e
cd "$(dirname "$0")/../.."
N=${1:-400000}
B=build/l1
# The bench is built at 16 PEs whatever the package default is: 4 banks and 4 slices, so 12
# requesters (4 group ports + HS and TS of each slice). NREQ and NBANK must match the model, which
# the bench checks at start. L1_DEFS adds defines, for example L1_DEFS=-DGMT_L1_BANK_BYTES=16384;
# one that changes the requester count needs NREQ too, for example NREQ=6 L1_DEFS=-DGMT_N_SLICE=1.
NREQ=${NREQ:-12}
# A failed build stops the run: otherwise the previous binary would run and pass.
build() { # name, rtl directory
  mkdir -p $B/$1
  verilator --cc --exe --build -j 8 -O2 -Wno-fatal -Wno-lint -Wno-style -Wno-UNOPTFLAT -Wno-IMPORTSTAR --x-assign unique \
    -DGMT_N_PE=16 $L1_DEFS \
    --top-module l1_wrap --Mdir $B/$1 $2/gmt_pkg.sv $2/gmt_sram_1rw.sv $2/gmt_ffs.sv $2/gmt_rr_pick.sv $2/gmt_popcnt.sv $2/gmt_l1_wcb.sv $2/gmt_l1_bank.sv $2/gmt_l1.sv \
    tb/l1/l1_wrap.sv tb/l1/tb_l1.cpp -CFLAGS "-O2 -std=c++17 -DNREQ=$NREQ" > $B/$1/build.log 2>&1 ||
    { grep -E "error:" $B/$1/build.log; echo "FAIL: L1 bench build $1"; exit 1; }
}
# Summary line of a run. The binary exits 1 on any stale read, which a negative control must do.
summary() { "$@" > $B/out.txt || true; tail -n 1 $B/out.txt; }
build good rtl
echo "== good"
for s in 1 2 3 4; do
  line=$(summary $B/good/Vl1_wrap $N $s); echo "$line"
  case "$line" in
    *" stale=0 badword=0 hung=0 assert o1=0 o2=0 o3=0") ;;
    *) echo "FAIL: good run, seed $s, is not clean"; exit 1 ;;
  esac
done
mut() { # name, sed expression
  mkdir -p $B/$1.rtl; cp rtl/*.sv $B/$1.rtl/
  sed "$2" rtl/gmt_l1_bank.sv > "$B/$1.rtl/gmt_l1_bank.sv"  # no -i: GNU and BSD sed disagree on its syntax
  if cmp -s rtl/gmt_l1_bank.sv $B/$1.rtl/gmt_l1_bank.sv; then echo "mutation $1 did not apply"; exit 1; fi
  build $1 $B/$1.rtl
  echo "== negative control: $1"
  line=$(summary $B/$1/Vl1_wrap $N 1); echo "$line"
  case "$line" in
    *" stale=0 "*|"") echo "FAIL: negative control $1 found no stale reads"; exit 1 ;;
  esac
}
mut no_o1 's/!s1_hit \&\& !look_pend_i \&\& !mm_v \&\& fr_v;/!s1_hit \&\& !mm_v \&\& fr_v;/'
mut no_o2 's/if (s1_st \&\& mt_oh\[i\]) m_noinst_n\[i\] = 1.b1;//'
mut no_o3 's/join_ok = mm_v \&\& !m_started\[mm_i\] \&\& !m_noinst\[mm_i\] \&\& wf_any;/join_ok = mm_v \&\& !m_started[mm_i] \&\& wf_any;/'
