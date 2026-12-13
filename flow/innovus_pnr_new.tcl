# ============================================================================
# innovus_pnr_new.tcl  -- place & route (Cadence Innovus) for GenDP-MT
#   gate netlist -> floorplan -> endcaps/taps -> power -> place -> CTS ->
#   route -> fill -> signoff checks -> netlist/SPEF/GDS
#   run (from flow/, after genus_flex_ic.tcl):
#         innovus -batch -files innovus_pnr_new.tcl   (or source in the Innovus shell)
#   GMT_TOP selects the design (default gmt_top); it must match the top Genus
#   wrote to out/<Top>_syn.v.
#
#   Library: ARM sc6p5mcpp140z_base_hvt_c30 on TSMC CLN22ULL, metal stack and
#   every path in tech.tcl. Memories are ARM macros from gen_macros.sh unless
#   GMT_MACROS=0 (see tech.tcl). Step 2b places them (724 at 64 PEs) by rule,
#   with macro_place.tcl, before any standard cell is placed.
#
#   Environment:
#     GMT_TOP=gmt_top           design (see above)
#     GMT_CORE_UTIL=0.65        core utilization the floorplan is sized for
#     GMT_CORE_SIZE="<w> <h>"   core size in um instead (overrides the above)
#     GMT_MACRO_LAYOUT, GMT_MACRO_HALO   see macro_place.tcl
#     GMT_PNR_STOP=floorplan    stop after the floorplan, macros, and power
#                               grid, and save out/<top>_floorplan.enc: check
#                               the macro placement before the long steps
#   Every run writes out/<top>_floorplan.def (die, rows, tracks, placed macros,
#   guides, power grid, no standard cells) for physical synthesis: see
#   GMT_PHYS_DEF in genus_chip.tcl.
#     GMT_INNOVUS_CPUS=32       CPUs (see step 1)
# ============================================================================

source ./tech.tcl

proc env_or {name default} {
    expr {[info exists ::env($name)] && $::env($name) ne "" ? $::env($name) : $default}
}
set TOP  [env_or GMT_TOP gmt_top]
set STOP [env_or GMT_PNR_STOP ""]
set OUT ./out
file mkdir $OUT/reports

# ============================================================================
# 1) DESIGN IMPORT  (netlist + LEF + MMMC)
# ============================================================================
set init_verilog   $OUT/${TOP}_syn.v
set init_top_cell  $TOP
set init_lef_file  [list $TECH_LEF $SC_LEF]
if {$USE_MACROS} { set init_lef_file [concat $init_lef_file [macro_lefs]] }
set init_mmmc_file ./mmmc.tcl
# Genus's SDC for the bottom-up chip (genus_chip.tcl) carries set_dont_touch on gmt_pe_core: it keeps
# Genus from re-synthesizing the frozen PE, and is meant for synthesis only. Innovus must be free to
# buffer and resize inside every PE once they are placed, so mmmc.tcl reads a copy without it.
set PNR_SDC $OUT/${TOP}_pnr.sdc
set n_dt [exec sh -c "grep -c '^set_dont_touch \\\[get_designs' $OUT/${TOP}_syn.sdc || true"]
exec sh -c "grep -v '^set_dont_touch \\\[get_designs' $OUT/${TOP}_syn.sdc > $PNR_SDC || true"
puts "INFO: $PNR_SDC: Genus SDC without its $n_dt set_dont_touch on designs"
set init_pwr_net   VDD
set init_gnd_net   VSS
# The bottom-up chip netlist (genus_chip.tcl) instantiates one gmt_pe_core
# module 64 times; optimization needs a module per instance (IMPECO-560).
set init_design_uniquify 1

# Do NOT pass nproc straight through: on the 256-core hosts the placer's
# memory pool cannot create that many threads (MEMPOOL-112, then SEGV in
# place_opt_design), timing caps at 255, and every 8 CPUs beyond the first 8
# holds one more Innovus_CPU_Opt license. 32 is past the point where placement
# and routing stop scaling. Override with GMT_INNOVUS_CPUS (clamped to 128).
set NCPU [expr {[info exists ::env(GMT_INNOVUS_CPUS)] ? $::env(GMT_INNOVUS_CPUS) : 32}]
if {![catch {exec nproc} NPROC] && $NCPU > $NPROC} { set NCPU $NPROC }
if {$NCPU > 128} { set NCPU 128 }
puts "INFO: Innovus using $NCPU CPUs"
setMultiCpuUsage -localCpu $NCPU
if {[catch {setDesignMode -process 22} err]} {
    puts "WARN: -process 22 not accepted ($err); using 28"
    setDesignMode -process 28
}
init_design

