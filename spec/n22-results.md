# TSMC N22: clock with memory macros

Status: branch `rtl/split-e1` | Measured 2026-12-02 | Genus 21.14, TSMC CLN22ULL |
Related: `pe64-results.md` (ASAP7, Yosys), `docs/rtl/gmt_sram_1rw.md` (the macros)

**Summary.** At 64 PEs the branch's blocks time at 305 MHz, set by the PE (3278 ps), with the L1 at
2974 ps and the AC at 2980 ps. `main`'s PE is 4430 ps (226 MHz) and its L1 is 4141 ps (241 MHz), so
the branch is at least 1.35x faster (`main`'s AC was not run, and the branch changed it). On ASAP7 the chip
clocks differed by 2.25x (483 against 215 MHz): the macros move every memory read into the stage that
uses its data, 600 to 770 ps of it. Every memory is now an ARM macro (724 at 64 PEs, 4.05 mm2), so
these are the first N22 timings with real memories. They are block timings at the slowest setup corner, ssg 0.72 V -40 C, before placement, and
are not comparable with the ASAP7 typical-corner figures in `pe64-results.md`. The whole chip, timed
bottom-up, is **4837 ps (207 MHz)**, slower than any block: its 500 worst paths all start at the
array's context-select register (`cur_ctx_o`), fan out into the PEs, and end at the bundle counter, the
fault PC and code, and the scratchpad macros' addresses. No block run checks these paths (Section
"Whole chip").

Tags follow `spec.md`: [Certain] read from a report or a run, [Likely] strong inference, [Guessing] an
estimate. All [Certain] unless tagged.

## Setup

| Item | Value |
|---|---|
| Tool | Cadence Genus 21.14, `flow/genus_block.tcl` |
| Cells | ARM `sc6p5mcpp140z_base_hvt_c30` r4p0, HVT only |
| Corner | `ssg_cworstt_max_0p72v_m40c`, the slowest for setup with HVT (`flow/tech.tcl`) |
| Memories | ARM macros from `flow/gen_macros.sh`, `GMT_MACROS` defined; liberty at the same corner |
| Config | `GMT_N_PE=64`, 2 contexts, the RTL defaults |
| Clock | Ideal, 80 ps transition, setup uncertainty 5% of the period |
| I/O | 0 ps input and output delay, `BUF_X2M` driver, 5 fF load |
| Design rules | Max fanout 32, max transition 250 ps |
| Steps | `syn_generic`, `syn_map`, `syn_opt`, clock gating on |
| Figure | Target period minus the worst slack on paths that end at a flop or a macro pin (cost groups I2C and C2C) |

Targets: 2.0 ns for the branch, 4.0 ns for `main`. A loose target lets Genus stop early, so a positive
slack gives a slightly pessimistic period. The uncertainty is 5% of the target, not of the result, so
a block that misses its target gets less margin than a run at its own period would give it: about 50
ps for the branch at 3 ns, 40 ps for `main` at 4.8 ns.

**Why blocks.** A flat 64-PE `gmt_top` does not finish: the 2026-11-18 run, with flop memories, was
stopped after 25 hours in `syn_opt` at 404 GB. Its map stage put `main` at about 6.05 ns (165 MHz).
The blocks are the ones that set the clock on ASAP7 (`pe64-results.md`):
- `gmt_pe`
- `gmt_l1` behind its request slices (`flow/gmt_l1_sliced.sv`, which wires `gmt_l1_inq` in front of
  `gmt_l1` as `gmt_top` does)
- `gmt_ac`

## What the macros cost

Each macro's own timing at this corner, with the margin pins at the compilers' 0.8 V defaults, which the
wrapper ties (`ema` 100, `emaw` 01). Clock to `q` is at an 80 ps clock edge and 2.5 fF; the minimum
period is the macro's own cycle-time limit, from its liberty.

| Macro | Clock to `q` (ps) | Minimum period (ps) | At `ema` 000, `emaw` 00 (ps) |
|---|---|---|---|
| `gmt_rf256x128wm` (L1 data) | 749 | 1059 | 573, 874 |
| `gmt_rf64x64wm` (L1 tags) | 554 | 922 | 433, 795 |
| `gmt_rf512x32wm` (SPM) | 769 | 1135 | 553, 916 |
| `gmt_rf256x64` (PE control code) | 667 | 1033 | 499, 854 |
| `gmt_rf32x128` (compute code) | 600 | 928 | 484, 803 |
| `gmt_rf256x16` (LUT) | 627 | 1013 | 461, 836 |
| `gmt_rf512x64` (AC control code) | 767 | 1153 | 559, 934 |
| `gmt_sp3072x32` (loop FIFO) | 892 | 1734 | 701, 1383 |

