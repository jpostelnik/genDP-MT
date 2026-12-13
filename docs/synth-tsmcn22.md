# Synthesis on TSMC N22

How to synthesize GenDP-MT with Cadence Genus on TSMC CLN22ULL, from the memory macros to the whole
chip. Results are in `spec/n22-results.md`.

Status: branch `rtl/split-e1`, not committed | Written 2026-12-02 | Genus 21.14 on RHEL 8 |
Tested: macros, block runs, and the PE freeze; the whole-chip run is in progress

**Summary.** Every memory is an ARM macro (724 at 64 PEs, 4.05 mm2). There are three ways to run:
- **Blocks** (`flow/genus_block.tcl`) time one module at a time with zero I/O delay. The PE and the
  AC take 30 to 100 minutes each; the L1 over 2 hours.
- **Whole chip, bottom-up** (`flow/genus_pe_netlist.tcl`, then `flow/genus_chip.tcl`): one PE
  synthesized, frozen, and preserved 64 times while Genus builds the rest of `gmt_top` from RTL. Use
  this for the chip clock. 7 h 54 min at 48 CPUs (generic 1 h 27 min, map 2 h 8 min, `syn_opt` 2 h 54 min).
- **Whole chip, flat** (`flow/genus.tcl`): 64 PEs synthesized together. The last flat run, with flop
  memories, was stopped after 25 hours at 404 GB; with macros it has not been tried.

Tags follow `spec.md`: [Certain] read from a report or a run, [Likely] strong inference, [Guessing] an
estimate.

---

## 1. What you need

| Item | Value |
|---|---|
| Genus | `module load genus/21.14.000` |
| VCS, for the macro check | `module load vcs/2023.12-SP2-1` (Xcelium 23.03 and 24.03 crash at time 0 on this host) |
| ARM kit | `/afs/eecs.umich.edu/kits/ARM/TSMC_22ULL/arm_2023q1`, paths in `flow/tech.tcl` |
| AFS tokens | `kinit`, then `aklog -cell umich.edu -k UMICH.EDU` and `aklog -cell eecs.umich.edu -k UMICH.EDU` |
| Memory | 2 to 5 GB per block run; the chip run peaks at 50 GB |
| Disk | 274 MB for the macro views in `flow/sram/` |

The scripts copy every library, LEF, and RTL file into `/dev/shm` before they start, so a run keeps
going if the AFS tokens expire partway. The macro compilers read AFS the whole time they run.

## 2. Library and corner

| Item | Value |
|---|---|
| Process | TSMC CLN22ULL, 0.8 V domain |
| Standard cells | ARM `sc6p5mcpp140z_base_hvt_c30` r4p0, 6.5 track, HVT only |
| Metal | `1p7m_4x1z1u_utalrdl` |
| Setup corner | `GMT_CORNER=tt` (default since 2026-12-03): `tt_typical_max_0p80v_25c`, for Genus and Innovus. `GMT_CORNER=ss`: `ssg_cworstt_max_0p72v_m40c` for Genus, plus 125 C for Innovus, the slowest with HVT, which every result before 2026-12-03 used (`flow/tech.tcl`) |
| Hold corners | ffg 0.88 V -40 C and 125 C (`flow/mmmc.tcl`, for Innovus) |
| Memories | `rf_sp_hde_svt_mvt` r0p1 (register files) and `sram_sp_hde_svt_mvt` r1p2 (one SRAM) |

## 3. Step 1: the memory macros

```bash
flow/gen_macros.sh
```

```bash
flow/gen_macros.sh gmt_rf256x16 gmt_sp3072x32
```

The first builds all eight; the second rebuilds the named ones. Each macro gets liberty at the five flow
corners, a LEF, a Verilog model, and GDS2 in `flow/sram/<name>/`. These are ARM IP and stay out of
git. The table of macros, what uses each, and how the wrapper drives them is in
`docs/rtl/gmt_sram_1rw.md`.

- `rtl/gmt_sram_1rw.sv` maps each `(WORDS, WIDTH, MASK_W)` to a macro when `GMT_MACROS` is defined,
  as every Genus script defines it. Without it (simulation, Yosys, `GMT_MACROS=0`), and for any shape
  without a macro, the memory is flops.
