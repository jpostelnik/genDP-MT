# GenDP-MT Synthesis Optimizations

Status: PD2 in `flow/genus.tcl`, not yet run; S2, S3, S8 applied to RTL defaults 2026-11-18;
PD6 on branch `rtl/split-e1` 2026-11-29, cycle cost measured, clock gain not; PD1 and S1 on the same
branch 2026-12-02; the rest proposals | Source: Genus reports of 2026-11-10

**Summary.** The first synthesis put 15.4 mm2 and 404 mW into a design that `spec.md` Section 12.4
estimates at about 3 mm2. Nearly all of it comes from one cause: every `gmt_sram_1rw` was built from
flops instead of SRAM macros. The 15 ns clock is the constraint that was given, not the design's
limit. PD1 to PD6 below fix area and power first, then find and shorten the real critical paths.
Section 6 covers what changes at `N_PE = 64`, where the memories grow to 2 MB.

**Since 2026-11-15.** PD1 cannot be done on this kit: the ARM SRAM compilers produce liberty and
Verilog, but their LEF and GDS generators fail, so no macro can be placed (`flow/tech.tcl`).
[Certain] that the setup says so. Memories stay as flops, which makes PD2 and the bit reductions
(S2, S3) the main levers. PD2 is now in `flow/genus.tcl`. S2, S3, and S8 are the RTL defaults.

**Since 2026-12-02.** PD1 and S1 are done on branch `rtl/split-e1`. The generators' crash was a
use-after-free in `bifrun` that RHEL 8's malloc cache exposes; `flow/gen_macros.sh` turns that cache
off for it and compiles every memory into an ARM macro with liberty, LEF, Verilog, and GDS2. At 64 PEs
that is 724 macros, 8.19 Mbit, 4.05 mm2, against about 19.7 mm2 as flops. [Certain] The small
memories use the register-file compiler, so nothing stays as flops (`docs/rtl/gmt_sram_1rw.md`).

Tags follow `spec.md`: [Certain] means read in a report or the RTL, [Likely] means strong inference,
[Guessing] means an estimate that may be wrong. "Spec N.N" means a section of `spec.md`.

---

## 1. What was run

| Item | Value |
|---|---|
| Tool | Cadence Genus 21.14 |
| Configuration | `N_PE = 16`, `N_CTX = 2` |
| Clock | 15 ns (66.7 MHz), 750 ps uncertainty |
| Corner | `ssg_cworstt_max_0p72v_m40c` |
| Library | TSMC N22, cells `*_A6P5PP140ZTH_C30` |
| Clock tree | Ideal (before clock tree synthesis) |
| Interconnect | Global; physical-library area |

## 2. Measured

All [Certain], read from the area, power, and timing reports.

| Item | Value |
|---|---|
| Area | 15.39 mm2: 11.46 cells, 3.94 nets |
| Area by block | PE array 7.52, L1 7.02, loop FIFO 0.61, AC 0.21 mm2 |
| Cells | 10.2 million, of which 4.59 million flops on the clock net |
| Area per memory bit | 2.40 um2 in L1 data, SPM, and loop FIFO |
| Power | 404 mW: registers 370, logic 34, memory 0, clock 0 |
| Register internal power | 353 mW, 87% of the total |
| Leakage | 0.14 mW, 0.03% of the total, at -40 C |
| Worst setup slack | 0 ps; the 10 worst paths are within 1 ps |

## 3. What it means

- **Memories were built from flops.** Every `gmt_sram_1rw` was synthesized from its behavioral
  model: memory power is 0 and a bit costs 2.40 um2, which is flop density. [Certain] The spec 13.5
  memories total 4.39 Mbit (536 KB, as spec 12.4 assumed). At that density they are about 10.5 of
  the 11.46 mm2 of cells, and 96% of the flops. [Likely] Memories inside a PE are flattened in the
  report, so this share is computed, not read.
- **Idle flops burn the power.** 353 mW over 4.59 million flops at 66.7 MHz is 1.15 fJ per flop per
  cycle: the clock pin of a flop that toggles every cycle whether or not it is written. No clock
  gating was inserted: the 2026-11-10 script had none. [Certain]