# Post-route optimization auto-enables SI-aware analysis, which REQUIRES the
# on-chip-variation (OCV) timing mode -- otherwise optDesign -postRoute fails
# with IMPOPT-6080.
setAnalysisMode -analysisType onChipVariation -cppr both

# ============================================================================
# 2) FLOORPLAN  (aspect ratio 1.0, 65% core utilization)
# ============================================================================
# The core ring in step 4 sits in the core-to-die margin:
# offset + 2*width + spacing = 1 + 2*2 + 1 = 6um, so 10um leaves room.
set CORE_UTIL   [env_or GMT_CORE_UTIL 0.65]
set CORE_SIZE   [env_or GMT_CORE_SIZE ""]
set CORE_MARGIN 10
if {$CORE_SIZE ne ""} {
    floorPlan -site $CORE_SITE -s {*}$CORE_SIZE $CORE_MARGIN $CORE_MARGIN $CORE_MARGIN $CORE_MARGIN
} else {
    floorPlan -site $CORE_SITE -r 1.0 $CORE_UTIL $CORE_MARGIN $CORE_MARGIN $CORE_MARGIN $CORE_MARGIN
}
puts "INFO: core box [dbGet top.fPlan.coreBox]"

# Signals on M2-M6. M1 is cell-internal + follow-pin rails; M7 (3um pitch)
# carries the power mesh.
setDesignMode -bottomRoutingLayer M2 -topRoutingLayer M6

# ARM's per-stack routing/placement options (tracks, via-in-pin for the
# 6.5-track cells, implant-aware placement).
source $ROUTE_OPTS

# ============================================================================
# 2b) MACRO PLACEMENT  (macro_place.tcl: by rule, fixed, with halos)
# ============================================================================
# Every macro is placed and fixed here, its rows cut to its halo, and each
# PE's and L1 bank's logic guided to the tile its memories are in. The report
# lists the tiles and every macro's box.
source ./macro_place.tcl
gmt_place_macros $OUT/reports/macro_place.rpt

# ============================================================================
# 3) ENDCAPS + WELL TAPS
# ============================================================================
# ENDCAPTIE3 terminates every row (and ties the wells there); FILLTIE5 is the
# in-row well tap. 40um checkerboard keeps every device within ~20um of a tap
# -- check this against the CLN22ULL latch-up rule in the DRM before signoff.
setEndCapMode -leftEdge $CELL_ENDCAP -rightEdge $CELL_ENDCAP
addEndCap -prefix ENDCAP
set TAP_INTERVAL 40
addWellTap -cell $CELL_TAP -cellInterval $TAP_INTERVAL -checkerBoard -prefix WELLTAP

# ============================================================================
# 4) POWER  (connect -> rails -> ring -> stripes)
# ============================================================================
# No body biasing: N-well (VNW) to VDD, P-well (VPW) to VSS.
proc connect_pg {} {
    globalNetConnect VDD -type pgpin -pin VDD -inst * -override
    globalNetConnect VSS -type pgpin -pin VSS -inst * -override
    globalNetConnect VDD -type pgpin -pin VNW -inst * -override
    globalNetConnect VSS -type pgpin -pin VPW -inst * -override
    # Memory macros: array (VDDCE) and periphery (VDDPE) supplies both on
    # VDD, no retention or power gating.
    globalNetConnect VDD -type pgpin -pin VDDCE -inst * -override
    globalNetConnect VDD -type pgpin -pin VDDPE -inst * -override
    globalNetConnect VSS -type pgpin -pin VSSE  -inst * -override
    globalNetConnect VDD -type tiehi
    globalNetConnect VSS -type tielo
}
connect_pg

setTieHiLoMode -cell [list $CELL_TIEHI $CELL_TIELO] -maxFanout 8

# Core ring: M6 horizontal, M7 vertical.
addRing -nets {VDD VSS} -type core_rings -follow core \
    -layer {top M6 bottom M6 left M7 right M7} \
    -width 2 -spacing 1 -offset 1

# M1 follow-pin rails along every row, ending at the row's ends: the M3
# stripes below tie them to the mesh. Extended to the ring, rails blocked by a
# macro hopped over it on M4/M5 and cut its M5 straps into floating pieces.
sroute -connect corePin -nets {VDD VSS} \
    -corePinTarget {none} -allowJogging 0 -allowLayerChange 0

