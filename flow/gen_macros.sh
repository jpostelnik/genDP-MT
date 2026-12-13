#!/bin/bash
# ============================================================================
# gen_macros.sh -- compile every gmt_sram_1rw geometry into an ARM memory macro
#   (TSMC CLN22ULL, arm_2023q1) and write its views to flow/sram/<name>/:
#   liberty (all corners), LEF, Verilog model, GDS2.
#
#   run (needs AFS tokens):  flow/gen_macros.sh [name ...]   default: all
#
#   The views are ARM IP and stay out of git (flow/* is ignored).
#
#   Geometries at the default config (64 PEs, 2 contexts); rtl/gmt_sram_1rw.sv
#   maps (WORDS, WIDTH, MASK_W) to these names under GMT_MACROS:
#     gmt_rf256x128wm   L1 data, a way of a bank      256 x 128, byte mask
#     gmt_rf64x64wm     L1 tags, a bank               64 x 64, way mask
#     gmt_rf256x64      PE control code, a context    256 x 64
#     gmt_rf32x128      PE compute code, a context    32 x 128
#     gmt_rf256x16      PE LUT, a copy                256 x 16
#     gmt_rf512x32wm    PE SPM, a bank                512 x 32, halfword mask
#     gmt_rf512x64      AC control code, a context    512 x 64
#     gmt_sp3072x32     loop FIFO, a bank             3072 x 32
#   rf: rf_sp_hde_svt_mvt r0p1 (16 to 512 words at mux 2). sp: sram_sp_hde_svt_mvt
#   r1p2, for the one array over the register file's 2048-word limit.
#   Masks: both compilers only have a bit-write mask, so a group mask is wired
#   to its bits in gmt_sram_1rw.
#
#   Workaround: the LEF and GDS2 generators (bin/linux/bifrun) crash on RHEL 8
#   with a general protection fault in std::_Rb_tree_increment: a use-after-free
#   that older glibc malloc hid and tcache exposes. The compilers' Java front
#   end clears the environment before it runs bifrun, so each compiler is
#   mirrored here with symlinks, except a bifrun wrapper that turns tcache off.
# ============================================================================
set -e
FLOW=$(cd "$(dirname "$0")" && pwd)
OUT=$FLOW/sram
KIT=/afs/eecs.umich.edu/kits/ARM/TSMC_22ULL/arm_2023q1
RF=$KIT/rf_sp_hde_svt_mvt/r0p1
SP=$KIT/sram_sp_hde_svt_mvt/r1p2
[ -r "$RF/bin/rf_sp_hde_svt_mvt" ] || { echo "cannot read $RF: run eecstokens or aklog first"; exit 1; }
# The flow's corners, 0.8 V domain (tech.tcl and mmmc.tcl). The SRAM compiler
# has them only with -vmin_assist on (the 0.8 V write assist), and without
# -corners it writes only its 0.81, 0.9, and 0.99 V corners.
CORNERS=tt_typical_0p80v_0p80v_25c,ssg_cworstt_0p72v_0p72v_m40c,ssg_cworstt_0p72v_0p72v_125c,ffg_cbestt_0p88v_0p88v_m40c,ffg_cbestt_0p88v_0p88v_125c

# name       compiler  words bits mux extra options
MACROS="
gmt_rf256x128wm rf 256  128 2 -write_mask on
gmt_rf64x64wm   rf 64   64  2 -write_mask on
gmt_rf256x64    rf 256  64  2 -write_mask off
gmt_rf32x128    rf 32   128 2 -write_mask off
gmt_rf256x16    rf 256  16  2 -write_mask off
gmt_rf512x32wm  rf 512  32  2 -write_mask on
gmt_rf512x64    rf 512  64  2 -write_mask off
gmt_sp3072x32   sp 3072 32  8 -write_mask off -flexible_banking 2 -vmin_assist on
"

# Mirror a compiler: symlinks to the kit, a copied launcher, a bifrun wrapper.
mirror() {
    local src=$1 dst=$2 tool=$3
    [ -x "$dst/bin/linux/bifrun" ] && return
    mkdir -p "$dst/bin/linux"
    for f in "$src"/*; do [ "$(basename "$f")" = bin ] || ln -sfn "$f" "$dst/"; done
    cp "$src/bin/$tool" "$dst/bin/" && chmod +x "$dst/bin/$tool"
    for f in "$src"/bin/linux/*; do [ "$(basename "$f")" = bifrun ] || ln -sfn "$f" "$dst/bin/linux/"; done
    printf '#!/bin/sh\nGLIBC_TUNABLES=glibc.malloc.tcache_count=0 exec %s "$@"\n' \
        "$src/bin/linux/bifrun" > "$dst/bin/linux/bifrun"
    chmod +x "$dst/bin/linux/bifrun"
}
MIR=$OUT/.compilers
mirror $RF $MIR/rf_sp_hde_svt_mvt rf_sp_hde_svt_mvt
mirror $SP $MIR/sram_sp_hde_svt_mvt sram_sp_hde_svt_mvt

gen_one() {
    local name=$1 kind=$2 words=$3 bits=$4 mux=$5; shift 5
    local tool
    case $kind in rf) tool=rf_sp_hde_svt_mvt ;; sp) tool=sram_sp_hde_svt_mvt ;; esac
    local exe=$MIR/$tool/bin/$tool d=$OUT/$name
    mkdir -p "$d" && cd "$d"
    for g in liberty lef-fp verilog gds2; do
        "$exe" $g -instname $name -words $words -bits $bits -mux $mux -corners $CORNERS "$@" > $g.log 2>&1 || true
        if grep -q "generator succeeded" $g.log; then :; else
            echo "FAIL $name $g (see $d/$g.log)"; grep -m3 ERROR $g.log; return 1
        fi
    done
    echo "ok   $name ($kind ${words}x${bits} mux $mux $*)"
}

want="$*"
pids=()
while read -r name kind words bits mux extra; do
    [ -z "$name" ] && continue
    if [ -n "$want" ] && ! echo " $want " | grep -q " $name "; then continue; fi
    gen_one $name $kind $words $bits $mux $extra &
    pids+=($!)
done <<< "$MACROS"
rc=0
for p in "${pids[@]}"; do wait $p || rc=1; done
exit $rc
