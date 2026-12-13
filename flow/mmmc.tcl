# ============================================================================
# mmmc.tcl  -- Multi-Mode Multi-Corner view definition for Innovus
#   IMPORTANT: keep each command on ONE line. Line-continuation with '\' breaks
#   if there is any trailing whitespace after the backslash, which makes Innovus
#   see e.g. "create_library_set -name LS" with no -timing (TCLCMD-982).
#
#   ARM sc6p5mcpp140z_base_hvt_c30 on TSMC CLN22ULL, 0.8V domain:
#     setup: GMT_CORNER=tt (default, tech.tcl): tt_typical 0.80V 25C
#            GMT_CORNER=ss: ssg_cworstt 0.72V at -40C and 125C (HVT is slowest cold)
#     hold : ffg_cbestt  0.88V at -40C and 125C
#   arm_tech ships one typical QRC deck per metal stack, so RC corners differ
#   by temperature only.
# ============================================================================

# Run from flow/ (innovus_pnr_new.tcl has already sourced it; this is for
# loading the views on their own).
if {![info exists SC_KIT]} { source ./tech.tcl }

# ---- timing library sets ----
# Each set is the standard cells at that corner plus, with GMT_MACROS=1 (the
# default, see tech.tcl), every memory macro at the same corner.
proc ls_libs {lib} {
    set l [list $::SC_LIB_DIR/$lib]
    if {$::USE_MACROS} { regexp {_c30_(.*)\.lib\.gz$} $lib -> c; set l [concat $l [macro_libs $c]] }
    return $l
}
if {$CORNER eq "tt"} {
    create_library_set -name LS_tt -timing [ls_libs $LIB_TT]
} else {
    create_library_set -name LS_ss_cold -timing [ls_libs $LIB_SS_COLD]
    create_library_set -name LS_ss_hot  -timing [ls_libs $LIB_SS_HOT]
}
create_library_set -name LS_ff_cold -timing [ls_libs $LIB_FF_COLD]
create_library_set -name LS_ff_hot  -timing [ls_libs $LIB_FF_HOT]

# ---- constraint mode (the SDC written by Genus) ----
# TOP and PNR_SDC are set by innovus_pnr_new.tcl before init_design sources this file; PNR_SDC is
# Genus's SDC without its synthesis-only don't-touch on the PE module (see there).
if {![info exists TOP]} { set TOP gmt_top }
if {![info exists PNR_SDC]} { set PNR_SDC ./out/${TOP}_syn.sdc }
create_constraint_mode -name CM_func -sdc_files [list $PNR_SDC]

# ---- RC corners ----
create_rc_corner -name RC_cold -qx_tech_file $QRC_TECH -temperature -40
create_rc_corner -name RC_hot  -qx_tech_file $QRC_TECH -temperature 125
if {$CORNER eq "tt"} { create_rc_corner -name RC_tt -qx_tech_file $QRC_TECH -temperature 25 }

# ---- delay corners ----
if {$CORNER eq "tt"} {
    create_delay_corner -name DC_tt -library_set LS_tt -rc_corner RC_tt
} else {
    create_delay_corner -name DC_ss_cold -library_set LS_ss_cold -rc_corner RC_cold
    create_delay_corner -name DC_ss_hot  -library_set LS_ss_hot  -rc_corner RC_hot
}
create_delay_corner -name DC_ff_cold -library_set LS_ff_cold -rc_corner RC_cold
create_delay_corner -name DC_ff_hot  -library_set LS_ff_hot  -rc_corner RC_hot

# ---- analysis views ----
if {$CORNER eq "tt"} {
    create_analysis_view -name AV_setup_tt -constraint_mode CM_func -delay_corner DC_tt
    set SETUP_VIEWS {AV_setup_tt}
} else {
    create_analysis_view -name AV_setup_cold -constraint_mode CM_func -delay_corner DC_ss_cold
    create_analysis_view -name AV_setup_hot  -constraint_mode CM_func -delay_corner DC_ss_hot
    set SETUP_VIEWS {AV_setup_cold AV_setup_hot}
}
create_analysis_view -name AV_hold_cold  -constraint_mode CM_func -delay_corner DC_ff_cold
create_analysis_view -name AV_hold_hot   -constraint_mode CM_func -delay_corner DC_ff_hot

# ---- activate ----
set_analysis_view -setup $SETUP_VIEWS -hold {AV_hold_cold AV_hold_hot}