- Genus times the macros at the tied margin setting: the AC's worst path below uses 767 ps, the `ema`
  100 figure.
- **The loop FIFO bank caps the clock at 1734 ps (577 MHz)** at this corner, whatever the logic does,
  and the register files at 1153 ps (867 MHz). Genus does not check a macro's minimum period against the
  clock; Innovus and signoff STA do.
- A path from a macro's `q` back into a macro costs about 1.1 ns before any logic: clock to `q`, the
  address setup (252 ps on `gmt_rf512x64`), and the 5% uncertainty. On flops the same cycle held the
  read mux instead.
- `ema` 000 is 20% to 30% faster but has less read margin. [Guessing] It needs the compiler's guidance
  on which `ema` holds at 0.72 V before it can be used.

## Clock by block

| Block | Map stage | After `syn_opt` | Slowest path |
|---|---|---|---|
| `gmt_pe` | 3599 ps, 278 MHz | **3278 ps, 305 MHz** | Tied: LUT macro `q` through ALU C into ACCR, and SPM macro `q` into the E1a multiplier |
| `gmt_l1` behind its request slices | 3470 ps, 288 MHz | **2974 ps, 336 MHz** | A request slice's valid, the store pick and WCB line match, into the WCB's per-entry idle state (`eidle`) |
| `gmt_ac` | 3217 ps, 311 MHz | **2980 ps, 336 MHz** | Control-code `q`, branch decision, next fetch address, back into the control code |
| `main`, `gmt_pe` | 4834 ps, 207 MHz | **4430 ps, 226 MHz** | SPM macro `q` (773 ps), through a CU's FP16 multiplier, into `e2_x` (the unsplit E1) |
| `main`, `gmt_l1` | 4594 ps, 218 MHz | **4141 ps, 241 MHz** | The store round-robin pointer, the store pick and WCB line match, into a WCB entry's byte strobes (`estrb`) |

**`gmt_ac`.** 2980 ps (336 MHz) after `syn_opt`, from 3217 ps at the map stage. The worst path is the
fetch loop of `gmt_ctrl_core`:
- Context 1's `gmt_rf512x64` drives a bundle at 768 ps.
- 1859 ps of logic, 20 gates: the bundle picked by `cur_ctx_i`, its branch opcode and register fields,
  the register-file read, a 32-bit compare (`taken`) or the REP count test (`rep_skip`), and the select
  of `fetch_a` between `pc` and `pc + 1`.
- `fetch_a` enters context 0's macro (both contexts share it) with 252 ps of setup, plus 100 ps
  uncertainty.

So a branch is decided in the same cycle its bundle leaves the macro. Other figures: input to register
2492 ps (from `cur_ctx_i`, the same path), register to output 2630 ps (to `halt_o`). Area: 24,872
cells, 43,945 um2, of which the 2 control-code macros are 21,590 um2. [Likely] `gmt_pe` has the same
loop, since its control engine is the same `gmt_ctrl_core` with a 256-word macro.

**`gmt_pe`.** 3278 ps (305 MHz) after `syn_opt`, from 3599 ps at the map stage, at a 2.0 ns target:
1.35x `main`'s PE, against 2.4x on ASAP7. The five worst paths all have the same slack:
- LUT macro `q` (629 ps), the LUT data into `x`, ALU C, into ACCR (`gmt_cu` E2). With flop memories the
  LUT data came from the wrapper's output flop, so E2 began at a flop's delay, not a macro read.
- SPM macro `q` into the E1a multiplier product (`e1b_mp`).