- **The power total is not a sign-off number.** Clock power reads 0 only because the clock is ideal;
  a real tree to 4.6 million sinks adds to it. [Likely] The report does not state its activity
  source. [Certain]
- **15 ns is the constraint, not the limit.** The worst paths all sit within 1 ps of zero slack and
  are built from ripple-carry adders: 10 chained half adders on path 1, an 18-stage carry chain on
  path 3. [Certain] Genus picks small, slow adders when the clock allows it, so this run does not
  show the minimum period. [Likely]
- **The library is the slowest variant.** It is the high-threshold `sc6p5mcpp140z_base_hvt_c30`
  library, 6.5 tracks tall (`flow/tech.tcl`). [Certain] Leakage is 0.03% of power, so
  high-threshold cells buy almost nothing here. [Certain]

## 4. Paths that will stay long

Fast adders shorten these paths but do not remove their structure. [Certain] for the paths;
[Likely] that they stay critical.

| Path | Starts at | Through | Ends at | Cells |
|---|---|---|---|---|
| 1 | `e1_first` in `gmt_comp_ctrl` | Operand select (SPM read or held value), CU FP16 multiply, round, E1 result select | `e2_x` in `gmt_cu` | 121 |
| 3 | `cur_ctx` in `gmt_pe_array`, one flop driving every PE | The context's stream base, PACK16 halving, `win_ok` add and compare, WINDOW, commit | LUT enable | 99 |

- Path 1's operand select also takes SPM read data. Once the SPM is a macro (PD1), macro access
  time replaces flop clock-to-Q on that input, which can make the path longer. [Likely]
- Spec 13.5 predicted the ACCR loop, register file read, and I32 multiply as critical. This run
  reached none of them, but 15 ns was loose enough that this is not yet evidence either way.

## 5. Optimizations

Ordered by expected gain. "Setup" means the physical setup alone; spec 13.5 gives it these
choices. "RTL" means a microarchitecture change with no ISA change.

| ID | Change | Where | Expected effect | Cost |
|---|---|---|---|---|
| PD1 | Map the wrappers onto N22 SRAM macros. **Done on `rtl/split-e1`:** 724 macros, 4.05 mm2 at 64 PEs | Setup, `gmt_sram_1rw` | Cells 2.7 to 3.1 mm2 instead of 11.46; about 4 million fewer flops [Guessing] | Macro output must hold like the wrapper |
| PD2 | Insert clock gating from existing enables. **In `flow/genus.tcl`, not yet run** | Setup | Removes most idle-flop clock power; some area [Guessing] | None in RTL |
| PD3 | Sweep the clock, allow lower-threshold cells, report leakage hot | Setup | Finds the real minimum period | Synthesis runs |
| PD4 | One final `cur_ctx` and `freeze` flop per PE | RTL, `gmt_pe_array` | Removes the all-PE fanout from path 3 | 15 flops per bit at 16 PEs |
| PD5 | Precompute window headroom per context | RTL, `gmt_pe` | Takes the room subtraction out of path 3 | 2 registers per context per stream |
| PD6 | Split E1. **On branch `rtl/split-e1`, not merged** | RTL, `gmt_cu`, `gmt_comp_ctrl` | Cuts path 1 at the multiplier output | Measured: 0% to 2.6% more cycles, 7.8% on Chain |

### PD1, memory macros

- **Done 2026-12-02,** at 64 PEs: `docs/rtl/gmt_sram_1rw.md` has the macros, `flow/gen_macros.sh`
  builds them. The plan below was written at 16 PEs and is kept for the reasoning.
- With `GMT_MACROS` defined, `gmt_sram_1rw` picks a vendor macro by `WORDS`, `WIDTH`, and
  `MASK_W`. Without it, the behavioral model stays, so simulation and the regression do not change.
- Macro shapes at `N_PE = 16`:

| Words x bits | Write mask groups | Instances | Mbit | Used by |
|---|---|---|---|---|
| 1024 x 128 | 16 (bytes) | 16 | 2.10 | L1 data |
| 512 x 64 | 1 | 34 | 1.11 | PE and AC control code |
| 512 x 32 | 2 (halfwords) | 32 | 0.52 | SPM |
| 3072 x 32 | 1 | 2 | 0.20 | Loop FIFO banks |
| 256 x 64 | 4 (ways) | 4 | 0.07 | L1 tags |

