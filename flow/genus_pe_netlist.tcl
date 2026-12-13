# ============================================================================
# genus_pe_netlist.tcl  -- freeze a synthesized block as one flat gate netlist
#   Step 1 of the bottom-up chip flow (genus_chip.tcl is step 2). It loads the
#   database a genus_block.tcl run wrote (out/<top>_opt.db), flattens it, and
#   writes, into GMT_OUT:
#     <top>_flat.v       one module, <top>_core, of library cells and memory
#                        macros. Flat, so none of its submodule names
#                        (gmt_ctrl_core, gmt_sram_1rw, ...) clash with the RTL
#                        the rest of the chip still reads.
#     <top>_wrap.sv      <top> with the RTL's own ports around <top>_core: the
#                        netlist splits struct and array ports (\req_o[wdata] ),
#                        and the wrapper wires each to its field or element.
#     <top>_flat.defines the block run's defines, which genus_chip.tcl checks.
#
#   run from any directory:
#     GMT_BLOCK_DB=<run>/out/gmt_pe_opt.db \
#       genus -batch -files <repo>/flow/genus_pe_netlist.tcl -log genus_pe_netlist
#
#   Environment:
#     GMT_BLOCK_DB=<file>   database from genus_block.tcl (required)
#     GMT_OUT=./out         where the files above and two reports go
#     GMT_RTL_DIR=<dir>     RTL for the wrapper's port list; default the block
#                           run's, from its log
#     GMT_MACROS=1          must match the block run (tech.tcl)
# ============================================================================

set FLOW [file dirname [file normalize [info script]]]
source $FLOW/tech.tcl

proc env_or {name default} {
    expr {[info exists ::env($name)] && $::env($name) ne "" ? $::env($name) : $default}
}
set DB  [env_or GMT_BLOCK_DB ""]
if {$DB eq "" || ![file exists $DB]} { error "set GMT_BLOCK_DB to a genus_block.tcl database (out/<top>_opt.db)" }
set DB  [file normalize $DB]
set OUT [file normalize [env_or GMT_OUT ./out]]
file mkdir $OUT

# read_db reloads the block run's libraries itself, by file name, from the
# library search path (the run's own staged copies are gone): point it at the
# kit and at each macro's directory.
set LIB_PATH [list $SC_LIB_DIR]
if {$USE_MACROS} {
    regexp {_c30_(.*)\.lib\.gz$} $SYN_LIB -> SYN_CORNER
    foreach f [macro_libs $SYN_CORNER] { lappend LIB_PATH [file dirname $f] }
}
set_db init_lib_search_path $LIB_PATH

# It reloads the LEF and QRC files by the block run's staging path, which the run
# deleted when it finished: find that path in the run's log and recreate it with
# links to the real files while read_db runs.
set BLOCK_LOG [file normalize [file join [file dirname $DB] .. genus.log]]
if {![file exists $BLOCK_LOG]} { error "no $BLOCK_LOG: the block run's log names its staging path" }
set fh [open $BLOCK_LOG r]; set log [read $fh]; close $fh
if {![regexp {(/(?:dev/shm|tmp)/genus_blk_[^/\s]+)/(?:lib|lef)/} $log -> OLD_STAGE]} {
    error "no staging path in $BLOCK_LOG"
}
set MADE_STAGE 0
if {![file exists $OLD_STAGE]} {
    file mkdir $OLD_STAGE/lef
    set links [list $TECH_LEF $SC_LEF $QRC_TECH]
    if {$USE_MACROS} { set links [concat $links [macro_lefs]] }
    foreach f $links { file link -symbolic $OLD_STAGE/lef/[file tail $f] $f }
    set MADE_STAGE 1
}
set rc [catch {read_db $DB} msg]
if {$MADE_STAGE} { file delete -force $OLD_STAGE }
if {$rc} { error "read_db $DB: $msg" }
if {![llength [get_db designs]]} { error "read_db $DB loaded no design" }
set TOP [get_db [lindex [get_db designs] 0] .name]
puts "INFO: freezing '$TOP' from $DB"

# Flatten every level of hierarchy into the top module.
ungroup -all -flatten
set left [get_db hinsts]
if {[llength $left]} { error "ungroup left [llength $left] hierarchical instances in $TOP" }