The macros moved each memory read from the end of one stage to the start of the next, so the branch's
gain shrank: the read now costs 600 to 770 ps of the stage that uses the data. Input to register is
3071 ps (`cur_ctx_i` into E2's registers). Area: 189,655 cells, 209,112 um2, of which the macros are
48,696 um2; 25% more than `main` at the same macros, since a 2.0 ns target pushes Genus to upsize.

**Tried and reverted: the LUT path as one AND-OR level.** `gmt_lut` picks the context
(`q[cur_ctx_i]`), and `gmt_cu` then picks between the LUT data and `e2_x`, and between one lane and
two. The trial passed every context's data to the CU and made each bit of `x` one AND-OR of its
sources, with the selects decoded off the data path. Yosys proved it equal to the RTL (48,038 of 48,038
points in the PE, SRAMs as black boxes). It bought nothing: 3283 ps against 3278 ps, with 1.8% more
cell area. The LUT path left the top five, and the paths at the same slack replaced it: SPM `q` into
the E1a multiplier product, LUT `q` into writeback (`wb_z1`), and the control code into the register
file. [Likely] Genus already merges those muxes. The RTL is back as it was; the run is
`flow/runs/split_pe_lutsel`.

**`main`, `gmt_pe`.** 4430 ps (226 MHz) after `syn_opt`, from 4834 ps at the map stage, at a 4.0 ns
target. The worst path starts at an SPM macro (773 ps), goes through operand select and a CU's FP16
multiplier, and ends in `e2_x`: the single E1 stage that the branch splits. Input to register is
4292 ps, from `cur_ctx_i` into `e2_x`. Area: 148,379 cells, 167,908 um2, of which the 10 macros are
48,696 um2.

**`main`, `gmt_l1`.** 4141 ps (241 MHz) after `syn_opt`, from 4594 ps at the map stage, at a 4.0 ns
target. The worst path starts at the store round-robin pointer (`st_rr`). It goes through 67 gates in
3762 ps: the round-robin pick among the requesters' stores, the WCB line match (from 1649 ps), and into one entry's byte
strobes (`estrb`). This is the same pick-and-match shape as the branch L1's worst path, which the branch
cut down by putting the requests behind slices. The other groups meet 4.0 ns: input to register
3999 ps (a request into a bank's stage-1 write data), register to output 4000 ps (`wr_bytes_o`), input
to output 3738 ps (request to `req_ready_o`). So the L1 is not what holds `main` back: its PE is,
289 ps slower. Area: 632,479 cells, 1,410,955 um2 of cells, of which the 80 macros (64
`gmt_rf256x128wm`, 16 `gmt_rf64x64wm`) are 862,025 um2.

## Checks behind these numbers

- `tb/sram/run.sh` simulates each macro's ARM Verilog model against the flop wrapper under random reads,
  writes, partial and empty masks, and idle cycles: 0 mismatches over about 8000 reads per macro. Two
  mutants, a flipped mask polarity and a missing `cen` guard, are caught. It uses VCS: Xcelium 23.03
  and 24.03 crash at time 0 on any design on this host.
- The wrapper's flop branch is proven equal to the wrapper before the macros (Yosys `equiv_induct`), so
  simulation and the regression are unchanged.
- `gmt_l1_wcb.sv` moved two declarations so Genus accepts it (VLOGPT-22, `op_oh` used before declared).
  Yosys proves it equal to the old file: 7244 of 7244 points.
- Every run's `check_design` reports no unresolved references, so no macro became a black box.
- Not run here: the full regression. This host has Verilator 4.028 (too old for `run_all.sh`), no Icarus,
  and no numpy, so it needs another machine before the branch merges.

## Caveats

- Block timings with zero input and output delay. Paths between blocks are checked only in the chip
  run, and they set its clock (Section "Whole chip").
- No placement, so no wire delay. The macros are large (the L1 data macro is 60.6 x 206.0 um) and 724
  of them spread the logic out, so placed paths will be longer. [Likely]
- One corner, the slowest. The typical corner (`tt_typical_max_0p80v_25c`) is faster. [Likely]
- No place and route yet. `flow/innovus_pnr_new.tcl` now places the 724 macros by rule
  (`flow/macro_place.tcl`, `docs/synth-tsmcn22.md` Section 10); on the chip netlist the floorplan and
  power grid check clean, and nothing is placed or routed yet.
- `flow/constraints.sdc` still has a 5 ns clock and has an unrelated uncommitted change; the block runs
  set their own constraints inline.

## Reproduce

Needs AFS tokens for the ARM kit. Build the macros once, then run each block from an empty directory:

```sh
flow/gen_macros.sh
module load genus/21.14.000
mkdir -p run_pe && cd run_pe
GMT_TOP=gmt_pe GMT_CLK_PERIOD=2.0 GMT_NCPU=48 GMT_DEFINES=GMT_N_PE=64 \
  genus -batch -files ../flow/genus_block.tcl -log genus
```

- The L1: `GMT_TOP=gmt_l1_sliced GMT_EXTRA_RTL=<repo>/flow/gmt_l1_sliced.sv`.
- The AC: `GMT_TOP=gmt_ac`.
- `main`: `GMT_RTL_DIR=<main's rtl/>` with this branch's `rtl/gmt_sram_1rw.sv` copied in, and
  `GMT_CLK_PERIOD=4.0`.
- `GMT_MACROS=0` builds the memories as flops instead.
- Reports go to `out/`: `<top>_{map,opt}_timing_{I2C,C2C,C2O,I2O}.rpt`, `<top>_opt_area.rpt`,
  `<top>_opt_gates.rpt`, which lists the macro instances.

The macro check: `tb/sram/run.sh`, expect `TOTAL MISMATCHES 0`.

## Whole chip

Bottom-up: every PE is the same module (`pe_id_i` is a port), so one PE is synthesized as a block,
frozen, and preserved 64 times while Genus builds the rest of `gmt_top` from RTL. Timing then covers
the paths between blocks, which no block run checks. Three steps, each from an empty directory:

```sh
# 1. The PE as a block (as above), at the chosen period
GMT_TOP=gmt_pe GMT_CLK_PERIOD=2.0 GMT_DEFINES=GMT_N_PE=64 genus -batch -files <repo>/flow/genus_block.tcl -log genus
# 2. Freeze it: about 15 seconds
GMT_BLOCK_DB=<step 1>/out/gmt_pe_opt.db genus -batch -files <repo>/flow/genus_pe_netlist.tcl -log genus
# 3. The chip around it
GMT_PE_DIR=<step 2>/out GMT_CLK_PERIOD=3.5 genus -batch -files <repo>/flow/genus_chip.tcl -log genus
```

- Step 2 writes `gmt_pe_flat.v`, one flat module `gmt_pe_core`, and `gmt_pe_wrap.sv`, a `gmt_pe` with
  the RTL's ports around it. Genus splits struct and array ports into escaped ports (`\req_o[wdata] `,
  `\kmode_i[0] `) that the RTL cannot connect to; the wrapper wires each to its field or element.
- Step 3 checks that its defines equal the PE's, since `N_PE` sets the width of `pe_id_i`. It takes the
  constraints of `constraints.sdc` (I/O delay 30% of the period) with the period from `GMT_CLK_PERIOD`,
  and writes `gmt_top_syn.v`, `.sdc`, the usual timing reports, and `gmt_top_opt_pe_boundary.rpt`,
  the worst paths into and out of the PEs. `GMT_STOP=elab` stops after elaboration as a quick check.
- For `main`, give steps 1 and 3 `GMT_RTL_DIR=<main's rtl/>`.
- **Result** (`flow/runs/chip_split`, the branch at 3.5 ns with `split_pe` frozen, RTL before the
  rebase onto `main`): worst path **4837 ps (207 MHz)**, 1337 ps over, with 201,841 failing paths
  (map stage: 5051 ps). 64 preserved PE instances, no unresolved references, no undriven pins.
  Inputs to registers 1861 ps, registers to outputs 1570 ps; clock-gating enables meet. 12.8 M cells,
  797 k flops, 14.8 mm2 of cell area with the macros. 7 h 54 min: generic 1 h 27 min, map 2 h 8 min,
  `syn_opt` 2 h 54 min, reports and netlist the rest.
- The worst path starts at the array's `cur_ctx_o` register, crosses 1.9 ns of buffers and inverters
  inside PE 37's frozen netlist that fan the context select out, then PE 36's issue logic out of its
  `bundle_o` port, then the adder that counts the 64 PEs' bundles (`bund_c`,
  `rtl/gmt_pe_array.sv:174`) into `bund_q`. The 500 worst paths all start at `cur_ctx_o`, and end at:

  | End | Slack at 3.5 ns | Path |
  |---|---|---|
  | `bund_q`, the bundle count | -1337 ps | 4837 ps |
  | `pc_q`, the fault PC | -1298 ps | 4798 ps |
  | `code_q`, the fault code | -1210 ps | 4710 ps |
  | a PE's scratchpad macro address | -1010 ps | 4510 ps |
