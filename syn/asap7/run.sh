#!/bin/sh
# ASAP7 synthesis and timing of one module, a small open stand-in for the physical setup (spec 13.5).
#
#   syn/asap7/run.sh [top]        default top: gmt_pe
#
# Environment:
#   ASAP7_SC     asap7sc6t_26 checkout, with LIB/NLDM/*.lib.7z         (required on first run)
#   ASAP7_SRAM   asap7_sram_0p0 checkout, with generated/LIB/*.lib     (required)
#   VT           RVT, LVT, or SLVT                                     (default RVT)
#   CORNER       TT, SS, or FF                                         (default TT)
#   N_PE         array size the package is elaborated for              (default 16)
#   ABC_D        ABC delay target in ps; small values map for speed    (default 300)
#   PERIOD       clock period in ps for the timing report              (default 1000)
#   MAPPER       abc: ABC maps onto the liberty cells                  (default abc)
#                yosys: no ABC. synth -noabc, gates_map.v maps Yosys's simple gates one for one,
#                and buftree.py buffers high-fanout nets. Pessimistic, but it finishes: ABC on
#                gmt_pe runs for hours, and its sizing asserts on ASAP7's multi-output cells.
#   SYNTH_OPTS   extra options for yosys synth: -booth for Booth multipliers, -extra-map
#                +/choices/sklansky.v (or kogge-stone.v, han-carlson.v) for prefix adders, and
#                -noshare, recommended: Yosys's resource sharing is not timing-driven and merges
#                exclusive operators (an adder's and a multiplier's shifter) into false long paths
#   FANOUT       buffer tree fanout for MAPPER=yosys                   (default 8)
#   TAG          suffix for the output directory, to keep runs apart
#
# Outputs in build/asap7/<top>_<VT>_<CORNER>[_<TAG>]/: netlist (.v, .json), yosys.log, area.txt,
# timing.txt. A gmt_pe run leaves about 250 MB of netlists. sta.py --through REGEX reports only the
# paths through a matching net, to time one path behind a worse one.
set -e
cd "$(dirname "$0")/../.."
TOP=${1:-gmt_pe}
VT=${VT:-RVT}
CORNER=${CORNER:-TT}
N_PE=${N_PE:-16}
ABC_D=${ABC_D:-300}
PERIOD=${PERIOD:-1000}
PY=${PYTHON:-/opt/homebrew/bin/python3.11}
case $VT in RVT) SUF=R ;; LVT) SUF=L ;; SLVT) SUF=SL ;; *) echo "VT must be RVT, LVT, or SLVT"; exit 1 ;; esac
: "${ASAP7_SRAM:?set ASAP7_SRAM to the asap7_sram_0p0 checkout}"

LIB=build/asap7lib
MAPPER=${MAPPER:-abc}
SYNTH_OPTS=${SYNTH_OPTS:-}
FANOUT=${FANOUT:-8}
OUT=build/asap7/${TOP}_${VT}_${CORNER}${TAG:+_$TAG}
mkdir -p $LIB $OUT
CELLS=""
for k in SEQ AO OA SIMPLE INVBUF; do
  f=$LIB/asap7sc6t_${k}_${VT}_${CORNER}_nldm_211010.lib
  if [ ! -f "$f" ]; then
    : "${ASAP7_SC:?set ASAP7_SC to the asap7sc6t_26 checkout, to extract $f}"
    bsdtar -xf "$ASAP7_SC/LIB/NLDM/$(basename "$f").7z" -C $LIB
  fi
  [ $k = SEQ ] && SEQLIB=$f || CELLS="$CELLS -liberty $f"
done

printf 'set_driving_cell BUFx2_ASAP7_6t_%s\nset_load 1.0\n' "$SUF" > $OUT/abc.constr
RTL=$(grep -v '^gmt_sram_1rw.sv$' rtl/filelist.f | sed 's|^|rtl/|' | tr '\n' ' ')
case $MAPPER in
  abc)
    MAP="synth -top $TOP -flatten $SYNTH_OPTS
dfflibmap -liberty $SEQLIB
abc -D $ABC_D -constr $OUT/abc.constr $CELLS" ;;
  yosys)
    sed "s/@S@/$SUF/g" syn/asap7/gates_map.v > $OUT/gates_map.v
    MAP="synth -top $TOP -flatten -noabc $SYNTH_OPTS
dfflibmap -liberty $SEQLIB
techmap -map $OUT/gates_map.v" ;;
  *) echo "MAPPER must be abc or yosys"; exit 1 ;;
esac
cat > $OUT/synth.ys <<YS
read_verilog -lib syn/asap7/srambank_stubs.v
read_verilog -sv -DSYNTHESIS -DGMT_N_PE=$N_PE $RTL syn/asap7/gmt_sram_1rw.sv
hierarchy -check -top $TOP
$MAP
opt_clean -purge
tee -o $OUT/area.txt stat -liberty $SEQLIB $CELLS
write_verilog -noattr $OUT/$TOP.v
write_json $OUT/$TOP.json
YS
echo "synthesizing $TOP ($VT $CORNER, N_PE=$N_PE, mapper $MAPPER, ABC -D $ABC_D, synth $SYNTH_OPTS)"
yosys -q -l $OUT/yosys.log $OUT/synth.ys
grep -E "Chip area|cells$" $OUT/area.txt | tail -2
grep -E "Delay =" $OUT/yosys.log | tail -1 || true
LIBS="$SEQLIB $(echo $CELLS | sed 's/-liberty //g')"
NETLIST=$OUT/$TOP.json
if [ $MAPPER = yosys ]; then
  NETLIST=$OUT/${TOP}_buf.json
  $PY syn/asap7/buftree.py --netlist $OUT/$TOP.json --out $NETLIST --top $TOP --fanout $FANOUT \
    --buf BUFx4_ASAP7_6t_$SUF --lib $LIBS --sram-lib "$ASAP7_SRAM"/generated/LIB/*.lib
fi
$PY syn/asap7/sta.py --netlist $NETLIST --top $TOP --period $PERIOD \
  --lib $LIBS --sram-lib "$ASAP7_SRAM"/generated/LIB/*.lib \
  > $OUT/timing.txt
head -30 $OUT/timing.txt
