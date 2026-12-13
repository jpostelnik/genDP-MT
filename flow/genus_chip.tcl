# ============================================================================
# genus_chip.tcl  -- bottom-up synthesis of the whole chip on TSMC CLN22ULL
#   Every PE is the same module (pe_id_i is a port, not a parameter), so one
#   gmt_pe is synthesized as a block and frozen, and this run builds the rest
#   of gmt_top from RTL around 64 copies of it: the L1, AC, scheduler, PE array,
#   loop FIFO, loader, CSRs, and AXI. The PE copies are preserved, so Genus
#   does not touch them, but their gates are in the timing graph: the reports
#   cover paths between blocks, which no block run checks.
#
#   Flow (spec/n22-results.md, "Whole chip"):
#     1. genus_block.tcl with GMT_TOP=gmt_pe          -> <run>/out/gmt_pe_opt.db
#     2. genus_pe_netlist.tcl with GMT_BLOCK_DB=that  -> gmt_pe_flat.v (module
#        gmt_pe_core), gmt_pe_wrap.sv (gmt_pe around it), gmt_pe_flat.defines
#     3. this script, with GMT_PE_DIR=step 2's output directory
#
#   run from an empty directory:
#     GMT_PE_DIR=<dir> genus -batch -files <repo>/flow/genus_chip.tcl -log genus
#
#   Environment:
#     GMT_PE_DIR=<dir>           output of genus_pe_netlist.tcl (required)
#     GMT_DEFINES="GMT_N_PE=64"  must equal the PE block run's (N_PE sets the
#                                width of pe_id_i); checked
#     GMT_CLK_PERIOD=3.5         clock period in ns
#     GMT_RTL_DIR=<repo>/rtl     RTL for everything but the PE; use the same
#                                tree the PE came from
#     GMT_OUT=./out              reports, netlist, SDC, database
#     GMT_NCPU=<nproc>           CPUs
#     GMT_CLOCK_GATING=1         clock gating outside the PEs (theirs is done)
#     GMT_STOP=elab              stop after elaboration, the constraints, and
#                                check_design: a check that the pieces fit
#     GMT_PHYS_DEF=<file>        physical synthesis on this floorplan: the
#                                out/<top>_floorplan.def of an innovus_pnr_new.tcl
#                                run (GMT_PNR_STOP=floorplan is enough). Mapping
#                                and optimization then time wires from where
#                                cells sit in the floorplan instead of estimating
#                                them from fanout, so long paths across the die
#                                show up here and not first in Innovus. Needs the
#                                Genus_Physical_Opt license; checked by GMT_STOP=elab
#     GMT_PHYS_SPATIAL=1         with GMT_PHYS_DEF, syn_opt -spatial: a placement
#                                in Innovus (on PATH) during optimization. 0 keeps
#                                the physical mapping and a plain syn_opt. Genus
#                                21.14 runs it only on a design set up from an MMMC
#                                file (with read_libs it asks for a limited-access
#                                key, ispatial_single_corner), so in this mode the
#                                libraries load from a one-view MMMC file and the
#                                constraints from its SDC (init_design)
#
#   Physical synthesis reads a copy of the DEF made for Genus (phys_def_for_genus):
#   Innovus writes each guide as a list of every cell under its instance, from
#   the old netlist, plus the tap and endcap cells; the copy keeps the macros,
#   pins, rows, tracks, regions, and power grid, and gives each guide its
#   instance instead (<instance>/*). Signals route on M2-M6, as in Innovus.
#
#   Constraints are those of constraints.sdc (I/O delay 30% of the period, 5%
#   setup uncertainty), with the period from GMT_CLK_PERIOD. Cost groups and
#   report names are those of genus_block.tcl, so flow/runs/summarize.py reads
#   this run too.
# ============================================================================

set FLOW [file dirname [file normalize [info script]]]
source $FLOW/tech.tcl

