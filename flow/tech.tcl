# ============================================================================
# tech.tcl  -- every library / tech path the flow uses, in one place.
#   Sourced by genus_flex_ic.tcl, mmmc.tcl and innovus_pnr_new.tcl.
#
#   Process   : TSMC CLN22ULL
#   Std cells : ARM sc6p5mcpp140z_base_hvt_c30 r4p0 (6.5-track, 140nm CPP,
#               HVT, C30 channel). Cell suffix _A6P5PP140ZTH_C30.
#   Metal     : 1p7m_4x1z1u_utalrdl (M1-M7 + AP). Change METAL_STACK to one of
#               the other arm_tech stacks if your tapeout uses a different one.
#   Voltage   : 0.8V domain (tt 0.80V, ssg 0.72V, ffg 0.88V).
#
#   Memories: every gmt_sram_1rw is an ARM memory macro (GMT_MACROS=1, the
#   default), compiled by gen_macros.sh into flow/sram/<name>/ from the
#   rf_sp_hde_svt_mvt and sram_sp_hde_svt_mvt compilers. GMT_MACROS=0 goes back
#   to flip-flops. gen_macros.sh also works around the LEF/GDS2 generators
#   crashing on RHEL 8 (its header says how).
# ============================================================================

set ARM_KIT     /afs/eecs.umich.edu/kits/ARM/TSMC_22ULL/arm_2023q1
set SC_KIT      $ARM_KIT/sc6p5mcpp140z_base_hvt_c30/r4p0
set TECH_KIT    $ARM_KIT/arm_tech/r8p0
set METAL_STACK 1p7m_4x1z1u_utalrdl

set SC_NAME     sc6p5mcpp140z_cln22ul_base_hvt_c30
set SC_SUFFIX   _A6P5PP140ZTH_C30

# ---- standard-cell views ----
set SC_LIB_DIR  $SC_KIT/lib
set SC_LEF      $SC_KIT/lef/$SC_NAME.lef
set SC_GDS      $SC_KIT/gds2/$SC_NAME.gds2
set SC_CDL      $SC_KIT/cdl/$SC_NAME.cdl
set SC_VERILOG  $SC_KIT/verilog/$SC_NAME.v

# ---- technology views (per metal stack) ----
set TECH_LEF    $TECH_KIT/lef/$METAL_STACK/sc6p5mcpp140z_tech.lef
set GDS_MAP     $TECH_KIT/lef/$METAL_STACK/tech.map
set ROUTE_OPTS  $TECH_KIT/lef/$METAL_STACK/innovus_route_options.tcl
# arm_tech ships only a typical QRC deck; corners differ by temperature/lib.
set QRC_TECH    $TECH_KIT/qrc/$METAL_STACK/typical.qrcTechFile

# ---- liberty corners (0.8V domain) ----
proc sc_lib {corner} { return "$::SC_NAME\_$corner.lib.gz" }
set LIB_TT      [sc_lib tt_typical_max_0p80v_25c]
set LIB_SS_COLD [sc_lib ssg_cworstt_max_0p72v_m40c]   ;# setup (HVT: cold is slowest)
set LIB_SS_HOT  [sc_lib ssg_cworstt_max_0p72v_125c]   ;# setup
set LIB_FF_COLD [sc_lib ffg_cbestt_min_0p88v_m40c]    ;# hold
set LIB_FF_HOT  [sc_lib ffg_cbestt_min_0p88v_125c]    ;# hold

# Setup corner, for Genus and Innovus. GMT_CORNER=tt (default): typical 0.80 V 25 C, the one faster
# corner every macro has (the loop FIFO macro has 5 corners in all). GMT_CORNER=ss: ssg 0.72 V,
# -40 C for Genus and Innovus and 125 C for Innovus, the slowest corners (results before 2026-12-03).
# Hold is the ffg 0.88 V corners either way.
set CORNER [expr {[info exists ::env(GMT_CORNER)] && $::env(GMT_CORNER) ne "" ? $::env(GMT_CORNER) : "tt"}]
switch -- $CORNER {
    tt      { set SYN_LIB $LIB_TT }
    ss      { set SYN_LIB $LIB_SS_COLD }
    default { error "GMT_CORNER must be tt or ss, not '$CORNER'" }
}
puts "INFO: setup corner $CORNER ([regsub {^.*_c30_(.*)\.lib\.gz$} $SYN_LIB {\1}])"

# ---- cells used by name ----
set CELL_TIEHI  TIEHI_X1M$SC_SUFFIX
set CELL_TIELO  TIELO_X1M$SC_SUFFIX
set CELL_ENDCAP ENDCAPTIE3$SC_SUFFIX
set CELL_TAP    FILLTIE5$SC_SUFFIX
set CELL_ANT    ANTENNA2$SC_SUFFIX
set CELL_DRIVE  BUF_X2M$SC_SUFFIX         ;# input driver model in the SDC
set CORE_SITE   sc6p5mcpp140z_cln22ul
# Decap fillers first so Innovus prefers them, plain fillers after.
set CELL_FILLERS {}
foreach w {64 32 16 8 4 3 2} { lappend CELL_FILLERS FILLSGCAP$w$SC_SUFFIX }
foreach w {128 64 32 16 8 4 3 2 1} { lappend CELL_FILLERS FILL$w$SC_SUFFIX }

# GDS / tech LEF database units (tech LEF: DATABASE MICRONS 2000).
set DBU 2000

# ---- memory macros (gen_macros.sh) ----
# GMT_MACROS=1 (default): rtl/gmt_sram_1rw.sv maps each geometry to one of
# these, and Genus and Innovus read their views. 0: memories are flops.
set USE_MACROS [expr {[info exists ::env(GMT_MACROS)] && $::env(GMT_MACROS) ne "" ? $::env(GMT_MACROS) : 1}]
set SRAM_DIR   [file normalize [file join [file dirname [info script]] sram]]
set MACROS     {gmt_rf256x128wm gmt_rf64x64wm gmt_rf256x64 gmt_rf32x128 gmt_rf256x16 gmt_rf512x32wm gmt_rf512x64 gmt_sp3072x32}
# Standard-cell corner -> the memory compilers' name for it.
proc macro_corner {corner} {
    regsub {_(max|min)_([0-9p]+v)_} $corner {_\2_\2_} c
    return $c
}
# Liberty files of every macro at a standard-cell corner, e.g. ssg_cworstt_max_0p72v_m40c.
proc macro_libs {corner} {
    set c [macro_corner $corner]
    set libs {}
    foreach m $::MACROS {
        set f $::SRAM_DIR/$m/${m}_$c.lib
        if {![file exists $f]} { error "missing $f: run flow/gen_macros.sh (or set GMT_MACROS=0)" }
        lappend libs $f
    }
    return $libs
}
proc macro_lefs {} {
    set lefs {}
    foreach m $::MACROS {
        set f $::SRAM_DIR/$m/$m.lef
        if {![file exists $f]} { error "missing $f: run flow/gen_macros.sh (or set GMT_MACROS=0)" }
        lappend lefs $f
    }
    return $lefs
}
proc macro_gds {} {
    set g {}
    foreach m $::MACROS { lappend g $::SRAM_DIR/$m/$m.gds2 }
    return $g
}