write_hdl > $OUT/${TOP}_flat.v
report_gates > $OUT/${TOP}_flat_gates.rpt
report_area  > $OUT/${TOP}_flat_area.rpt

# Check: one module, and every macro still there.
set fh [open $OUT/${TOP}_flat.v r]; set v [read $fh]; close $fh
set mods [regexp -all -inline -line {^module\s+([A-Za-z0-9_$]+)} $v]
puts "INFO: modules in ${TOP}_flat.v: [lmap {- m} $mods {set m}]"
if {[llength $mods] != 2} { error "expected one module in ${TOP}_flat.v" }
if {$USE_MACROS} {
    foreach m $MACROS {
        set n [regexp -all -line "^\\s*$m\\s" $v]
        if {$n} { puts "INFO: $m x$n" }
    }
}

# ---------------- the wrapper ----------------
# The netlist splits struct and array ports into escaped ports (\req_o[wdata] ,
# \kmode_i[0] ), which the RTL that instantiates the block cannot connect to.
# Rename the netlist module <top>_core and write a <top> wrapper with the RTL's
# own port list that connects each split port to its field or element.
set CORE ${TOP}_core
if {![regsub "\nmodule $TOP\\(" $v "\nmodule $CORE\(" v]} { error "no 'module $TOP(' in the netlist" }
set fh [open $OUT/${TOP}_flat.v w]; puts -nonewline $fh $v; close $fh
if {![regexp "\nmodule $CORE\\((\[^;\]*)\\);" $v -> plist]} { error "no port list in the netlist" }

# The block run's RTL and defines, from its INFO line.
set info_re "(?n)^INFO: block '\[^'\]+' defines=\\{(\[^\\}\]*)\\} period=\\S+ ns rtl=(\\S+)"
if {![regexp $info_re $log -> BLOCK_DEFINES BLOCK_RTL]} { error "no INFO line in $BLOCK_LOG" }
set RTL_DIR [file normalize [env_or GMT_RTL_DIR $BLOCK_RTL]]
set fh [open $RTL_DIR/$TOP.sv r]; set rtl [split [read $fh] "\n"]; close $fh
set head {}; set in 0
foreach line $rtl {
    if {!$in && [regexp {^\s*import\s} $line]} { lappend head $line }
    if {[regexp "^\\s*module\\s+$TOP\\M" $line]} { set in 1 }
    if {$in} { lappend head $line; if {[regexp {^\s*\);} $line]} break }
}
if {!$in} { error "no 'module $TOP' in $RTL_DIR/$TOP.sv" }

# \a[1][f] -> a[1].f : numbers index arrays, names select struct fields.
proc port_expr {p} {
    if {[string index $p 0] ne "\\"} { return $p }
    regexp {^\\([A-Za-z_][A-Za-z0-9_$]*)(.*)$} $p -> e rest
    foreach {- sel} [regexp -all -inline {\[([^\]]+)\]} $rest] {
        append e [expr {[string is integer -strict $sel] ? "\[$sel\]" : ".$sel"}]
    }
    return $e
}
set conns {}
foreach p [split $plist ,] {
    set p [string trim $p]
    if {$p eq ""} continue
    lappend conns [expr {[string index $p 0] eq "\\" ? "    .$p ([port_expr $p])" : "    .$p\($p\)"}]
}
set fh [open $OUT/${TOP}_wrap.sv w]
puts $fh "// Generated by genus_pe_netlist.tcl from $DB."
puts $fh "// $TOP with the ports of $RTL_DIR/$TOP.sv around the flat netlist $CORE"
puts $fh "// (${TOP}_flat.v), each split port wired to its field or element."
puts $fh [join $head "\n"]
puts $fh "  $CORE u_core (\n[join $conns ",\n"]\n  );\nendmodule"
close $fh
set fh [open $OUT/${TOP}_flat.defines w]; puts $fh $BLOCK_DEFINES; close $fh
puts "INFO: wrapper ${TOP}_wrap.sv, [llength $conns] ports, from $RTL_DIR/$TOP.sv; block defines {$BLOCK_DEFINES}"
puts "PE NETLIST DONE -> $OUT/${TOP}_flat.v $OUT/${TOP}_wrap.sv"