- A new shape (another `N_PE` or `L1_BANK_BYTES`) needs a line in `gen_macros.sh`, a branch in the
  wrapper, and its name in `MACROS` in `flow/tech.tcl`.
- Check the mapping after any change to the wrapper or the macros:

```bash
tb/sram/run.sh
```

It runs each macro's ARM model against the flops (random reads, writes, partial and empty masks, idle
cycles) and expects `TOTAL MISMATCHES 0`.

## 4. Step 2: blocks

`flow/genus_block.tcl` synthesizes one module and reports its clock: the target period minus the worst
slack on paths that end at a flop or a macro pin. Run it from an empty directory:

```bash
mkdir -p run_pe && cd run_pe
```

```bash
GMT_TOP=gmt_pe GMT_CLK_PERIOD=2.0 GMT_DEFINES=GMT_N_PE=64 GMT_NCPU=48 genus -batch -files ../flow/genus_block.tcl -log genus
```

| Variable | Default | Meaning |
|---|---|---|
| `GMT_TOP` | required | Module to synthesize |
| `GMT_DEFINES` | none | Defines, space-separated; use `GMT_N_PE=64` for the target device |
| `GMT_CLK_PERIOD` | 2.0 | Target in ns. Set it below what the block can reach, so Genus keeps working |
| `GMT_RTL_DIR` | `rtl/` | RTL tree, read through its `filelist.f` |
| `GMT_EXTRA_RTL` | none | More files after the filelist |
| `GMT_OUT` | `./out` | Reports and the database |
| `GMT_NCPU` | all | CPUs |
| `GMT_CLOCK_GATING` | 1 | Insert clock-gating cells from the RTL's enables |
| `GMT_MACROS` | 1 | 0 builds memories as flops |

The blocks that set the chip clock, and their run times on this host [Certain]:

| Block | Variables | Run time |
|---|---|---|
| PE | `GMT_TOP=gmt_pe` | 1 h 41 min |
| L1 behind its request slices | `GMT_TOP=gmt_l1_sliced GMT_EXTRA_RTL=<repo>/flow/gmt_l1_sliced.sv` | About 3 h 20 min |
| AC | `GMT_TOP=gmt_ac` | 27 min |
| `main`'s PE or L1 | add `GMT_RTL_DIR=<main's rtl/>`, with this branch's `rtl/gmt_sram_1rw.sv` copied in | PE 1 h 39 min, L1 3 h 42 min (the whole L1, no slices) |

`flow/gmt_l1_sliced.sv` puts `gmt_l1_inq` in front of `gmt_l1`, wired as `gmt_top` does, so the request
slices are inside the block. Timing `gmt_l1` alone shows the request and ready loop as an input-to-output
path instead.

**Constraints.** Ideal clock with 80 ps transition and 5% setup uncertainty, zero input and output
delay, a `BUF_X2M` driver on inputs, 5 fF on outputs, max fanout 32, max transition 250 ps. Four cost
groups are optimized and reported apart: I2C (input to register), C2C (register to register), C2O,
and I2O.

**Outputs** in `out/`:
- `<top>_{map,opt}_timing_{I2C,C2C,C2O,I2O}.rpt`, the 5 worst paths per group after each stage
- `<top>_opt_paths.rpt`, the 500 worst
- `<top>_opt_area.rpt`, `<top>_opt_gates.rpt` (lists the macro instances), `<top>_opt_clock_gating.rpt`
- `<top>_unresolved.rpt`: must say no unresolved references, or a macro became a black box
- `<top>_opt.db`, the input to step 3

## 5. Step 3: the whole chip, bottom-up

Every PE is the same module: `pe_id_i` is a port, not a parameter. So one PE from step 2 is frozen and
used for all 64.

**3a. Freeze the PE.** About 15 seconds:

```bash
GMT_BLOCK_DB=<step 2 run>/out/gmt_pe_opt.db genus -batch -files <repo>/flow/genus_pe_netlist.tcl -log genus
```

It writes three files to `out/`:
- `gmt_pe_flat.v`: the PE flattened into one module, renamed `gmt_pe_core`, of library cells and
  macros. Flat, so none of its submodules (`gmt_ctrl_core`, `gmt_sram_1rw`) clash with the RTL the AC
  and L1 still use.
- `gmt_pe_wrap.sv`: a `gmt_pe` with the ports of `rtl/gmt_pe.sv` around `gmt_pe_core`. Genus writes
  struct and array ports as separate escaped ports (`\req_o[wdata] `, `\kmode_i[0] `), which the RTL in
  `gmt_pe_array` cannot connect to; the wrapper wires each to its field or element.
- `gmt_pe_flat.defines`: the block run's defines.

**3b. Synthesize the chip.** From an empty directory:

```bash
GMT_PE_DIR=<3a>/out GMT_CLK_PERIOD=3.5 GMT_NCPU=48 genus -batch -files <repo>/flow/genus_chip.tcl -log genus
```

| Variable | Default | Meaning |
|---|---|---|
| `GMT_PE_DIR` | required | Output of 3a |
| `GMT_DEFINES` | `GMT_N_PE=64` | Must equal the PE's (`N_PE` sets the width of `pe_id_i`); the script stops if not |
| `GMT_CLK_PERIOD` | 3.5 | ns. Start from the slowest block |
| `GMT_RTL_DIR` | `rtl/` | RTL for everything but the PE; the same tree the PE came from |
| `GMT_STOP` | none | `elab` stops after elaboration and the constraints, a quick check that the pieces fit |
| `GMT_PHYS_DEF` | none | A floorplan DEF: physical synthesis (3c) |
| `GMT_PHYS_SPATIAL` | 1 | With `GMT_PHYS_DEF`: `syn_opt -spatial`. 0 keeps the physical mapping and a plain `syn_opt` |
| `GMT_OUT`, `GMT_NCPU`, `GMT_CLOCK_GATING` | | As in step 2 |

What it does:
- Reads every RTL file except `gmt_pe.sv`, then the wrapper and the netlist, and elaborates `gmt_top`.
- Marks `gmt_pe_core` preserved and logs `INFO: 64 preserved PE instances`. Genus synthesizes the rest:
  the L1, AC, scheduler, PE array, loop FIFO, loader, CSRs, and AXI.
- Applies the chip constraints of `flow/constraints.sdc` (input and output delay 30% of the period),
  with the period from `GMT_CLK_PERIOD`.
- Writes the step 2 reports for `gmt_top`, plus `gmt_top_opt_pe_boundary.rpt` (the worst paths into
  and out of the PEs, which the block runs timed with zero delay outside), the netlist
  `gmt_top_syn.v`, `gmt_top_syn.sdc`, and checkpoints after `syn_generic` and `syn_map`.

The PE is frozen at its block timing, so a path that fails inside it can only be fixed by rerunning
step 2. Paths that cross its boundary are where the chip can be slower than its blocks.

**3c. Physical synthesis (optional).** Without it, Genus estimates each wire from its fanout
(`Interconnect mode: global` in the reports) and knows nothing of where a cell sits. That misses the
paths that cross the die. The TT chip met 3.5 ns in Genus, yet in Innovus the L1 request handshake
(input queue, store arbiter, 16 banks across 3.4 mm of the strip, and back) failed by 0.68 ns at the
end of global optimization; the rest of placement brought it to −0.014 ns only by upsizing its 95
stages. With a floorplan, Genus times wires from the placement instead:

```bash
# the floorplan, from a netlist of the same RTL (5 min; every innovus_pnr_new.tcl run writes this DEF)
GMT_PNR_STOP=floorplan innovus -batch -files innovus_pnr_new.tcl
# then, with innovus on PATH as well
GMT_PHYS_DEF=<that run>/out/gmt_top_floorplan.def GMT_PE_DIR=<3a>/out GMT_CLK_PERIOD=3.5 GMT_NCPU=48 \
  genus -batch -lic_startup Genus_Synthesis -lic_startup_options Genus_Physical_Opt \
  -files <repo>/flow/genus_chip.tcl -log genus