# Mesh: M7 vertical + M6 horizontal stripes, joined where they cross.
# M7's minimum width is 2.0 um (tech LEF); at 1.0 addStripe refused (IMPPP-135)
# and built no M7 stripes. Its vias stop at M6: stacked down to the M1 rails,
# and onto the macros' M4 straps, addStripe had not finished in 48 minutes.
setAddStripeMode -stacked_via_bottom_layer M6 -stacked_via_top_layer M7
addStripe -nets {VDD VSS} -layer M7 -direction vertical \
    -width 2.0 -spacing 1.0 -set_to_set_distance 30 -start_from left -start_offset 5
setAddStripeMode -stacked_via_bottom_layer M1 -stacked_via_top_layer M7
addStripe -nets {VDD VSS} -layer M6 -direction horizontal \
    -width 0.8 -spacing 0.8 -set_to_set_distance 30 -start_from bottom -start_offset 5

# Rails to the mesh: vertical M3 stripes every 30 um, with vias down to every
# M1 rail they cross and up to the M6 stripes. M6 runs parallel to the rails,
# so before these the rails reached the mesh only through the core ring, and
# with macros cutting the rows, the pieces between macros reached nothing.
# M3 is under the macros' obstructions, so these stay out of each macro, its
# halo, and the row-free channels and slivers between macros (pieces left
# there would reach no rail and float).
setAddStripeMode -stacked_via_bottom_layer M1 -stacked_via_top_layer M6
set KEEPOUTS [gmt_macro_keepouts]
if {[llength $KEEPOUTS]} {
    addStripe -nets {VDD VSS} -layer M3 -direction vertical -area_blockage $KEEPOUTS \
        -width 0.2 -spacing 0.2 -set_to_set_distance 30 -start_from left -start_offset 15
} else {
    addStripe -nets {VDD VSS} -layer M3 -direction vertical \
        -width 0.2 -spacing 0.2 -set_to_set_distance 30 -start_from left -start_offset 15
}
setAddStripeMode -stacked_via_bottom_layer M1 -stacked_via_top_layer M7

# Macros: their supply straps (VDDCE, VDDPE, VSSE) run across them on M4,
# horizontally, every 1 to 3 um; their obstructions stop at M4. The M6 stripes
# run parallel to the straps, so M5 straps cross each macro every 8 um, with
# vias down to every strap they cross and up to the M6 stripes over the macro.
# (sroute -connect blockPin instead took 20 minutes on 724 macros and left a
# third of the straps open.)
set MACRO_BOXES {}
foreach p [dbGet -e -p2 top.insts.cell.subClass block] { lappend MACRO_BOXES [lindex [dbGet $p.box] 0] }
if {[llength $MACRO_BOXES]} {
    setAddStripeMode -stacked_via_bottom_layer M4 -stacked_via_top_layer M6
    addStripe -nets {VDD VSS} -layer M5 -direction vertical -width 0.5 -spacing 0.5 \
        -set_to_set_distance 8 -start_from left -start_offset 2 -stop_offset 1 -area $MACRO_BOXES
    setAddStripeMode -stacked_via_bottom_layer M1 -stacked_via_top_layer M7
}

# The floorplan for physical synthesis (genus_chip.tcl, GMT_PHYS_DEF): macros fixed where step 2b
# put them, the tile guides, and the power grid, which blocks routing tracks Genus should not count.
defOut -floorplan -noStdCells $OUT/${TOP}_floorplan.def
puts "INFO: floorplan DEF -> $OUT/${TOP}_floorplan.def"

if {$STOP eq "floorplan"} {
    verifyConnectivity -type special -nets {VDD VSS} -noAntenna -error 1000000 -report $OUT/reports/floorplan_pg_conn.rpt
    checkFPlan -reportUtil -outFile $OUT/reports/floorplan_check.rpt
    saveDesign $OUT/${TOP}_floorplan.enc
    puts "FLOORPLAN DONE (GMT_PNR_STOP=floorplan) -> $OUT/${TOP}_floorplan.enc"
    exit
}

# ============================================================================
# 5) PLACEMENT  (global place + pre-CTS opt; place I/O pins too)
# ============================================================================
setPlaceMode -place_global_place_io_pins true
place_opt_design
addTieHiLo -prefix TIE
saveDesign $OUT/${TOP}_place.enc

