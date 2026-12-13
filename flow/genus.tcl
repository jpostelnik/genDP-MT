# ============================================================================
# genus_flex_ic.tcl  -- logic synthesis (Cadence Genus) for GenDP-MT
#   rtl/*.sv  ->  ARM sc6p5mcpp140z_base_hvt_c30 gate netlist + SDC + SDF
#   run (from flow/):  genus -batch -files genus.tcl
#
#   Environment knobs:
#     GMT_TOP=gmt_top            top module
#     GMT_DEFINES="GMT_N_PE=4"   space-separated defines (see rtl/gmt_pkg.sv);
#                                a smaller config synthesizes much faster
#     GMT_CLK_PERIOD=5           clock period in ns, default 15
#                                (read by constraints.sdc)
#     GMT_CLOCK_GATING=1         insert integrated clock-gating cells (0: off)
#     GMT_ICG_CELL=<lib cell>    force one ICG cell; default lets Genus pick
#                                from the library's clock-gating cells
#     GMT_MACROS=1               memory macros from gen_macros.sh (tech.tcl);
#                                0: every gmt_sram_1rw becomes flip-flops
#
#   Clock gating (spec/optimization.md PD2): spec 13.5 keeps clock gating out
#   of the RTL, so Genus inserts it here from enables the RTL already has:
#   memory row writes, the wrapper's read register, pipeline advance enables.
#   Each gated group drops its per-flop hold mux, so area should fall too.
#
#   All input collateral (.lib / .lef / RTL) is staged into a tmpfs RAM-backed
#   directory before synthesis, so Genus never touches AFS/NFS on the hot path.
# ============================================================================

source ./tech.tcl

# ---------------- user settings ----------------
set TOP     [expr {[info exists ::env(GMT_TOP)]     ? $::env(GMT_TOP)     : "gmt_top"}]
set DEFINES [expr {[info exists ::env(GMT_DEFINES)] ? $::env(GMT_DEFINES) : ""}]
set CLOCK_GATING [expr {[info exists ::env(GMT_CLOCK_GATING)] ? $::env(GMT_CLOCK_GATING) : 1}]
set ICG_CELL [expr {[info exists ::env(GMT_ICG_CELL)] ? $::env(GMT_ICG_CELL) : ""}]
set RTL_DIR ../rtl
set OUT     ./out
file mkdir $OUT
if {$USE_MACROS} { lappend DEFINES GMT_MACROS }
puts "INFO: synthesizing '$TOP' defines={$DEFINES} clock_gating=$CLOCK_GATING macros=$USE_MACROS"

# RTL file order comes from rtl/filelist.f (package first).
set RTL_FILES {}
set fh [open $RTL_DIR/filelist.f r]
foreach line [split [read $fh] "\n"] {
    set line [string trim $line]
    if {$line eq "" || [string match "#*" $line] || [string match "//*" $line]} continue
    lappend RTL_FILES $line
}
close $fh

# ============================================================================
# tmpfs staging: copy inputs into RAM-backed storage
# ============================================================================
# /dev/shm is guaranteed tmpfs on Linux; /tmp usually is too but not always.
if {[file isdirectory /dev/shm] && [file writable /dev/shm]} {
    set STAGE_ROOT /dev/shm
} else {
    set STAGE_ROOT /tmp
}
set STAGE $STAGE_ROOT/genus_stage_$::env(USER)_[pid]
file mkdir $STAGE/lib $STAGE/lef $STAGE/rtl
puts "INFO: staging input collateral to tmpfs: $STAGE"

proc stage_file {src dst_dir} {
    if {![file exists $src]} { error "staging failed: $src does not exist" }
    file copy -force $src $dst_dir
}

set t0 [clock seconds]
stage_file $SC_LIB_DIR/$SYN_LIB $STAGE/lib
stage_file $TECH_LEF            $STAGE/lef
stage_file $SC_LEF              $STAGE/lef
set LIBS [list $SYN_LIB]
set LEFS [list $STAGE/lef/[file tail $TECH_LEF] $STAGE/lef/[file tail $SC_LEF]]
if {$USE_MACROS} {
    regexp {_c30_(.*)\.lib\.gz$} $SYN_LIB -> SYN_CORNER
    foreach f [macro_libs $SYN_CORNER] { stage_file $f $STAGE/lib; lappend LIBS [file tail $f] }
    foreach f [macro_lefs]             { stage_file $f $STAGE/lef; lappend LEFS $STAGE/lef/[file tail $f] }
}
foreach f $RTL_FILES { stage_file $RTL_DIR/$f $STAGE/rtl }
puts "INFO: staging done in [expr {[clock seconds] - $t0}] s"

# ============================================================================
# multi-CPU
# ============================================================================
if {[catch {exec nproc} NCPU]} { set NCPU 8 }
set_db max_cpus_per_server $NCPU
puts "INFO: using $NCPU CPUs for synthesis"

# ---------------- libraries ----------------
set_db init_lib_search_path $STAGE/lib
set_db init_hdl_search_path $STAGE/rtl