```

- It runs `syn_generic -physical`, `syn_map -physical`, and `syn_opt -spatial`, which places the design
  in Innovus during optimization.
- It needs the `Genus_Physical_Opt` license. CAEN has 300 seats, valid to 31 July 2027, and Genus
  21.14 checks one out. `syn_opt -spatial` also needs Innovus on PATH; the script stops if it is not.
- `syn_opt -spatial` needs the design set up from an MMMC file. With `read_libs` it asks for a
  limited-access key, `ispatial_single_corner`, and stops (PHYS-1017), after the 7 hours of
  `syn_generic` and `syn_map`. So in this mode the script loads the libraries from a one-view MMMC
  file (`AV_syn`: the same libraries, the QRC deck at the library's temperature) and the constraints
  from its SDC through `init_design`; path groups and `write_sdc` then name the view. Without
  `-spatial` it uses `read_libs` and `read_sdc` on the same SDC, as before.
- The Innovus job of `syn_opt -spatial` takes no script of ours: `invs_postload_script` needs
  another limited-access key (`ispatial_debug_feature`). It gets the top routing layer (M6) from
  Genus but not the bottom one, so its wires may use M1, which `innovus_pnr_new.tcl` does not
  route on: slightly optimistic. It hands Genus a SPEF, so timing after it is from Innovus's
  extraction (`Interconnect mode: placement`).
- `syn_opt -spatial` drops every path group (PHYS-1025); the script defines the four again after it.
- These were found on a small design (a 32-bit multiply-accumulate) on this floorplan, which runs
  every step in about 10 minutes: worth repeating after a change to this mode, before a 15-hour run.
- Genus reads a cut-down copy of the DEF. Innovus writes each guide as a list of every cell under its
  instance, named as in the netlist the floorplan came from, plus 580,115 tap and endcap cells: 527 MB.
  The copy keeps the macros, pins, rows, tracks, regions, and power grid, and gives each guide its
  instance (`<instance>/*`): 109 MB, made in 5 s.
- `read_def` takes 2.5 min. It fixes all 724 macros where the floorplan put them, takes the 81
  guides (64 PEs, 16 banks, the write buffer), and disables ungrouping on their instances to keep the
  guides through optimization.
- Signals route on M2 to M6, as in Innovus. The DEF leaves the 533 I/O pins unplaced, as the
  floorplan does; the Innovus job of `syn_opt -spatial` places them with the cells (Genus sets
  `place_global_place_io_pins` for it), as `innovus_pnr_new.tcl` does.
- Physical mapping alone changes little: on the TT chip it gave +1.8 ps and 0.05% less cell area
  than the plain run's mapping, since Genus stops at the target either way. The placement-based
  timing comes from `syn_opt -spatial`.
- `GMT_STOP=elab` checks the license, the DEF, and Innovus on PATH in about 10 minutes.

## 6. Alternative: the whole chip, flat

`flow/genus.tcl` is the original full-chip script. It reads `./tech.tcl` and `./constraints.sdc`, so
run it from `flow/`:

```bash
cd flow
```

```bash
GMT_DEFINES="GMT_N_PE=64" genus -batch -files genus.tcl -log genus_top
```

- Before running it, check `flow/constraints.sdc`: the working copy has an uncommitted edit that
  hardcodes 5 ns and ignores `GMT_CLK_PERIOD`.
- Outputs: `out/gmt_top_syn.v`, `.sdc`, `.sdf`, and checkpoints after each stage.
- [Guessing] It needs much more time and memory than the bottom-up run. It does not use one PE for all
  64, so it may also give PEs different netlists.

## 7. Reading the results

```bash
flow/summarize_runs.py <run dir> [<run dir> ...]
```

For each run it prints the worst slack per cost group after `syn_map` and `syn_opt`, with the period
it implies and the worst path's ends, then a `CLOCK` line, the area, and the macro counts.

- **CLOCK** is the worse of I2C and C2C. Paths that end at an output (C2O, I2O) are left out, since in
  the chip they continue into another block.
- The 5% uncertainty is of the target, not of the result. A block that misses a 2.0 ns target by 1 ns
  gets 100 ps where a run at its own period would give it 150 ps.
- **Macro minimum period.** Genus does not check it. At this corner it is 922 to 1153 ps for the
  register files and 1734 ps for `gmt_sp3072x32`, the loop FIFO bank (`spec/n22-results.md`).
  Innovus and signoff STA check it.
- **Macro margin pins.** The wrapper ties `ema` to 100, the compilers' 0.8 V default, and Genus times
  the macros at that setting. `ema` 000 reads 20% to 30% faster but with less margin.

## 8. Numbers so far

Slowest corner, at 64 PEs, after `syn_opt` unless noted. Detail and the paths behind each figure are in
`spec/n22-results.md`.

| Block | Branch | `main` |
|---|---|---|
| `gmt_pe` | 3278 ps, 305 MHz | 4430 ps, 226 MHz |
| `gmt_l1` (branch: behind its request slices) | 2974 ps, 336 MHz | 4141 ps, 241 MHz |
| `gmt_ac` | 2980 ps, 336 MHz | not run |
| Whole chip, bottom-up | 4837 ps, 207 MHz (`cur_ctx` fan-out into the PEs) | not run |

## 9. Problems found, and what handles them

| Problem | Handled by |
|---|---|
| The macro compilers' LEF and GDS2 generators (`bifrun`) crash on RHEL 8: a use-after-free that glibc's malloc cache exposes | `gen_macros.sh` mirrors each compiler with a `bifrun` wrapper that sets `GLIBC_TUNABLES=glibc.malloc.tcache_count=0` |
| The SRAM compiler writes only 0.81, 0.9, and 0.99 V corners | `-vmin_assist on` with `-corners` gives the 0.72, 0.80, and 0.88 V corners |
| `rtl/gmt_l1_wcb.sv` failed Genus elaboration (VLOGPT-22, a signal used before its declaration) | Declarations moved; Yosys proves the file equal to the old one |
| `read_db` reloads LEF and QRC files from the block run's staging path, which the run deletes when it finishes | `genus_pe_netlist.tcl` finds the path in the block run's log and recreates it with links while it reads |
| Genus splits struct and array ports of a netlist | The generated wrapper `gmt_pe_wrap.sv` |
| A full 64-PE flat run with flop memories did not finish | Macros, and the bottom-up chip flow |
| Xcelium crashes at time 0 on this host | `tb/sram/run.sh` uses VCS |
| Verilator 4.028 cannot read `rtl/gmt_lint.vlt` or run `run_all.sh`; no Icarus or NumPy | The regression must run on another machine |
| This Yosys is a WebAssembly build: it reads only files under the working directory and has 4 GB | Run proofs from the repo root with relative paths; keep `equiv_induct` off whole designs |

## 10. After synthesis: macro placement in Innovus

`flow/innovus_pnr_new.tcl` places every macro by rule in step 2b, after `floorPlan` and before any
standard cell, with `flow/macro_place.tcl`. The rule follows from the macros and the chip:
- Every macro has its signal pins on its left edge and its supply straps (`VDDCE`, `VDDPE`, `VSSE`)
  across it on M4, and allows only R0, MX, MY, and R180. So macros are stacked in columns on a tile's
  left and right edges, pins facing the tile's logic.
- **Chip layout** (`gmt_top`). A strip down the middle holds the L1: 16 banks in 8 rows of 2, and the
  AC's and loop FIFO's macros at its top. Each side has 8 rows of 4 PE tiles, one 4-PE group (one L1
  port) per row. The PE chain runs down the left side and back up the right, turning at alternate ends
  of each row, so neighbouring PEs share a tile edge, and PE 0 and PE 63 meet the loop FIFO at the top.
  The strip's width is the L1's and the rest of the chip's share of the cell area, or what its macros
  need if that is more.
- **Grid layout** (anything else, such as a block run): one tile per PE, per bank, and one for the rest.
- Each PE and bank gets a soft guide over its tile. Halo: 5 um on the pin edge, 2 um elsewhere, and the
  rows are cut to the same outline so endcaps land at its edge.
- Power, macros. The macros' supply pins go on `VDD` and `VSS`. Their M4 straps run parallel to the
  M6 stripes, so 0.5 um M5 straps cross each macro every 8 um, with vias down to each M4 strap and up
  to M6. (`sroute -connect blockPin` alone took 20 minutes and left 29,664 of 98,182 strap shapes open.)
- Power, cells. The M1 rails end at their rows' ends. Vertical 0.2 um M3 stripes every 30 um tie them
  to the M6 stripes, with stacked vias M1 to M6. The M3 stripes stay out of each macro and its halo,
  and out of the channels between macro columns and the slivers where two halos face each other
  closer than 4 um (stacked macros, macros on either side of a tile edge); the rows there are cut
  too. A rail or stripe piece in those would reach nothing.
- Before this, the rails reached the mesh only through the core ring. Across a 4.8 mm core that is too
  far, and with macros cutting the rows, 104,770 rail pieces between macros reached nothing at all.
  Rails extended to the ring also hopped over the edge macros on M4/M5 and cut their M5 straps.
- The M7 stripes are now 2.0 um wide, the layer's minimum. At 1.0 um, Innovus refused them (IMPPP-135)
  in every run since 2026-11-10, so the mesh had no M7 stripes. Their vias stop at M6: stacked down to
  the M1 rails they would be about 2.4 million stacks, which `addStripe` had not finished after 48
  minutes.

![Proposed macro placement](figures/gmt_macro_layout.png)

The figure is `macro_place.tcl`'s own output on the synthesized chip netlist (`flow/runs/pnr_chip_split`,
12.8 M cells): core 4777 x 4777 um, sized for 65% utilization (69.9% once the macros' halos and cut rows
are taken out). The strip is 495 um, what its macros need; its share of cell area would give 462 um.
PE tiles 535 x 597 um, bank tiles 248 x 571 um. The run to `GMT_PNR_STOP=floorplan` takes 7 min 23 s
and 18 GB; `verifyConnectivity` on `VDD` and `VSS` finds no problems.

To check the floorplan before the long steps, stop after it:

    cd flow
    GMT_PNR_STOP=floorplan innovus -batch -files innovus_pnr_new.tcl

| Variable | Default | What it does |
|---|---|---|
| `GMT_PNR_STOP` | none | `floorplan`: stop after the macros and power grid, save `out/<top>_floorplan.enc` |
| `GMT_CORE_UTIL` | 0.65 | utilization the core is sized for |
| `GMT_CORE_SIZE` | none | `"<w> <h>"` core size in um, instead |
| `GMT_MACRO_LAYOUT` | auto | `chip`, `grid`, or `auto` (chip if the design has 4 PEs per L1 bank) |
| `GMT_MACRO_HALO` | `"5 2"` | halo on the pin edge and on the other edges, um |

It writes `out/reports/macro_place.rpt` (the tiles, then every macro's box and orientation),
`out/<top>_floorplan.def` for physical synthesis (step 3c), and with `GMT_PNR_STOP=floorplan`,
`floorplan_pg_conn.rpt` and `floorplan_check.rpt`. It stops with an error if a
macro is unplaced, outside the core, or overlapping another, or if a tile's macros do not fit.

Tested on a skeleton `gmt_top`: the 724 macros under their real instance names, at 4820 x 4820 um. All
724 placed and fixed, no overlaps, guides and row cuts accepted. `verifyConnectivity` on `VDD` and
`VSS` finds no problems: no floating wire, no unconnected macro supply pin. The floorplan run, power
grid included, takes 4 min 46 s (rails 13 s, M3 stripes 1 min 19 s). `innovus_pnr_new.tcl` now also sets
`init_design_uniquify 1`: the bottom-up chip netlist instantiates one `gmt_pe_core` 64 times, and
Innovus warns (IMPECO-560) that optimization needs a unique netlist.

## 11. Not done

1. **Place and route of the chip.** The chip netlist is floorplanned, macros placed and power grid
   connected; no cell placement, clock tree, or routing has run. Innovus warns (IMPCTE-290, 2,520
   times) that cells such as `BUF_X2M_A6P5PP140ZTH_C30` are missing from the libraries of the hot and
   hold views, so those views need their libraries checked before timing is trusted there.
2. **Other corners.** Every figure here is at ssg 0.72 V -40 C. The typical corner is faster. [Likely]
3. **Wire delay.** No placement, so no wires. The macros are large (the L1 data macro is 60.6 x 206.0 um)
   and spread the logic, so placed paths will be longer. [Likely]
4. **The regression** on this branch's RTL, on a machine with the tools for `run_all.sh`.
