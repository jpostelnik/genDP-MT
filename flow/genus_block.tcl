# ============================================================================
# genus_block.tcl  -- block timing in Genus on TSMC CLN22ULL
#   One module at a time, the way syn/asap7/run.sh times blocks: zero input and
#   output delay, and the figure is the worst path ending at a register. A full
#   64-PE gmt_top does not finish in Genus (the 2026-11-18 run was stopped after
#   25 h in syn_opt at 404 GB), so the chip clock comes from its blocks.
#
#   Same library, corner, effort, clock gating, LEF and QRC as genus.tcl, and
#   the same 5% setup uncertainty as constraints.sdc. Memories are ARM macros
#   (gen_macros.sh) unless GMT_MACROS=0, as in genus.tcl.
#
#   run from an empty run directory:
#     genus -batch -files <repo>/flow/genus_block.tcl -log genus
#
#   Environment:
#     GMT_TOP=gmt_pe             module to time (required)
#     GMT_DEFINES="GMT_N_PE=64"  space-separated defines
#     GMT_CLK_PERIOD=2.0         target clock period in ns
#     GMT_RTL_DIR=<repo>/rtl     RTL directory, read through its filelist.f
#     GMT_EXTRA_RTL="a.sv b.sv"  more files read after the filelist, such as
#                                flow/gmt_l1_sliced.sv (gmt_l1 behind its slices)
#     GMT_OUT=./out              reports, netlist, and the final database
#     GMT_NCPU=<nproc>           CPUs for this run
#     GMT_CLOCK_GATING=1         insert clock gating, as genus.tcl does
#     GMT_MACROS=1               memory macros (tech.tcl); 0: flip-flops
#
#   Cost groups I2C (input to register), C2C (register to register), C2O
#   (register to output), and I2O (input to output) are optimized and reported
#   apart. The clock is the worse of I2C and C2C: period - WNS.
# ============================================================================

set FLOW [file dirname [file normalize [info script]]]
source $FLOW/tech.tcl

proc env_or {name default} {
    expr {[info exists ::env($name)] && $::env($name) ne "" ? $::env($name) : $default}
}
set TOP          [env_or GMT_TOP ""]
if {$TOP eq ""} { error "set GMT_TOP to the module to time" }
set DEFINES      [env_or GMT_DEFINES ""]
set PERIOD       [env_or GMT_CLK_PERIOD 2.0]
set RTL_DIR      [file normalize [env_or GMT_RTL_DIR $FLOW/../rtl]]
set EXTRA_RTL    [env_or GMT_EXTRA_RTL ""]
set OUT          [file normalize [env_or GMT_OUT ./out]]
set CLOCK_GATING [env_or GMT_CLOCK_GATING 1]
if {[catch {exec nproc} NPROC]} { set NPROC 8 }
set NCPU         [env_or GMT_NCPU $NPROC]
file mkdir $OUT
if {$USE_MACROS} { lappend DEFINES GMT_MACROS }
puts "INFO: block '$TOP' defines={$DEFINES} period=$PERIOD ns rtl=$RTL_DIR extra={$EXTRA_RTL} cpus=$NCPU clock_gating=$CLOCK_GATING macros=$USE_MACROS"

set RTL_FILES {}
set fh [open $RTL_DIR/filelist.f r]
foreach line [split [read $fh] "\n"] {
    set line [string trim $line]
    if {$line eq "" || [string match "#*" $line] || [string match "//*" $line]} continue
    lappend RTL_FILES $line
}
close $fh

# ---------------- tmpfs staging, as in genus.tcl ----------------
set STAGE_ROOT [expr {[file isdirectory /dev/shm] && [file writable /dev/shm] ? "/dev/shm" : "/tmp"}]
set STAGE $STAGE_ROOT/genus_blk_$::env(USER)_[pid]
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
foreach f $EXTRA_RTL {
    file copy -force [file normalize $f] $STAGE/rtl
    lappend RTL_FILES [file tail $f]
}

set_db max_cpus_per_server $NCPU
set_db init_lib_search_path $STAGE/lib
set_db init_hdl_search_path $STAGE/rtl
read_libs $LIBS
read_physical -lef $LEFS
set_db qrc_tech_file $STAGE/lef/[file tail $QRC_TECH]
foreach pat {FILL* ENDCAP* ANTENNA* DLY*} {
    set cs [get_db lib_cells */$pat]
    if {[llength $cs]} { set_db $cs .dont_use true }
}
set_db use_tiehilo_for_const unique
if {$CLOCK_GATING} { set_db lp_insert_clock_gating true }

if {[llength $DEFINES]} {
    read_hdl -sv -define $DEFINES $RTL_FILES
} else {
    read_hdl -sv $RTL_FILES
}
elaborate $TOP
current_design $TOP
check_design -unresolved > $OUT/${TOP}_unresolved.rpt

# ---------------- block constraints ----------------
create_clock -name clk -period $PERIOD [get_ports clk_i]
set_clock_uncertainty -setup [expr {0.05 * $PERIOD}] [get_clocks clk]
set_clock_uncertainty -hold  0.03 [get_clocks clk]
set_clock_transition  0.08 [get_clocks clk]
set IN [remove_from_collection [all_inputs] [get_ports clk_i]]
set_input_delay  0 -clock clk $IN
set_output_delay 0 -clock clk [all_outputs]
set_driving_cell -lib_cell $CELL_DRIVE $IN
set_load 0.005 [all_outputs]
set_max_fanout     32   [current_design]
set_max_transition 0.25 [current_design]

foreach cg {I2C C2C C2O I2O} { define_cost_group -name $cg -design $TOP }
path_group -from [all_registers] -to [all_registers] -group C2C -name C2C
path_group -from $IN             -to [all_registers] -group I2C -name I2C
path_group -from [all_registers] -to [all_outputs]   -group C2O -name C2O
path_group -from $IN             -to [all_outputs]   -group I2O -name I2O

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

syn_generic
syn_map
snapshot map
syn_opt
snapshot opt

# ---------------- reports ----------------
report_timing -max_paths 500 -nworst 1 > $OUT/${TOP}_opt_paths.rpt
report_area                             > $OUT/${TOP}_opt_area.rpt
report_gates                            > $OUT/${TOP}_opt_gates.rpt
if {$CLOCK_GATING} { report_clock_gating > $OUT/${TOP}_opt_clock_gating.rpt }
write_db $OUT/${TOP}_opt.db

file delete -force $STAGE
puts "BLOCK SYNTHESIS DONE -> $OUT"