proc env_or {name default} {
    expr {[info exists ::env($name)] && $::env($name) ne "" ? $::env($name) : $default}
}
set TOP          [env_or GMT_TOP gmt_top]
set PE           gmt_pe
set PE_DIR       [env_or GMT_PE_DIR ""]
if {$PE_DIR eq ""} { error "set GMT_PE_DIR to the output directory of genus_pe_netlist.tcl" }
set PE_DIR       [file normalize $PE_DIR]
foreach f [list ${PE}_flat.v ${PE}_wrap.sv ${PE}_flat.defines] {
    if {![file exists $PE_DIR/$f]} { error "no $PE_DIR/$f: run genus_pe_netlist.tcl first" }
}
set DEFINES      [env_or GMT_DEFINES "GMT_N_PE=64"]
set PERIOD       [env_or GMT_CLK_PERIOD 3.5]
set RTL_DIR      [file normalize [env_or GMT_RTL_DIR $FLOW/../rtl]]
set OUT          [file normalize [env_or GMT_OUT ./out]]
set CLOCK_GATING [env_or GMT_CLOCK_GATING 1]
set STOP         [env_or GMT_STOP ""]
set PHYS_DEF     [env_or GMT_PHYS_DEF ""]
set PHYS_SPATIAL [env_or GMT_PHYS_SPATIAL 1]
if {$PHYS_DEF ne ""} {
    set PHYS_DEF [file normalize $PHYS_DEF]
    if {![file exists $PHYS_DEF]} { error "no floorplan DEF $PHYS_DEF (GMT_PHYS_DEF)" }
    if {$PHYS_SPATIAL && [auto_execok innovus] eq ""} {
        error "syn_opt -spatial runs Innovus: put innovus on PATH (module load innovus/21.37.000) or set GMT_PHYS_SPATIAL=0"
    }
}
if {[catch {exec nproc} NPROC]} { set NPROC 8 }
set NCPU         [env_or GMT_NCPU $NPROC]
file mkdir $OUT
if {$USE_MACROS} { lappend DEFINES GMT_MACROS }

# The PE netlist was built for one config: the rest of the chip must match it.
set fh [open $PE_DIR/${PE}_flat.defines r]; set PE_DEFINES [string trim [read $fh]]; close $fh
if {[lsort $PE_DEFINES] ne [lsort $DEFINES]} {
    error "defines {$DEFINES} differ from the PE netlist's {$PE_DEFINES}: set GMT_DEFINES (and GMT_MACROS) to match"
}
puts "INFO: block '$TOP' defines={$DEFINES} period=$PERIOD ns rtl=$RTL_DIR pe=$PE_DIR cpus=$NCPU clock_gating=$CLOCK_GATING"
puts "INFO: physical: [expr {$PHYS_DEF eq "" ? "no (wires estimated from fanout)" : "def=$PHYS_DEF spatial=$PHYS_SPATIAL"}]"

# Innovus's floorplan DEF, cut down for Genus (see the header): COMPONENTS keeps only cells that
# are not physical-only (taps, endcaps, fill), and each group in GROUPS becomes its own name, the
# hierarchical instance its guide was made for, with /* to take every cell under it.
proc phys_def_for_genus {src dst} {
    set in [open $src r]; set out [open $dst w]
    set sec ""; set comps {}; set skip 0; set n_drop 0; set n_grp 0
    while {[gets $in line] >= 0} {
        if {$sec eq ""} {
            if {[regexp {^COMPONENTS } $line]} { set sec C; continue }
            if {[regexp {^GROUPS } $line]}     { set sec G; puts $out $line; continue }
            puts $out $line
        } elseif {$sec eq "C"} {
            if {[regexp {^END COMPONENTS} $line]} {
                puts $out "COMPONENTS [llength $comps] ;"
                foreach c $comps { puts -nonewline $out $c }
                puts $out $line
                set sec ""; continue
            }
            if {[regexp {^- \S+ (\S+)} $line -> cell]} {
                set skip [regexp {^(FILL|ENDCAP|WELLTAP|TAP)} $cell]
                if {$skip} { incr n_drop } else { lappend comps "" }
            }
            if {!$skip} { lset comps end "[lindex $comps end]$line\n" }
        } else {
            if {[regexp {^END GROUPS} $line]} { puts $out $line; set sec ""; continue }
            if {[regexp {^- (\S+)\s*$} $line -> g]} { puts $out $line; puts $out "   $g/*"; incr n_grp; continue }
            if {[regexp {^\s*\+} $line]} { puts $out $line }
        }
    }
    close $in; close $out
    puts "INFO: $dst: [llength $comps] components (dropped $n_drop physical-only), $n_grp groups by instance"
}

# Every RTL file but the PE's, then the PE wrapper (RTL) and netlist.
set RTL_FILES {}
set fh [open $RTL_DIR/filelist.f r]
foreach line [split [read $fh] "\n"] {
    set line [string trim $line]
    if {$line eq "" || [string match "#*" $line] || [string match "//*" $line]} continue
    if {$line eq "$PE.sv"} continue
    lappend RTL_FILES $line
}
close $fh