- The LUT (256 x 16, 64 instances) and compute code (32 x 128, 32 instances) are 0.39 Mbit in
  small pieces, where macro periphery cancels most of the saving. [Likely] Use a register-file
  compiler if the setup has one; otherwise keep them as flops and rely on PD2.
- The L1 tag width depends on `N_PE`: 256 x 56 at 64 PEs.
- The wrapper holds read data until the next read, across writes and idle cycles. A macro whose
  output changes on a write, or is undefined while disabled, needs a hold register in the wrapper.
  Check this by simulating the vendor's model against the wrapper, not from the datasheet alone.
  Done: the ARM macros hold `q` on a write and while disabled, so no hold register was needed;
  `tb/sram/run.sh` compares every macro's model against the flops. [Certain]
- Estimate: 4.0 Mbit at 0.2 to 0.3 um2 per bit is 0.8 to 1.2 mm2, against about 9.6 mm2 as flops.
  Adding the small memories as flops (0.94 mm2) and the remaining logic (about 0.92 mm2) gives 2.7
  to 3.1 mm2 of cells, in line with spec 12.4. [Guessing]
- Every later report must show macro instances and nonzero memory power. A report without them was
  synthesized from the behavioral model.

### PD2, clock gating

- Spec 13.5 forbids clock gating in RTL, and that rule stays. The setup inserts integrated
  clock-gating cells (ICGs) from enables the RTL already has, such as `en_i` in the wrapper and
  `e1_adv_i` on the E1 to E2 register.
- **Applied in `flow/genus.tcl`, 2026-11-18, not yet run.** `lp_insert_clock_gating` is set before
  elaboration. Genus picks the ICG cell from the library unless `GMT_ICG_CELL` names one, and logs
  the library's ICG-named cells. `GMT_CLOCK_GATING=0` turns it off for a before-and-after run.
  `report_clock_gating` goes to `out/<top>_syn_clock_gating.rpt`.
- Without PD1 this matters more. Each memory row is written by one decoded enable, so its flops
  share one ICG, and nearly every row is idle in a given cycle. [Likely]
- **Area should fall too.** An enable flop without gating needs a mux that feeds its output back;
  an ICG replaces those muxes, one per group. [Likely] How much of the 2.40 um2 per bit that is,
  this run will show. [Guessing]
- **Check after the run:**
  - The clock-gating report shows most of the 4.59 million flops gated. If it gates none, the log's
    ICG cell list is the first place to look: the library must mark a cell as a clock gate.
  - Register internal power falls well below 353 mW. The power report still has no stated activity
    source, so this is a vectorless estimate; a SAIF from an RTL run would make it a real number.
  - The clock tree is not modeled until clock tree synthesis, and the ICGs then sit inside it. CCOpt in
    `flow/innovus_pnr_new.tcl` handles ICGs it finds in the netlist; no change there.

### PD3, the real minimum period

- Rerun at 10, 5, 3, and 2 ns at the same corner. Record worst slack, area, and the worst path at
  each point.
- Allow the standard- and low-threshold variants of the same library, with leakage power as an
  optimization cost, so low-threshold cells go only where timing needs them.
- Report leakage at a fast, hot corner such as 125 C. The -40 C figure above is near the minimum.
- Rerun after PD1, because macro access and setup times enter paths that today start and end at
  flops.
- GenDP expected 2 GHz in 28 nm (spec 2.1). A first target of 1 to 2 ns at this slow corner is
  reasonable. [Guessing]

### PD4, `cur_ctx` and `freeze` fanout

- `gmt_pe_array` already uses the 2-stage tree spec 13.5 allows, but its second stage is one flop
  driving every PE. [Certain] Give each PE its own second-stage flop.
- Latency stays 2 cycles, so `SWITCH_LAT` does not change.
- Synthesis merges equivalent flops by default, so the setup must keep these apart.

### PD5, window headroom