# ============================================================================
# 6) CLOCK TREE SYNTHESIS (CCOpt)
# ============================================================================
# The library has no dedicated clock cells; use the balanced BUF/INV at X2+
# (X0P5..X1P7 are too weak for a tree this size).
set CTS_DRIVES {X2M X2P5M X3M X4M X5M X6M X7M X8M X10M X12M X16M}
set CTS_BUFS {} ; set CTS_INVS {}
foreach d $CTS_DRIVES {
    lappend CTS_BUFS BUF_$d$SC_SUFFIX
    lappend CTS_INVS INV_$d$SC_SUFFIX
}
set_ccopt_property buffer_cells   $CTS_BUFS
set_ccopt_property inverter_cells $CTS_INVS
set_ccopt_property target_max_trans 0.10
create_ccopt_clock_tree_spec -file $OUT/${TOP}_ccopt.spec
source $OUT/${TOP}_ccopt.spec
ccopt_design
optDesign -postCTS -hold
saveDesign $OUT/${TOP}_cts.enc

# ============================================================================
# 7) ROUTING  (timing-driven NanoRoute) + post-route opt
# ============================================================================
connect_pg                        ;# tie PG of any opt-inserted cells (NRIG-34)

setNanoRouteMode -routeWithTimingDriven true -routeWithSiDriven true
setNanoRouteMode -drouteFixAntenna true
setNanoRouteMode -routeInsertAntennaDiode true -routeAntennaCellName $CELL_ANT
setNanoRouteMode -drouteUseMultiCutViaEffort high
routeDesign
optDesign -postRoute -setup -hold
connect_pg                        ;# and again after post-route opt inserts cells

# Fillers (decap fillers first) + reroute anything they disturbed.
setFillerMode -core $CELL_FILLERS -corePrefix FILLER
addFiller
ecoRoute
routeDesign -viaOpt
saveDesign $OUT/${TOP}_route.enc

# Metal fill: left to the foundry dummy-fill utility at tapeout; Innovus
# metal fill is not run here.

# ============================================================================
# 8) EXTRACTION
# ============================================================================
setExtractRCMode -engine postRoute -effortLevel medium
extractRC

# ============================================================================
# 9) IN-TOOL SIGNOFF CHECKS  (DRC + connectivity + antenna; timing)
#    Innovus's own checks -- quick sanity before Calibre on the streamed GDS.
# ============================================================================
verifyConnectivity -type all  -report     $OUT/reports/conn.rpt
verify_drc                    -report     $OUT/reports/drc.rpt
verifyProcessAntenna          -reportfile $OUT/reports/antenna.rpt
verifyWellTap -cell $CELL_TAP -rule [expr {$TAP_INTERVAL / 2.0}] -report $OUT/reports/welltap.rpt

timeDesign -postRoute        -outDir $OUT/reports/timeReports
timeDesign -postRoute -hold  -outDir $OUT/reports/timeReports
report_power > $OUT/reports/power.rpt
report_area  > $OUT/reports/area.rpt

# ============================================================================
# 10) OUTPUTS
#    10a) functional netlist + design DB + SPEF/SDF
#    10b) LVS netlist  (physical cells + PG included -> v2lvs -> CDL)
#    10c) GDS streamout (merged with std-cell GDS -> Calibre DRC/LVS)
# ============================================================================
saveNetlist $OUT/${TOP}_pnr.v
saveDesign  $OUT/${TOP}_final.enc
rcOut -spef $OUT/${TOP}.spef -rc_corner RC_cold
write_sdf   $OUT/${TOP}_pnr.sdf

# LVS netlist: everything with devices must be in it -- taps, endcaps, decap
# fillers, tie cells, antenna diodes. Plain FILL cells have no devices.
set LVS_PHYS_CELLS [lsort -unique [concat \
    [dbGet -e head.allCells.name FILLSGCAP*] \
    [dbGet -e head.allCells.name $CELL_TAP] \
    [dbGet -e head.allCells.name $CELL_ENDCAP] \
    [dbGet -e head.allCells.name $CELL_ANT] \
    [dbGet -e head.allCells.name TIE*]]]
puts "INFO: LVS netlist physical cells: $LVS_PHYS_CELLS"
saveNetlist $OUT/${TOP}_lvs.v \
    -excludeLeafCell \
    -includePowerGround \
    -includePhysicalCell $LVS_PHYS_CELLS

# GDS: -units must match the tech LEF database units (DATABASE MICRONS 2000).
streamOut $OUT/${TOP}.gds \
    -mapFile $GDS_MAP \
    -merge   [concat [list $SC_GDS] [expr {$USE_MACROS ? [macro_gds] : {}}]] \
    -units   $DBU -mode ALL

puts "P&R DONE -> $OUT/${TOP}.gds"

# ---------------- clean up innovus.log* / innovus.cmd* ----------------
# Copy this run's newest log/cmd to $OUT/logs, then delete them all so flow/
# stays clean. Set CLEAN_TOOL_LOGS 0 to keep them.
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
if {$CLEAN_TOOL_LOGS} { clean_tool_logs innovus $OUT/logs }