# ---------------- tmpfs staging, as in genus_block.tcl ----------------
set STAGE_ROOT [expr {[file isdirectory /dev/shm] && [file writable /dev/shm] ? "/dev/shm" : "/tmp"}]
set STAGE $STAGE_ROOT/genus_chip_$::env(USER)_[pid]
file mkdir $STAGE/lib $STAGE/lef $STAGE/rtl
file copy -force $SC_LIB_DIR/$SYN_LIB $STAGE/lib
file copy -force $TECH_LEF $STAGE/lef
file copy -force $SC_LEF   $STAGE/lef
file copy -force $QRC_TECH $STAGE/lef
set LIBS [list $SYN_LIB]
set LEFS [list $STAGE/lef/[file tail $TECH_LEF] $STAGE/lef/[file tail $SC_LEF]]
if {$USE_MACROS} {
    regexp {_c30_(.*)\.lib\.gz$} $SYN_LIB -> SYN_CORNER
    foreach f [macro_libs $SYN_CORNER] { file copy -force $f $STAGE/lib; lappend LIBS [file tail $f] }
    foreach f [macro_lefs]             { file copy -force $f $STAGE/lef; lappend LEFS $STAGE/lef/[file tail $f] }
}
foreach f $RTL_FILES { file copy -force $RTL_DIR/$f $STAGE/rtl }
file copy -force $PE_DIR/${PE}_wrap.sv $STAGE/rtl
file copy -force $PE_DIR/${PE}_flat.v  $STAGE/rtl

# ---------------- chip constraints (constraints.sdc, period from the environment) ----------------
# A file, read after elaboration: by read_sdc, or with MMMC as the view's constraint mode
# (init_design).
set UNC [expr {0.05 * $PERIOD}]
set IOD [expr {0.30 * $PERIOD}]
set SDC $STAGE/${TOP}_constraints.sdc
set fh [open $SDC w]
puts $fh [subst -nocommands {create_clock -name clk -period $PERIOD [get_ports clk_i]
set_clock_uncertainty -setup $UNC [get_clocks clk]
set_clock_uncertainty -hold  0.03 [get_clocks clk]
set_clock_transition  0.08 [get_clocks clk]
set_input_delay  $IOD -clock clk [remove_from_collection [all_inputs] [get_ports clk_i]]
set_output_delay $IOD -clock clk [all_outputs]
set_driving_cell -lib_cell $CELL_DRIVE [remove_from_collection [all_inputs] [get_ports clk_i]]
set_load 0.005 [all_outputs]
set_max_fanout     32   [current_design]
set_max_transition 0.25 [current_design]}]
close $fh

# syn_opt -spatial needs MMMC (see GMT_PHYS_SPATIAL): one view, AV_syn, with the same libraries,
# the QRC deck at the library's temperature, and the SDC above.
set MMMC [expr {$PHYS_DEF ne "" && $PHYS_SPATIAL}]
set VIEW [expr {$MMMC ? [list -view AV_syn] : {}}]
if {$MMMC} {
    set TEMP 25
    if {[regexp {_(m?)([0-9]+)c\.lib} $SYN_LIB -> neg t]} { set TEMP [expr {$neg eq "m" ? -$t : $t}] }
    set LIB_PATHS {}
    foreach l $LIBS { lappend LIB_PATHS $STAGE/lib/$l }
    set fh [open $STAGE/mmmc.tcl w]
    puts $fh "create_library_set -name LS_syn -timing {$LIB_PATHS}"
    puts $fh "create_timing_condition -name TC_syn -library_sets {LS_syn}"
    puts $fh "create_rc_corner -name RC_syn -temperature $TEMP -qrc_tech $STAGE/lef/[file tail $QRC_TECH]"
    puts $fh "create_delay_corner -name DC_syn -timing_condition TC_syn -rc_corner RC_syn"
    puts $fh "create_constraint_mode -name CM_syn -sdc_files {$SDC}"
    puts $fh "create_analysis_view -name AV_syn -constraint_mode CM_syn -delay_corner DC_syn"
    puts $fh "set_analysis_view -setup {AV_syn}"
    close $fh
}

set_db max_cpus_per_server $NCPU
set_db init_lib_search_path $STAGE/lib
set_db init_hdl_search_path $STAGE/rtl
if {$MMMC} { read_mmmc $STAGE/mmmc.tcl } else { read_libs $LIBS }
read_physical -lef $LEFS
if {!$MMMC} { set_db qrc_tech_file $STAGE/lef/[file tail $QRC_TECH] }
if {$PHYS_DEF ne ""} {
    # Signals on M2-M6, as innovus_pnr_new.tcl routes them (M7 carries the power grid). Set
    # after the LEF, which names the layers.
    set_db design_bottom_routing_layer M2
    set_db design_top_routing_layer    M6
    set_db number_of_routing_layers    6
    # The Innovus job of syn_opt -spatial takes these layers from Genus. It cannot be given a
    # script of its own: invs_postload_script needs a limited-access key (ispatial_debug_feature).
    if {$PHYS_SPATIAL} { set_db innovus_executable [lindex [auto_execok innovus] 0] }
}
foreach pat {FILL* ENDCAP* ANTENNA* DLY*} {
    set cs [get_db lib_cells -if ".base_name == $pat"]
    if {[llength $cs]} { set_db $cs .dont_use true }
}
set_db use_tiehilo_for_const unique
if {$CLOCK_GATING} { set_db lp_insert_clock_gating true }
set_db auto_ungroup none