`win_ok` in `gmt_pe.sv` already checks `len <= room`, where `room = (mem_base + mem_size - base) / 4`
is the number of words left between the base and the window top. With PACK16 it checks
`len <= 2 * room`, because `ceil(len / 2) <= room` exactly when `len <= 2 * room`. But it still
computes `room` in the same cycle a config bundle writes a length, behind the `cur_ctx` mux, and
WINDOW then gates commit and the LUT and SPM enables. Instead, whenever a stream base or the task
window is written, register two values per context and stream:

- `base_ok = (base >= mem_base) && (base <= mem_base + mem_size)`
- `room` as above

The length check is then `len == 0 || (base_ok && len <= room)`: one compare after the context
mux, with no subtraction.

- A bundle that writes a base and its length together needs a bypass. [Likely]
- **Overflow bug, fixed 2026-11-15.** The old check added `4 * len[30:0]` to the base in 33 bits
  and halved PACK16 lengths in 32 bits. Lengths of 2^31 and up, lengths above 2^30 with a high base,
  and a PACK16 `WR_LEN` of 0xFFFFFFFF all passed, and the stream then read or wrote outside the
  window. The same function in `gmt_ac.sv` let HS and TS do the same. [Certain] The only per-access
  check is a simulation assertion, so in silicon one context could reach another's memory.
  - The fixed `win_ok` (above, in both files) matched exact arithmetic on 4 million random and
    edge vectors; the old one failed 324905 of them.
  - `sw/test_rtl.py` now faults SQ read, SQ write, PACK16 write, and HS with large lengths. All four
    failed on the old RTL and pass on the fixed one.

### PD6, splitting E1

Spec 13.5 already makes compute depth non-architectural. Two ways to split:

- **Every operation.** E1a does operand select, ALU A and B, and the multiplier array. E1b does FP16
  normalize and round, the I32 multiply's final add, and result select. With the E2 to E1 bypass, a
  dependent bundle then issues 3 cycles after its producer instead of 2.
- **MUL only.** Multiply takes 2 cycles behind an interlock, as spec 13.5 already allows for I32
  multiply. Other operations keep the 2-cycle distance.

**Built 2026-11-29 on branch `rtl/split-e1`:** every operation goes through E1a and E1b, but only the
multiplier reads its operands in E1a. [Certain] for what follows unless tagged.

- **Where the cut is.** `gmt_mul` and `gmt_f16_mul` each split into a product half (`_pp`, E1a) and a
  round half (`_rnd`, E1b), with the old module kept as the two back to back. E1a selects all six
  operands and runs the product arrays on in0 and in1. The E1a to E1b register holds the raw products
  (64 bits for the integer multiplier, 33 per FP16 lane), the slot, and all six operands. E1b runs
  ALU A, ALU B, the multiplier round, the LUT index and read, and the `x` select. E1b is the only stage
  that holds.
- **Two bypasses from WB.** One into E1a operand select, one into the E1b operands. A bundle that
  multiplies a result issues 3 cycles after its producer; any other reader issues 2 cycles after, as
  before the split. ACC0 and ACC1 are read again in E1b. ACCR as `y` is still read in E2, so the MAC
  rate is unchanged.
- **Interlock in two places.** Issue checks only multiplier inputs, against the bundles in E1a and E1b.
  Other operands are checked when a bundle leaves E1a: it waits while the bundle in E1b writes one of
  them (`e1_wait`). Issue alone cannot cover this, because an E1b hold lets the next bundle into an
  empty E1a and closes the gap after both have issued. While E1b holds, its operand registers reload
  through the WB bypass, since the producer leaves WB before the hold ends.
- **First version, measured and replaced.** Reading all six operands in E1a, with one WB bypass, put
  every dependent bundle 3 cycles behind its producer. That cost 1% to 34% more cycles (table below)
  and pushed `T_TAIL` to 18.3 at 16 PEs, over its 16-cycle budget. It also left operand select and
  ALU A, an FP16 add, together in E1a, so it shortened only the multiply paths. [Likely]
