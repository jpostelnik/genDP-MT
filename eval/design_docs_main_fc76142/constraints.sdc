# ============================================================================
# constraints.sdc  -- shared by Genus (synthesis) and Innovus (P&R via MMMC)
#
# Target: gmt_top (GenDP-MT), one clock domain (clk_i), active-low synchronous
# reset rst_ni (spec 13.5: one clock, no latches, no clock gating in RTL).
# Library: ARM sc6p5mcpp140z_base_hvt_c30, TSMC CLN22ULL, units ns / pF.
#
# Clock target: the spec leaves it to the physical setup. The default, 15 ns,
# is the period of the 2026-11-10 baseline run; it is loose, and the worst
# paths there used slow ripple adders because of it. To find the real limit
# (spec/optimization.md PD3), sweep it with
#   GMT_CLK_PERIOD=<ns>  in the environment before running Genus.
# Only Genus reads this file: Innovus reads the SDC Genus writes
# (out/<top>_syn.sdc), where the period is already a number.
# ============================================================================

if {[info exists ::env(GMT_CLK_PERIOD)]} {
    set GMT_CLK_PERIOD $::env(GMT_CLK_PERIOD)
} else {
    set GMT_CLK_PERIOD 15
}
# Logged so a stale environment variable cannot change the period unnoticed.
puts "INFO: constraints.sdc clock period $GMT_CLK_PERIOD ns"

create_clock -name clk -period $GMT_CLK_PERIOD [get_ports clk_i]
set_clock_uncertainty -setup [expr {0.05 * $GMT_CLK_PERIOD}] [get_clocks clk]
set_clock_uncertainty -hold  0.03 [get_clocks clk]
set_clock_transition  0.08 [get_clocks clk]

# ---------------- I/O ----------------
# The block talks AXI-Lite / AXI to a host on the same clock. Budget 30% of the
# cycle on each side of the boundary for the outside logic.
set GMT_IO_DLY [expr {0.30 * $GMT_CLK_PERIOD}]
set GMT_IN     [remove_from_collection [all_inputs] [get_ports clk_i]]
set_input_delay  $GMT_IO_DLY -clock clk $GMT_IN
set_output_delay $GMT_IO_DLY -clock clk [all_outputs]

set_driving_cell -lib_cell BUF_X2M_A6P5PP140ZTH_C30 $GMT_IN
set_load 0.005 [all_outputs]

# ---------------- design rules ----------------
set_max_fanout    32   [current_design]
set_max_transition 0.25 [current_design]