- Why the block runs missed it: the PE's clock figure (3278 ps) counts only register-to-register
  paths. Its paths from `cur_ctx_i` were already 2923 ps with no input delay (input-to-register slack
  -1071 ps at 2.0 ns), and in the chip a register drives that input. `syn_opt` cannot shorten the
  part inside the frozen PE, which alone reaches 3422 ps on the worst path.
- With every path from `cur_ctx_o` set false (the same database, `flow/runs/chip_split_probe`), the
  chip is **3837 ps (261 MHz)**. What comes next:

  | Start | End | Path |
  |---|---|---|
  | the loader's `mem_size` (window configuration) | `pc_q`, through each PE's window check and fault | 3837 ps |
  | the same | `code_q`, the fault code | 3749 ps |
  | a PE's store-queue state | `bund_q`, the bundle count | 3609 ps |
  | the AC's instruction macros | every PE's `link_mem` (285 of the worst 300 paths) | 3592 ps |

  So the PE status the array reduces (fault PC and code, bundles) sets the chip after `cur_ctx`; with
  those registered too, the AC's broadcast to the 64 PEs sets it, about 3.6 ns (278 MHz) before
  placement. [Likely]
- Fixes, not made: give each PE its own copy of the `cur_ctx` register so its fan-out starts inside
  the PE; that covers all four ends. It changes when a PE sees a context switch, so it needs the
  switch rules checked. Registering `bundle_o` and the fault outputs before the array's reductions
  alone would leave the scratchpad path at 4510 ps; both together give about 3.6 ns. [Likely]