- **Bug fixed on the way.** A bundle with two SPM writes to one bank got its WB2 cycle from an issue
  bubble, `block_next`. A LUT hold in E1 swallowed the bubble: the next bundle reached WB in the WB2
  cycle and overwrote the second write when both hit one bank. On `main`, a directed test fails on
  every seed with an I16x2 MATCH in that bundle. The gap is now a one-cycle E1b hold behind the bundle
  in E2.
- **Verified.** `run_all.sh` passes with `SKIP_SYNTH=1`: 1000 random programs against the ISS, switches
  at every bundle boundary inside `SWITCH_LAT`, legal parameters from 4 to 64 PEs, and the rest.
  `sw/test_random.py --directed` adds 12
  fixed blocks: the WB2 cases and the operand-timing cases. Five mutants of the new logic (no
  `e1_wait`, no operand reload, no multiplier check at issue, no E1b bypass, no E1b ACC read) each fail
  the tests aimed at them, and so does an issue-only interlock. FP16 halves bit-exact on 103 million
  pairs, integer halves on 100000 ALU vectors. Gate synthesis (`make synth`) has not been rerun.
- **Not measured: the clock.** No synthesis has run on the split. Counting logic levels, E1a is operand
  select plus a product array, about 30; E1b is a bypass mux, ALU A as an FP16 add, and the `x` select,
  about 35; the ACCR loop stays about 32. The old E1 was about 54 for an I32 multiply. [Guessing]

**Cycle cost**, `sw/eval.py` at `N_PE = 16`, L2 latency 200:

| Kernel | One E1 | First version | Change | Built | Change |
|---|---|---|---|---|---|
| nussinov | 82532 | 88440 | +7.2% | 82533 | +0.0% |
| policy F16 | 22813 | 23333 | +2.3% | 23174 | +1.6% |
| policy I32 | 14331 | 14524 | +1.3% | 14699 | +2.6% |
| bsw | 15684 | 21002 | +33.9% | 15761 | +0.5% |
| pairhmm | 29372 | 37661 | +28.2% | 29452 | +0.3% |
| chain | 305994 | 369738 | +20.8% | 329738 | +7.8% |
| poa | 107256 | 120686 | +12.5% | 108512 | +1.2% |

- Policy sweeps change by +0.7% to +5.3% in steady state.
- **Chain** multiplies a result it just computed (`MUL(r20, r9)` after `r20` is written), so it pays the
  third cycle. Scheduling another bundle between them in `sw/kernels/chain.py` would recover it.
  [Likely] Policy I32 pays for the same reason.
- **`T_TAIL` is inside budget:** 11.8 at 8 PEs and 13.3 at 16, against 12.5 and 14.0 before. Nussinov at
  n = 510 runs at 74.5% from `LINK_DEPTH` 12 up, against 74.2% before; the first version lost 14% at 12.
- **Break-even.** The clock must improve by 1.08x for Chain and by 1.03x or less for the rest.

## 6. Scaling to 64 PEs

The working tree sets `GMT_N_PE 64`. Performance at 64 PEs is measured on RTL in
`pe64-evaluation.md`: the WCB must grow to 128 entries (S8), and 256 KB of L1 loses nothing (S3).
Synthesis at 64 PEs has not run, so the areas below are still scaled from the 16-PE synthesis.

**What scales.** Every PE carries its own control code, compute code, LUT, SPM, link FIFO, and
register files. L1 banks follow the PE count (`N_BANK = N_PE / 4`, 64 KB each), so L1 grows to 1 MB.
The AC, loop FIFO, loader, and CSRs stay fixed.

| Item | 16 PEs | 64 PEs |
|---|---|---|
| Memory bits | 4.39 Mbit | 16.74 Mbit (2 MB) |
| of which L1 data | 2.10 Mbit | 8.39 Mbit |
| of which PE control code | 1.05 Mbit | 4.19 Mbit |
| Memory as flops, at 2.40 um2 per bit | 10.5 mm2 | 40.2 mm2 |
| Total area with flop memories | 15.4 mm2, measured | About 60 mm2 [Guessing] |
| L1 crossbar, requesters x banks | 6 x 4 = 24 | 18 x 16 = 288 |
| Nussinov n = 510, utilization measured on RTL | 74.2% | 50.5% (model 52.2%) |
| Same, speedup | 1x | 2.72x for 4x the PEs |