# Timing library that drives optimization: the setup corner of tech.tcl (GMT_CORNER, default tt).
read_libs $LIBS

# Physical LEF -> physically-aware synthesis (better correlation with P&R).
read_physical -lef $LEFS
# The ARM tech LEF carries no wire RC (PHYS-15); take it from the QRC deck.
set_db qrc_tech_file $QRC_TECH

# Physical-only / special cells must never be used for logic.
# DLY* cells are for Innovus hold fixing, not for synthesis.
foreach pat {FILL* ENDCAP* ANTENNA* DLY*} {
    set cs [get_db lib_cells */$pat]
    if {[llength $cs]} { set_db $cs .dont_use true }
}
# Constants come out of TIEHI/TIELO cells, one per driven pin.
set_db use_tiehilo_for_const unique

# ---------------- clock gating (PD2) ----------------
# Set before elaboration so enable flops are recognized as gating candidates.
# Genus needs a cell the library marks as an integrated clock gate; the names
# are logged so a run that gates nothing can be traced to the library.
if {$CLOCK_GATING} {
    set_db lp_insert_clock_gating true
    set icgs [get_db lib_cells */*ICG*]
    puts "INFO: ICG-named cells in library: [expr {[llength $icgs] ? [get_db $icgs .base_name] : {none}}]"
}

# ---------------- read & elaborate ----------------
if {[llength $DEFINES]} {
    read_hdl -sv -define $DEFINES $RTL_FILES
} else {
    read_hdl -sv $RTL_FILES
}
elaborate $TOP
current_design $TOP

if {$CLOCK_GATING && $ICG_CELL ne ""} {
    set icg [get_db lib_cells */$ICG_CELL]
    if {![llength $icg]} { error "GMT_ICG_CELL=$ICG_CELL is not in the library" }
    set_db [current_design] .lp_clock_gating_cell $icg
    puts "INFO: clock gating forced to $ICG_CELL"
}

check_design -unresolved > $OUT/${TOP}_unresolved.rpt

# ---------------- constraints ----------------
read_sdc ./constraints.sdc

write_db $OUT/${TOP}_elab.db

# ---------------- effort knobs ----------------
set_db syn_generic_effort high
set_db syn_map_effort     high
set_db syn_opt_effort     high

# ---------------- synthesize ----------------
syn_generic
write_db $OUT/${TOP}_generic.db     ;# checkpoint after generic mapping
syn_map
write_db $OUT/${TOP}_map.db         ;# checkpoint after technology mapping
syn_opt

# ---------------- reports ----------------
report_timing -nworst 10 > $OUT/${TOP}_syn_timing.rpt
report_area              > $OUT/${TOP}_syn_area.rpt
report_gates             > $OUT/${TOP}_syn_gates.rpt
report_power             > $OUT/${TOP}_syn_power.rpt
report_qor               > $OUT/${TOP}_syn_qor.rpt
if {$CLOCK_GATING} {
    report_clock_gating  > $OUT/${TOP}_syn_clock_gating.rpt
}
check_design             > $OUT/${TOP}_syn_check.rpt
check_timing_intent      > $OUT/${TOP}_syn_timing_intent.rpt

# ---------------- handoff to Innovus ----------------
write_hdl                  > $OUT/${TOP}_syn.v        ;# gate netlist
write_sdc                  > $OUT/${TOP}_syn.sdc      ;# propagated constraints
write_sdf -timescale ns    > $OUT/${TOP}_syn.sdf      ;# (optional) gate-level sim

# ---------------- cleanup staged tmpfs copies ----------------
file delete -force $STAGE
puts "INFO: removed tmpfs staging dir $STAGE"

puts "SYNTHESIS DONE -> $OUT/${TOP}_syn.v"

# ---------------- clean up genus.log* / genus.cmd* ----------------
# Genus drops a numbered genus.log<N>/.cmd<N> into the run directory every
# run. Copy this run's (the newest of each kind) to $OUT/logs, then delete
# them all so flow/ stays clean. Set CLEAN_TOOL_LOGS 0 to keep them.
set CLEAN_TOOL_LOGS 1
proc clean_tool_logs {tool keep_dir} {
    array set newest {}
    set all {}
    foreach f [glob -nocomplain -types f $tool.*] {
        if {![regexp "^$tool\\.(log|logv|cmd)\\d*\$" $f -> kind]} continue
        lappend all $f
        if {![info exists newest($kind)] || [file mtime $f] > [file mtime $newest($kind)]} {
            set newest($kind) $f
        }
    }
    if {![llength $all]} return
    file mkdir $keep_dir
    foreach kind [array names newest] {
        file copy -force $newest($kind) [file join $keep_dir $tool.$kind]
    }
    file delete -force {*}$all
    puts "INFO: kept this run's $tool logs in $keep_dir, removed [llength $all] files from [pwd]"
}
if {$CLEAN_TOOL_LOGS} { clean_tool_logs genus $OUT/logs }