read_hdl -sv -define $DEFINES [concat $RTL_FILES [list ${PE}_wrap.sv]]
read_hdl ${PE}_flat.v
elaborate $TOP
current_design $TOP
check_design -unresolved > $OUT/${TOP}_unresolved.rpt

# ---------------- the PE copies: preserved ----------------
set PE_MODS {}
foreach m [get_db modules] {
    if {[regexp "^${PE}_core(_\[0-9\]+)?\$" [get_db $m .name]]} { lappend PE_MODS $m }
}
if {![llength $PE_MODS]} { error "no ${PE}_core module after elaboration" }
set_db $PE_MODS .preserve true
set PE_INSTS {}
foreach h [get_db hinsts] {
    if {[lsearch -exact $PE_MODS [get_db $h .module]] >= 0} { lappend PE_INSTS $h }
}
puts "INFO: [llength $PE_INSTS] preserved PE instances of [llength $PE_MODS] module(s)"

# ---------------- constraints (the SDC written above) and cost groups ----------------
if {$MMMC} { init_design } else { read_sdc $SDC }
# Called again after syn_opt -spatial, which drops every path group (PHYS-1025).
proc cost_groups {} {
    global TOP VIEW
    set IN [remove_from_collection [all_inputs] [get_ports clk_i]]
    foreach cg {I2C C2C C2O I2O} {
        if {[llength [get_db cost_groups $cg]]} { delete_obj [get_db cost_groups $cg] }
        define_cost_group -name $cg -design $TOP
    }
    path_group -from [all_registers] -to [all_registers] -group C2C -name C2C {*}$VIEW
    path_group -from $IN             -to [all_registers] -group I2C -name I2C {*}$VIEW
    path_group -from [all_registers] -to [all_outputs]   -group C2O -name C2O {*}$VIEW
    path_group -from $IN             -to [all_outputs]   -group I2O -name I2O {*}$VIEW
}
cost_groups

if {$PHYS_DEF ne ""} {
    set GDEF $STAGE/[file rootname [file tail $PHYS_DEF]]_genus.def
    phys_def_for_genus $PHYS_DEF $GDEF
    read_def $GDEF
    file delete -force $GDEF
}

check_design -all > $OUT/${TOP}_check_design.rpt
if {$STOP eq "elab"} {
    report_timing -max_paths 20 > $OUT/${TOP}_elab_timing.rpt
    file delete -force $STAGE
    puts "CHIP ELAB CHECK DONE -> $OUT"
    return
}

set_db syn_generic_effort high
set_db syn_map_effort     high
set_db syn_opt_effort     high

proc snapshot {stage} {
    global OUT TOP
    report_qor > $OUT/${TOP}_${stage}_qor.rpt
    foreach cg {I2C C2C C2O I2O} {
        report_timing -cost_group $cg -max_paths 5 > $OUT/${TOP}_${stage}_timing_$cg.rpt
    }
}

set PHYS     [expr {$PHYS_DEF ne "" ? "-physical" : ""}]
set SPATIAL  [expr {$PHYS_DEF ne "" && $PHYS_SPATIAL ? "-spatial" : ""}]
syn_generic {*}$PHYS
write_db $OUT/${TOP}_generic.db
syn_map {*}$PHYS
write_db $OUT/${TOP}_map.db
snapshot map
syn_opt {*}$SPATIAL
if {$SPATIAL ne ""} { cost_groups }
snapshot opt

# ---------------- reports ----------------
report_timing -max_paths 500 -nworst 1 > $OUT/${TOP}_opt_paths.rpt
# Paths into and out of the PEs: the block runs timed these with zero delay
# outside, so this is where the chip can be slower than its blocks.
if {[catch {
    set pins {}
    foreach h $PE_INSTS { set pins [concat $pins [get_db $h .hpins]] }
    report_timing -max_paths 200 -nworst 1 -through $pins > $OUT/${TOP}_opt_pe_boundary.rpt
} msg]} { puts "WARNING: PE boundary report skipped: $msg" }
report_area                             > $OUT/${TOP}_opt_area.rpt
report_gates                            > $OUT/${TOP}_opt_gates.rpt
if {$CLOCK_GATING} { report_clock_gating > $OUT/${TOP}_opt_clock_gating.rpt }
write_hdl                               > $OUT/${TOP}_syn.v
write_sdc {*}$VIEW                      > $OUT/${TOP}_syn.sdc
write_db $OUT/${TOP}_opt.db

file delete -force $STAGE
puts "CHIP SYNTHESIS DONE -> $OUT"