- **PD1 and PD2 are prerequisites at 64 PEs.** With flop memories the design has about 17 million
  flops on one clock. [Likely] With PD1 and S1 done (2026-12-02), every memory is a macro and the
  flops left are the logic's.
- **Throughput per area falls as `N_PE` grows.** Each Nussinov column costs at least
  `A_j + N_PE + T_TAIL + 2` cycles, and each Policy sweep pays `3 * N_PE` cycles to reduce. On RTL,
  Nussinov at n = 128 runs at 46.8% with 4 PEs and 30.6% with 16. [Certain] Judge 64 PEs by MACs
  per cycle per mm2 at the problem sizes that matter, not by peak.

**Optimizations at 64 PEs.** Bits saved are exact for these parameters. [Certain] Areas assume
0.2 to 0.3 um2 per macro bit. [Guessing]

| ID | Change | Saves at 64 PEs | Cost or risk |
|---|---|---|---|
| S1 | LUT and compute code in a register-file compiler, not flops. **Applied 2026-12-02** on `rtl/split-e1` | 1.57 Mbit of flops, about 3.8 mm2 | Measured: 384 macros, 1.40 mm2 |
| S2 | `CTRL_WORDS` from 512 to 256. **Applied** | 2.10 Mbit | POA, the largest program, uses 132 bundles |
| S3 | `L1_BANK_BYTES` 16 KB, 256 KB total. **Applied** | 6.29 Mbit | Measured: no loss on any kernel, nor with 2 contexts; large Nussinov untested |
| S4 | Synthesize one PE and replicate it | Run time; 64 identical PEs | Boundary optimization off for `pe_id_i` |
| S5 | Fold the chain; register the loop path and global trees | Long wires | `SWITCH_LAT` may rise |
| S6 | Measure store-arbiter and crossbar load; add crossbar stages | Timing | L1 hit latency may rise |
| S7 | `N_CTX = 1` | 2.88 Mbit, plus register-file banks | Gives up R3's fast switch; 2 contexts gain only 1.00x to 1.06x at 16 PEs, 0.99x to 1.04x at 64 |
| S8 | `WCB_ENTRIES` from 32 to 128. **Applied** | Not area: POA runs 15x faster | About 4x the WCB's 0.06 mm2; 128-way store match |

Rough cell area at 64 PEs, taking the remaining logic as 4 times 0.92 mm2 and register-file bits
at 0.4 to 0.6 um2. [Guessing]

| Configuration | Cells |
|---|---|
| Flop memories, today's flow | About 46 mm2 |
| Flop memories, S2 and S3 (the RTL defaults on `main`) | About 26 mm2, before any PD2 saving |
| PD1, small memories as flops | 10.5 to 12 mm2 |
| PD1 and S1 | 7.3 to 9.2 mm2 |
| PD1, S1, S2, and S3 at 16 KB | 5.6 to 6.7 mm2 |

The S2 and S3 row takes 8.39 Mbit of flops at 2.40 um2 per bit, 20.1 mm2, off the 46. It is no
better than a guess, like the 46.

For scale, GenDP is 5.4 mm2 for 64 integer and 4 floating-point PEs in 28 nm (spec 2.1).

### S1, small memories

- Keeping the LUT and compute code as flops cost 0.94 mm2 at 16 PEs. At 64 PEs it costs 3.8 mm2,
  about as much as all the macros together.
- Use a register-file compiler, or the SRAM compiler if its minimum sizes reach 32 x 128 and
  256 x 16.
- The LUT keeps 2 copies per context so both CUs can read in one cycle. A two-port register file
  could replace each pair, if the compiler offers one and it is smaller than two single ports.
  [Guessing]

### S2, control code depth

- The loader broadcasts the same control code to every PE (spec 9.6, step 3), so 64 PEs hold 64
  copies of one program. [Certain] PEs fetch independently, so sharing one copy would need a read
  port per PE. Shrink each copy instead.
- POA, the largest program, needs 132 of 512 bundles (spec 16.2). 256 words leaves 1.9x headroom.
- **Applied 2026-11-18.** `CTRL_WORDS` (PE, default 256) and `AC_CTRL_WORDS` (AC, default 512)
  are separate parameters, each overridable with a define. `gmt_ctrl_core` sizes its memory by
  `IS_AC`, and the loader's address grows with the deepest section. The loader rejects a PE program
  above 256 bundles with fault IMAGE; `sw/test_host.py` checks 256 and 257, and 512 and 513 for the
  AC. AC programs use at most 90 bundles, so the AC could shrink too; it was left at 512.
- This saves 0.52 Mbit at 16 PEs as well, about 1.3 mm2 while memories are flops. [Guessing]

### S3, L1 capacity

- `N_BANK = N_PE / 4` ties the bank count to the PE groups, which keeps one bank of bandwidth per
  group. Bank size is a separate parameter, `GMT_L1_BANK_BYTES`.
- Working sets do not grow with `N_PE`. Nussinov at n = 510 needs 261 KB (spec 12.1), and n = 1022
  about 4 times that. [Likely] So 1 MB helps only the largest problems.
- **Measured.** At 256 KB, 512 KB, and 1 MB, all seven kernels ran to the identical cycle, and
  Nussinov n = 510 changed by 21 cycles. [Certain] See `pe64-evaluation.md` Section 4.
- **Applied 2026-11-18.** `L1_BANK_BYTES` defaults to 64 KB up to 16 PEs and `256 KB / N_BANK`
  above, so L1 is 256 KB from 16 PEs up: 32 KB banks at 32 PEs, 16 KB at 64. Builds at 4, 8, and
  16 PEs are unchanged. A define still overrides it.
- **Two contexts checked 2026-11-18.** With all seven kernels queued, 256 KB and 1 MB ran to the
  identical cycle; Nussinov n = 510 beside Policy was 0.6% slower at 256 KB. [Certain] See
  `pe64-ctx2-evaluation.md`.
- Still to recheck: Nussinov above n = 510. If it needs more, raise the define, not the formula.

### S4, one PE, replicated

- The 16-PE area report lists 16 different PE modules, `gmt_pe` through `gmt_pe_15`, from 321327 to
  331138 cells. [Certain] Genus optimized each copy separately, likely propagating its constant
  `pe_id_i`. [Likely]
- Spec 13.5 already requires identical PEs with the index as an input, so one can be closed and
  replicated. Synthesize `gmt_pe` once with boundary optimization off, place and route it once, and
  instantiate it 64 times.
- This bounds run time and gives every PE the same timing.

### S5, floorplan and long wires

- The chain runs from PE0 to PE63, and the loop path carries the tail back to the head. Fold the
  chain into a U or a serpentine, so PE63 ends next to PE0, the loop FIFO, HS and TS, and the AC.
- Spec 13.5 lets the links and the loop path gain register stages with no functional change. Use
  them where the fold crosses.
- `cur_ctx`, `freeze`, reset, the barrier, `pipe_empty`, and the FP flags span all 64 PEs. Replicate
  the last stage per PE (PD4), and build the AND and OR reductions as registered trees.
- If 2 stages cannot span the array, a third raises `SWITCH_LAT`. It is a parameter, so update it
  and rerun the spec 12 models.

### S6, the L1 crossbar

- `N_REQ = N_BANK + 2`, so 64 PEs put 18 requesters on 16 banks: 12 times the crosspoints of 16
  PEs, for 4 times the PEs. [Certain]
- Stores still pass through one arbiter for the whole cache, one per cycle. [Certain] Nussinov
  stores `N_PE` words per column (spec 17.2, item 32), so at 64 PEs stores may take most of each
  column's `A_j + N_PE + T_TAIL + 2` cycles. [Guessing]
- Measure store-arbiter occupancy at 64 PEs before changing anything. Per-bank store arbiters would
  touch ordering rules O1 to O3. Crossbar register stages are allowed by spec 13.5, at the cost of
  L1 hit latency.

### S7, one context

- The second context costs each PE 45 Kbit of code and LUT, plus register-file banks: 2.88 Mbit at
  64 PEs. Spec 12.5 measures a 1.00x to 1.06x gain from it.
- But R3, switching between dynamic programs, is a requirement, and with one context a switch means
  reloading the image. This is a project decision, not a setup choice.

### S8, write-combining buffer

- With 32 entries, POA at 64 PEs runs 4x slower than at 16 PEs on the same input, with the array
  idle 56% of the time. 64 entries match 16 PEs, and 128 run 3.7x faster. [Certain]
- Spec 8.5 requires the WCB to cover every line stored to at once, and each POA PE writes its own
  row. Other kernels change by 1% or less.
- **Applied 2026-11-18** as `WCB_ENTRIES = max(32, 2 * N_PE)`: 32 up to 16 PEs, 64 at 32, 128 at
  64. Two per PE matches both measured points; 32 PEs follows the rule, unmeasured.
- Still one buffer. One slice of 8 entries per L1 bank would give 128 at 64 PEs and keep each store
  match small. [Guessing] that it closes timing more easily than one 128-entry buffer.
- Details in `pe64-evaluation.md` Section 5.

### Measured and still to measure

Measured on RTL (`pe64-evaluation.md`): per-kernel throughput, Nussinov and Policy against the
models, `T_TAIL` (19.6 at 64 PEs, with `LINK_DEPTH` 20 still enough), the S3 sweep, and S8. Still
to measure:

1. Nussinov above n = 510. Two contexts at 64 PEs are measured in `pe64-ctx2-evaluation.md`.
2. Store-arbiter occupancy (S6), which needs a counter.
3. Synthesis at 64 PEs with PD2 and the new defaults, with the PE synthesized once (S4).
4. The 16-PE synthesis rerun with PD2 alone (`GMT_DEFINES="GMT_N_PE=16"`), to see what clock gating
   buys against the 2026-11-10 reports.

## 7. Open decisions

| Decision | Default | Alternative | Why this default |
|---|---|---|---|
| How to split E1 | At the multiplier output, ALU A and B in E1b at distance 2; branch `rtl/split-e1`, not merged | Keep E1 one stage | Measured: 0% to 2.6% more cycles, 7.8% on Chain; the clock gain is unmeasured |
| L1 size at 64 PEs | **Applied:** 16 KB per bank, 256 KB (S3) | 64 KB per bank, 1 MB | Measured equal on all kernels and with 2 contexts; recheck large Nussinov |
| `WCB_ENTRIES` at 64 PEs | **Applied:** 128, as `max(32, 2 * N_PE)` (S8) | 8 per bank | POA needs 128 at 64 PEs; slices are untried |
| `CTRL_WORDS` | **Applied:** 256 for PEs, 512 for the AC (S2) | 512 for both | The largest PE program uses 132 |
| `N_CTX` at 64 PEs | 2 | 1 (S7) | R3 asks for fast program switching |

## 8. Spec sections to update once adopted

| Spec section | Change |
|---|---|
| 3.2 Parameters | Done 2026-11-18: `CTRL_WORDS`, `AC_CTRL_WORDS`, `L1_BANK_BYTES`, `WCB_ENTRIES`, SRAM totals; also 13.5 and 16.2 rows |
| 8.5 Writes | Add the 64-PE POA measurement to the WCB sizing rule |
| 12.4 Area | Done 2026-11-18: 64-PE column, the 15.4 mm2 measurement and its cause |
| 13.3 Tools | Add the physical setup: Genus 21.14, TSMC N22 HVT cells, `flow/`; ARM memory macros from `flow/gen_macros.sh` |
| 5.7 Compute pipeline | If PD6 merges: stages IS, E1a, E1b, E2, WB; bypass WB to E1a and E1b; distance 3 for a multiplier input, 2 otherwise; E1b holds |
| 12.5 | If PD6 merges: the Section 12.5 tables from the split RTL |
| 13.5 Physical design closure | Add the measured paths next to the predicted ones; add one-PE replication (S4) |
| 16.1 Decisions | Add the decisions from Section 7. D2 revisited 2026-11-18: 64 PEs is the default |
| 16.2 Risks | Behavioral SRAM model reaching synthesis; macro output not holding across writes |
