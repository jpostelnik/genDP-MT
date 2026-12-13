# E1 split: results

Status: branch `rtl/split-e1`, not committed, not merged | Measured 2026-11-29 to 2026-12-01 |
Design notes: `optimization.md` PD6

**Summary.** E1 is split at the multiplier output into E1a and E1b. The built version costs 0% to 2.6%
more cycles on six of seven kernels and 7.8% on Chain, and passes the full regression. On ASAP7
without ABC, the split alone moved `gmt_pe` from 197 to 201 MHz (RVT), because the FP16 adder limited
both. Two more changes followed:
- **FP16 adder rewritten as trees** (Section 5.6, proved equal to the old one): 296 MHz (RVT).
- **SPM priority flipped, so the control engine no longer waits on compute issue** (Section 5.7):
  344 MHz (RVT) and 418 MHz (SLVT), against 197 and 229 MHz on `main`, at no cycle cost.
- **E1b and compute issue paths fixed** (Section 5.9, every change proved equal or cycle-neutral):
  435 MHz (RVT) and 526 MHz (SLVT), against 215 and 244 MHz on `main` timed the same way. Time per
  instruction is 0.50 of `main` (RVT, 1.99x) and 0.47 (SLVT, 2.12x).
- **L1 write path rebuilt as trees, arbiter masks registered** (Section 5.10, proved equal): the L1,
  slower than the PE at 16 PEs, went from 3860 to 2174 ps.
- **L1 request ports sliced** (Section 5.11): breaks the request and ready loop between the PEs' SQs
  and the L1, for +0.11% cycles at 16 PEs and +0.04% at 64.
- **SQ slot state and RF writes decoded** (Section 5.12, proved equal): the control engine's commit
  path, the PE's limit, is gone; the PE went from 2299 to 1959 ps at 64 PEs (RVT).
- **L1 bank valid, PLRU, and MSHR writes decoded** (Sections 5.13 and 5.14, proved equal): the L1
  went from 2133 to 2069 ps at 64 PEs (RVT), and lost 17% of its area.

At 64 PEs, the target, the chip clocks at 483 MHz with RVT and 545 MHz with SLVT, set by the L1's store
path (2069 and 1833 ps), with the PE at 1959 and 1645 ps. The branch takes 3.9% more cycles there
(Chain 15.6%), and run time is 0.46 of `main` (2.17x RVT, 2.16x SLVT). `spec/pe64-results.md` collects
these. Only blocks have been timed, each with zero input and output delay. These clocks are
pessimistic: ABC, which would restructure the logic, either runs for hours or crashes on this setup.

Cut from this page: the RTL walk-through (see `docs/rtl/gmt_cu.md`, `docs/rtl/gmt_comp_ctrl.md`) and
the full STA path listings (in `build/asap7/*/timing.txt`, not committed).

Tags follow `spec.md`: [Certain] read from a report or a run, [Likely] strong inference, [Guessing]
an estimate.

---

## 1. What was built

| Stage | Before | After |
|---|---|---|
| IS | Issue, pop streams, start SPM reads | Same |
| E1a | (E1) Read RF, select operands, ALU A, ALU B, MUL, LUT index | Read RF, select operands, multiplier product arrays on in0, in1 |
| E1b | (none) | ALU A, ALU B, multiplier round, LUT index and read, `x` select. Only stage that holds |
| E2 | ALU C, ACCR | Same |
| WB | Write RF, SPM, SOUT, SQ | Same |

- **Operand timing.** WB bypasses into E1a and into the registered E1b operands. A bundle that
  multiplies a result issues 3 cycles after its producer; any other reader 2, as before. [Certain]
- **Interlock.** Issue checks only multiplier inputs. Other operands are checked when a bundle leaves
  E1a (`e1_wait`), because an E1b hold can close the gap between two bundles after both issue.
- **First version, replaced.** Reading every operand in E1a put all readers at 3 cycles. Its cost is
  in Section 2.
- Diagrams: `docs/figures/gmt_pipeline.png`, `docs/figures/gmt_pe_pipeline.png`.

## 2. Cycle cost

`sw/eval.py` at `N_PE = 16`, L2 latency 200. All [Certain].

| Kernel | One E1 | First version | Change | Built | Change |
|---|---|---|---|---|---|
| nussinov | 82532 | 88440 | +7.2% | 82533 | +0.0% |
| policy F16 | 22813 | 23333 | +2.3% | 23174 | +1.6% |
| policy I32 | 14331 | 14524 | +1.3% | 14699 | +2.6% |
| bsw | 15684 | 21002 | +33.9% | 15761 | +0.5% |
| pairhmm | 29372 | 37661 | +28.2% | 29452 | +0.3% |
| chain | 305994 | 369738 | +20.8% | 329738 | +7.8% |
| poa | 107256 | 120686 | +12.5% | 108512 | +1.2% |

| Measure | One E1 | First version | Built |
|---|---|---|---|
| Policy sweep, F16 256 states D=4 (cycles) | 437 | 457 | 460 |
| Policy sweep, F16 1024 D=4 | 1583 | 1619 | 1617 |
| Policy sweep, F16 1024 D=8 | 1850 | 1874 | 1863 |
| Policy sweep, I32 512 D=4 | 1401 | 1399 | 1415 |
| `T_TAIL`, 8 PEs (budget 16) | 12.5 | 17.0 | 11.8 |
| `T_TAIL`, 16 PEs | 14.0 | 18.3 | 13.3 |
| Nussinov n=510 utilization, `LINK_DEPTH` 12 | 74.1% | 61.2% | 74.4% |
| Same, `LINK_DEPTH` 20 | 74.2% | 70.9% | 74.5% |

- Chain multiplies a result it just computed (`MUL(r20, r9)` right after `r20`), so it pays the third
  cycle. Moving a bundle between them in `sw/kernels/chain.py` should recover most of it. [Likely]

## 3. Verification

All [Certain].

- `run_all.sh` with `SKIP_SYNTH=1`: ALL PASSED, 24 checks. Includes 1000 random programs against the
  ISS, a switch at every bundle boundary inside `SWITCH_LAT`, and legal parameters from 4 to 64 PEs.
- `sw/test_random.py --directed`: 13 fixed blocks, 10 seeds each, 0 failures. 4 cover two SPM
  writes to one bank, 8 cover operand timing across E1a and E1b, and `kspm` covers the control engine
  on SPM during a block (Section 5.7).
- The full regression passed again with the tree FP16 adder (5.6) and the SPM priority change (5.7):
  32 checks, ALL PASSED.
- Mutants of the new logic, each caught by the directed tests aimed at it:

| Mutant | Directed tests that fail |
|---|---|
| No `e1_wait` | ew_next, ew_bubble, ew_refresh, acc_next, acc_bubble |
| No E1b operand reload while held | ew_refresh |
| No multiplier-input check at issue | mul_next, mul_bubble, acc_mul |
| No WB to E1b bypass | ew_next, ew_bubble, ew_refresh |
| No ACC0/ACC1 read in E1b | acc_next, acc_bubble |
| Interlock at issue only | ew_next, ew_bubble, acc_bubble |

- Multiplier halves: FP16 bit-exact on 103,277,425 pairs plus 4,000,000 NumPy pairs; integer and ALU
  on 100,000 vectors; 0 mismatches.
- Not rerun: gate synthesis with `make synth` (about an hour).

## 4. Bug found on main

A bundle with two SPM writes to one bank retires the second in WB2, one cycle after WB, behind an
issue bubble (`block_next`). A LUT hold in E1 swallowed the bubble, so the next bundle reached WB in
the WB2 cycle and overwrote the second write when both used one bank. [Certain]

- On `main`, `wb2_hold_sw0` and `wb2_hold_sp0` fail on 10 of 10 seeds; the branch passes them.
- Needs an I16x2 MATCH (or a LUT access by the control engine) in that bundle, so random programs
  never hit it.
- Fixed on the branch: the gap is a one-cycle E1b hold behind the bundle in E2.

A second, found by the L1 request slices (Section 5.11): the AC offers a MEM read in the same cycle it
raises WINDOW for that address. The bare L1 happened not to take it that cycle; a ready slice did, and
the isolation assertion stopped the run. Unguarded, the read would execute outside the window. Fixed
in `gmt_ac`: no read is offered for an access that faults on WINDOW. [Certain]

## 5. ASAP7 timing

### 5.1 Setup

| Item | Value |
|---|---|
| Module | `gmt_pe`, flat, `N_PE = 16` |
| Cells | `asap7sc6t_26`, NLDM, TT corner; RVT and SLVT |
| Memories | `asap7_sram_0p0` srambank macros for 256 words and up; smaller ones as flops |
| Mapping | `MAPPER=yosys`: `synth -noabc`, `syn/asap7/gates_map.v` gate for gate, `syn/asap7/buftree.py` buffer trees at fanout 8 |
| Adders | `-extra-map +/choices/kogge-stone.v` (best of four, Section 5.3) |
| Timing | `syn/asap7/sta.py`: ideal clock, no wire delay, 0 ps input and output delay |
| Run time | 3 min 24 s per run |

### 5.2 Results

All [Certain] as numbers from `sta.py`; what they mean is in 5.4.

| Design | VT | Worst reg to reg (ps) | Fmax (MHz) | Logic levels | Worst path starts at |
|---|---|---|---|---|---|
| main | RVT | 5063.6 | 197 | 216 | `e1_s1` (E1 slot register) |
| split | RVT | 4982.0 | 201 | 211 | `wb_v` (WB valid, the E1b bypass) |
| main | SLVT | 4359.7 | 229 | 210 | `e1_s1` |
| split | SLVT | 4274.4 | 234 | 206 | `wb_v` |

| Group, RVT | main (ps) | split (ps) |
|---|---|---|
| reg2reg | 5063.6 | 4982.0 |
| in2reg (worst from `cur_ctx_i`) | 4425.6 | 4426.9 |
| reg2out | 1530.5 | 1529.5 |
| in2out | 2699.1 | 2700.1 |

| Size | main | split |
|---|---|---|
| Cells from Yosys | 593,315 | 603,262 |
| Buffers added | 77,216 | 78,503 |
| Flops | 17,333 | 18,225 |
| Liberty area, macros excluded (um2) | 57,730 | 58,789 |

- The split is 1.6% faster at RVT and 2.0% at SLVT, for 1.8% more area and 892 more flops.
- SLVT is about 16% faster than RVT here.

### 5.3 Adder and multiplier options

`gmt_cu` alone, RVT TT, same flow. [Certain]

| `synth` options | Worst reg to reg (ps) | Fmax (MHz) | Levels | Area (um2) |
|---|---|---|---|---|
| none (ripple carry) | 4472.5 | 224 | 190 | 3198 |
| Sklansky adders | 4402.2 | 227 | 187 | 3275 |
| Han-Carlson adders | 4390.6 | 228 | 189 | 3299 |
| Kogge-Stone adders | 4329.0 | 231 | 188 | 3529 |
| Booth multipliers, Sklansky adders | 4402.2 | 227 | 187 | 2927 |

- Prefix adders gain at most 3%; Booth changes area, not timing. The carry chains are not the
  problem.

### 5.4 What limits the clock, before the adder rewrite

Section 5.6 has what changed after it.

- **ALU A's FP16 adder, `gmt_f16_add`, in both designs.** [Certain] On the split's worst path it runs
  from level 17 to at least level 157 of 211. On `main` it follows operand select; on the split it
  follows the cheaper E1b bypass mux, which is the whole 82 ps gain.
- **The multiplier is not on the worst path,** so the cut at its output buys little in this flow.
  [Certain] for this flow.
- **Coding style shows through.** Without ABC, the leading-zero count and normalize loops in
  `gmt_f16_add` become long priority-mux chains. A restructuring mapper collapses those. [Likely]
- **E2 is next.** [Certain] The worst in2reg path, 4.43 ns at RVT, starts at `cur_ctx_i`, selects the
  context's LUT output, and runs through ALU C's FP16 adder in E2. In the array `cur_ctx` comes from
  a register, so this is effectively register to register, 11% to 13% under the worst path. The same
  E2 path limits `gmt_cu` alone (Section 5.3), and the split does not touch it.
- **These clocks are pessimistic.** No restructuring, no gate sizing, x2 cells everywhere. Wires are
  free and the clock is ideal, which errs the other way, but less. [Likely]

### 5.5 Why ABC was set aside

All [Certain], Yosys 0.70, `gmt_pe`.

| Step | What happened |
|---|---|
| `synth`'s own generic ABC | Runs per clock-enable domain with the flops in it. Over 90 min in sequential optimization (`scorr`) of one 47k-gate domain, stopped |
| Liberty ABC, Yosys default script | Over 2.5 h in SAT sweeping (`&fraig -x`) of 345k gates, stopped |
| Same without `&fraig -x` and `scorr` | `dc2` 9 s (611k to 322k AND nodes), `&dch -f` 102 s, `&nf -D 300` 8 s: 152,525 cells, 54 levels |
| Then `buffer`, `upsize`, or `stime` | Crash: assertion `pCell->n_outputs > 1` in `sclSize.c`. Still crashes with the two multi-output cells, `FAxp33` and `HAxp5`, excluded |

- ABC's mapping reached 54 levels for the whole PE, against 211 in the gate-for-gate map. A working
  ABC flow should reach a much faster clock. [Guessing] that it is 2x or more.

### 5.6 FP16 adder rewritten as trees

`rtl/gmt_f16_add.sv` keeps its arithmetic and ports; only its structure changed. [Certain]

- **Leading-zero count:** a 4-level tree in place of a 14-step priority loop.
- **Subnormal clamp:** a one-hot bit decoded from the exponent caps the count, in place of a compare
  and subtract after it.
- **Front end:** both exponent differences computed beside the magnitude compare; the alignment sticky
  bit from a decoded mask, beside the shift.
- **Round:** the carry out as an AND tree, with all four exponent candidates ready before it.

**Proof of equality.** A Yosys miter of the old and new modules with `sat -prove` finds no input among
all 2^33 (a, b, subtract) where any result or flag bit differs. A deliberate rounding bug in the new
module makes the same check fail on a tie case, so the check has teeth. The FP16 bench (103,277,425
pairs plus 4,000,000 NumPy pairs) and the ALU bench (100,000 vectors) pass with 0 mismatches.
[Certain]

**Timing**, same flow as 5.1 (Kogge-Stone adders, TT). [Certain]

| Module | VT | Old adder (ps, MHz) | Tree adder (ps, MHz) | Levels |
|---|---|---|---|---|
| `gmt_cu` reg2reg | RVT | 4329.0, 231 | 2306.5, 434 | 188 to 88 |
| `gmt_pe` split, reg2reg | RVT | 4982.0, 201 | 2903.2, 344 | 211 to 111 |
| `gmt_pe` split, in2reg | RVT | 4426.9, 226 | 3383.5, 296 | 139 |
| `gmt_pe` split, reg2reg | SLVT | 4274.4, 234 | 2395.2, 418 | 206 to 110 |
| `gmt_pe` split, in2reg | SLVT | 3893.0, 257 | 2868.2, 349 | 136 |

- `gmt_cu` area fell 3% (3529 to 3433 um2); `gmt_pe` area fell 0.4%.
- **The clock is now 296 MHz (RVT) and 349 MHz (SLVT),** set by the in2reg path below, since in the
  array `cur_ctx` comes from a register. Against `main` with the old adder (197 and 229 MHz), that is
  +50% and +52%. [Likely] that in2reg is the right number to quote: a register adds about 60 ps of
  clock-to-output, which the 0 ps input delay leaves out.
- **The new worst path (3.38 ns, 139 levels)** is one combinational chain from compute issue into the
  control engine: `cur_ctx` selects the compute instruction (`ir`), slot decode (`rm`), the gather
  address add (`g_addr`), the SPM bank and pre-read decision (`b2`, `do_pre2`), the SPM port enables
  (`spm_en`), the control engine's SPM grant and commit (`dst_rdy`, `commit`), and an SQ register.
  It is one cycle because compute gets the SPM bank first and the control engine learns in the same
  cycle whether it may use it (`k_spm_gnt` in `gmt_pe`). [Certain] for the path.
- **The E1b path is second** at 2.90 ns: the WB to E1b bypass, then ALU A's FP16 add.

### 5.7 SPM priority: the control engine no longer waits on compute issue

**Before.** Compute won every SPM access. The control engine's write-ready (`dst_rdy = !spm_en`) and
read grant (`k_gnt = !c_en`) depended on the compute engine's SPM enables, which depend on compute
decode, the gather address, and issue. Then the control engine's commit fed the SQ, configuration,
and link logic. That made the 3.38 ns chain in 5.6. [Certain]

**After.** The priority is compute writes (WB, which never stalls), then the control engine, then
compute reads. [Certain] for the RTL.
- `gmt_spm`: the control grant is `!c_we[bank]`, compute writes only.
- `gmt_pe`: the control engine's SPM write-ready is `!spm_we[bank]`. `k_spm_use` is true when the
  control engine reads SPM or is ready to commit a write to it, and tells the compute engine to read
  no SPM that cycle (no issue of an SPM-reading bundle, no pre-read).
- `gmt_ctrl_core`: new output `go_o`, the bundle retires unless an environment check faults. It
  drives `k_spm_use` in place of `commit_o`, whose window arithmetic on the moved data is slow.
  Yielding in a cycle that faults costs nothing, since a fault ends the task.
- The spec leaves this priority open (Section 6.6: only CSET and CWAIT order the engines).

**No deadlock.** The control engine now waits only for compute writes, which drain without compute
progress. Compute waits only in cycles the control engine actually uses SPM, and each such cycle
retires or reads for it. Each memory source is read once and held until commit. [Likely], argued from
the RTL, not proved.

**Checked.** [Certain]
- `GMT_ASSERT` in `gmt_spm` stops simulation if compute and control use one bank in one cycle.
- New directed test `kspm`: the control engine writes and reads SPM while a 60-pass LOOP bundle reads
  SP0 and SP1. It passes on 10 seeds. With the compute yield removed, the assertion fires on every
  seed, so the test does overlap the two engines.
- The full regression (`run_all.sh`, `SKIP_SYNTH=1`) passes: ALL PASSED.
- Cycles: all seven kernels and all four Policy sweeps run to the identical cycle count as before the
  change. The kernels do not overlap control SPM traffic with compute SPM reads.

**Timing**, same flow as 5.1. [Certain]

| VT | Group | Before (ps, MHz) | After (ps, MHz) | Limit after |
|---|---|---|---|---|
| RVT | in2reg | 3383.5, 296 | 2805.1, 356 | |
| RVT | reg2reg | 2903.2, 344 | 2903.2, 344 | Clock: 344 MHz |
| SLVT | in2reg | 2868.2, 349 | 2378.1, 421 | |
| SLVT | reg2reg | 2395.2, 418 | 2395.2, 418 | Clock: 418 MHz |

- The compute-issue path now ends inside the compute engine and the SQ (`can` to the SQ pop), at
  111 levels. It no longer enters the control engine.
- The limit is the E1b path again: the WB to E1b bypass, then ALU A's FP16 add, 111 levels.
- Against `main` (197 and 229 MHz), the three changes together give +75% (RVT) and +83% (SLVT).

### 5.8 Time per instruction

Periods in this section come from runs with Yosys resource sharing on. Section 5.9 re-times `main` and
the latest version with `-noshare`, which removes a false shared-shifter path, and gives TPI on that
basis.

TPI = cycles x clock period / compute bundles, from the 16-PE cycle counts (Section 2) and the
`gmt_pe` periods above. Every version issues the same bundles, so relative TPI is the cycle ratio
times the period ratio. [Certain] for the arithmetic; the periods carry the caveats of 5.4.

To separate the split from the two fixes, `main` was also timed with the tree adder and the SPM
change and no split (B). Its cycles match `main` exactly, and its clock is 278 MHz (RVT) and 323 MHz
(SLVT), limited by the FP16 multiply in E1: operand select, then `gmt_f16_mul`, the path the split
cuts. [Certain]

| Version | RVT period (ps) | Relative TPI, RVT (geomean) | SLVT period (ps) | Relative TPI, SLVT |
|---|---|---|---|---|
| A: `main` | 5063.6 | 1.00 | 4359.7 | 1.00 |
| B: `main` + tree adder + SPM change | 3590.8 | 0.71 | 3093.6 | 0.71 |
| C: split | 4982.0 | 1.00 | 4274.4 | 1.00 |
| D: split + tree adder | 3383.5 | 0.68 | 2868.2 | 0.67 |
| E: split + tree adder + SPM change | 2903.2 | 0.585 | 2395.2 | 0.56 |

| Kernel, RVT | TPI A (ps per bundle) | TPI E | E / A | E / B (the split's share) |
|---|---|---|---|---|
| nussinov | 492.8 | 282.6 | 0.57 | 0.81 |
| policy F16 | 1280.1 | 745.6 | 0.58 | 0.82 |
| policy I32 | 2205.9 | 1297.2 | 0.59 | 0.83 |
| bsw | 605.8 | 349.1 | 0.58 | 0.81 |
| pairhmm | 502.4 | 288.9 | 0.57 | 0.81 |
| chain | 1587.5 | 980.8 | 0.62 | 0.87 |
| poa | 2020.5 | 1172.0 | 0.58 | 0.82 |

- **All three together: TPI falls 41% at RVT (1.71x) and 44% at SLVT (1.79x),** geometric mean over
  the seven kernels.
- **The split alone does nothing for TPI** (C, 1.00): its 1.6% faster clock is spent on 0% to 7.8%
  more cycles. It pays only after the adder stops limiting the clock.
- **On top of both fixes, the split cuts TPI by 18% (RVT) and 21% (SLVT),** E against B: without it,
  the FP16 multiply in E1 holds the clock at 278 MHz.
- **Chain gains least** (0.62), because it pays the third cycle on `MUL(r20, r9)`.
- Per-PE cycles per bundle are unchanged on Nussinov (1.557) and rise at most 7.8%, on Chain (5.016 to
  5.406).

**Total run time** = cycles x clock period, 16 PEs, RVT, in microseconds; in brackets, the ratio to
`main`. [Certain] for the arithmetic.

| Kernel | `main` | Split only (C) | Split + tree adder + SPM change (E) |
|---|---|---|---|
| nussinov | 417.9 | 411.2 (0.98) | 239.6 (0.57) |
| policy F16 | 115.5 | 115.5 (1.00) | 67.3 (0.58) |
| policy I32 | 72.6 | 73.2 (1.01) | 42.7 (0.59) |
| bsw | 79.4 | 78.5 (0.99) | 45.8 (0.58) |
| pairhmm | 148.7 | 146.7 (0.99) | 85.5 (0.57) |
| chain | 1549.4 | 1642.8 (1.06) | 957.3 (0.62) |
| poa | 543.1 | 540.6 (1.00) | 315.0 (0.58) |

- With both fixes, every kernel finishes in 57% to 62% of `main`'s time.
- The split alone is slower on Chain (6%) and Policy I32 (1%): its 1.6% faster clock does not cover
  their extra cycles.
- Absolute times follow the pessimistic clocks of 5.4; the ratios are the useful part.

### 5.9 E1b and compute issue paths

Timing from here on uses `synth -noshare`. Yosys's resource sharing is not timing-driven: it had
merged the FP16 adder's normalize shifter with the FP16 multiplier's round shifter, so the reported E1b
path ran through the adder's front and the multiplier's back, which never chain. Turning it off costs
0.05% area. `main` re-timed this way: 4655 ps (215 MHz, RVT) and 4105 ps (244 MHz, SLVT). [Certain]

**Changes.** Each is proved equal to what it replaced, or argued cycle-neutral and measured so.

| Change | Path | Check |
|---|---|---|
| `gmt_slot_dec`: operand-use lookup per code, read mask as six decoders and an OR tree | Issue | Yosys miter, SAT: equal on all inputs |
| Gather address: both index forms mapped beside decode, selected by format | Issue | Equal by construction: a pure map moved before a mux |
| `gmt_comp_ctrl`: E1b bypass select computed a cycle early, registered | E1b | Same value every cycle: WB is always last cycle's E2 |
| `gmt_f16_add`: two-path adder (far path, near path), shared rounding | E1b, E2 | Yosys miter against the original adder from `main`: equal on all 2^33 inputs |
| `gmt_f16_mul_rnd`: tree count, tiny result shifted beside it | E1b | Yosys miter against the original multiplier: equal on all 2^32 inputs |
| `gmt_ctrl_core`: ARF writes decoded per register | Control | Yosys sequential equivalence: 3462 points proven |
| `gmt_ctrl_core`: `go_o` without the legality check and SPM readiness (`dst_go_i`); `mrd_want_o` | Control into issue | Arbitration only; all kernels to the identical cycle |
| `gmt_sq`: pop applied last, guarded | Issue | Yosys sequential equivalence: 3159 points proven |

- Every proof was checked with a deliberate one-line mutant, which each check caught.
- The FP16 bench (103,277,425 pairs plus 4,000,000 NumPy pairs) and the ALU bench (100,000 vectors)
  pass, and the full regression (`run_all.sh`, `SKIP_SYNTH=1`) passes with all of these changes: 33
  checks, ALL PASSED.

**Timing**, `gmt_pe`, RVT TT, `-noshare`, Kogge-Stone adders; each path timed alone with
`sta.py --through`. [Certain]

| Path | Before (ps) | After (ps) |
|---|---|---|
| Control commit: MV data, window check, commit, SQ restart | hidden behind the others | 2296.7, the limit |
| Compute issue: decode, gather bank, pre-read, `can`, SQ pop | 2805.1 | 1959.0 |
| E1b: WB bypass, ALU A or B FP16 add | 2568.6 | 1896.8 |
| E2: LUT select, ALU C FP16 add | 2403.0 | 1877.2 |
| E1b: FP16 multiplier round | 2439.7 | 1603.2 |
| E1a: product arrays | | 1517.1 |

| | RVT | SLVT |
|---|---|---|
| Clock | 2296.7 ps, 435 MHz | 1901.2 ps, 526 MHz |
| Against `main` (`-noshare`) | 2.03x | 2.16x |
| Relative TPI, geomean over seven kernels | 0.503 (1.99x) | 0.472 (2.12x) |
| Liberty area | 43,798 um2, 16% below the previous version | same |

- The ARF rewrite removed about 100,000 cells: the dynamic-index writes had built a 1024-bit shifter per
  write.
- Cycle counts did not change on any kernel.

**Total run time**, RVT, `-noshare` on both, in microseconds:

| Kernel | `main` | This version |
|---|---|---|
| nussinov | 384.2 | 189.6 (0.49) |
| policy F16 | 106.2 | 53.2 (0.50) |
| policy I32 | 66.7 | 33.8 (0.51) |
| bsw | 73.0 | 36.2 (0.50) |
| pairhmm | 136.7 | 67.6 (0.49) |
| chain | 1424.5 | 757.3 (0.53) |
| poa | 499.3 | 249.2 (0.50) |

### 5.10 64 PEs, and the L1 write path

64 PEs is the target device. `gmt_pe` times the same there as at 16 PEs, since `N_PE` only sets the
width of `pe_id`. At 16 PEs the L1 was the slowest block on the chip, 3860 ps against the PE's 2297.
It is now 2174 ps at 16 PEs and 2149 ps at 64, under the PE at both. All [Certain] unless tagged.

**PE clock**, RVT and SLVT TT, `-noshare`, Kogge-Stone adders:

| | 16 PEs | 64 PEs |
|---|---|---|
| This version, RVT | 2296.7 ps | 2298.5 ps, 435 MHz |
| This version, SLVT | 1901.2 ps | 1902.5 ps, 526 MHz |
| `main`, RVT | 4655 ps | 4655.8 ps, 215 MHz |
| `main`, SLVT | 4105 ps | 4106.1 ps, 244 MHz |

**Cycles and total time at 64 PEs**, `GMT_EVAL_PE=64 sw/eval.py kernels`, L2 latency 200. Time is
cycles times the PE clock, in microseconds; ratios are this version over `main`.

| Kernel | `main` cycles | This version | Change | RVT: `main` -> this | SLVT: `main` -> this |
|---|---|---|---|---|---|
| nussinov | 40963 | 43347 | +5.8% | 190.7 -> 99.6 (0.52) | 168.2 -> 82.5 (0.49) |
| policy F16 | 18493 | 18925 | +2.3% | 86.1 -> 43.5 (0.51) | 75.9 -> 36.0 (0.47) |
| policy I32 | 13063 | 13419 | +2.7% | 60.8 -> 30.8 (0.51) | 53.6 -> 25.5 (0.48) |
| bsw | 18590 | 18907 | +1.7% | 86.6 -> 43.5 (0.50) | 76.3 -> 36.0 (0.47) |
| pairhmm | 33279 | 33599 | +1.0% | 154.9 -> 77.2 (0.50) | 136.6 -> 63.9 (0.47) |
| chain | 497910 | 569846 | +14.4% | 2318.2 -> 1309.8 (0.57) | 2044.5 -> 1084.1 (0.53) |
| poa | 113292 | 112854 | -0.4% | 527.5 -> 259.4 (0.49) | 465.2 -> 214.7 (0.46) |
| Geomean | | | +3.8% | 0.513 (1.95x) | 0.481 (2.08x) |

- The split costs more cycles at 64 PEs than at 16 on the latency-bound kernels: Chain +14.4% (7.8%
  at 16), Nussinov +5.8%. The Policy Evaluation sweep costs +5.7% to +14%: 465 to 530 cycles at 256
  states.
- `main`'s times use its PE clock. Its L1 at 64 PEs was not timed (that run was stopped after 90
  minutes). Its WCB searches are chains as long as the entry count, which goes from 32 to 128, so
  `main` at 64 PEs is [Likely] slower than its PE clock, and these ratios favor `main`.

**Array blocks**, RVT: `gmt_ac` 1508.9 ps at both sizes; `gmt_sched` 835.7 ps at 16 PEs and 833.4 ps
at 64. Neither limits.

**L1 changes.** The L1's worst paths were chains Yosys built from loops, which nothing rebalances
without ABC. Each change replaces one with a tree.

| Change | Block | What it replaced |
|---|---|---|
| Entry searches (match, free, open, which to flush) as flags and `gmt_ffs` trees | WCB | Priority loops over the entries |
| Per-entry write enables from a one-hot select; byte strobes decoded from the address | WCB | Indexed writes into packed arrays, which Yosys lowers to shifters with linear overflow chains |
| Byte count of a sent line as a `gmt_popcnt` adder tree | WCB | A 64-long chain of adds |
| Every arbiter (store, demand and prefetch per bank, response per requester) as a `gmt_rr_pick` | L1 | `(rr + i) % N_REQ` loops: a divider, since `N_REQ` is not a power of 2, ahead of a priority chain |
| Each arbiter's pointer mask in a register beside the pointer, loaded every cycle | L1 | A subtract and N compares on the binary pointer, at the head of the store path |
| Winners' requests and responses through AND-OR muxes on the one-hot select, word-wide OR trees | L1 | Index muxes on an encoded select |
| Per-context counts as `gmt_popcnt`, busy and error flags as reductions | L1 | Chains of adds and ORs |

**L1 timing**, RVT TT, `-noshare`, Kogge-Stone adders; liberty area after buffering:

| | 16 PEs, before | 16 PEs, trees | 64 PEs, trees | 16 PEs, masks registered | 64 PEs, masks registered |
|---|---|---|---|---|---|
| `gmt_l1_wcb` reg2reg | 2704.3 ps | 1408.9 ps | 1408.9 ps | same | same |
| `gmt_l1_wcb` area | 32,362 um2 | 16,187 um2 | 74,146 um2 (128 entries) | same | same |
| `gmt_l1` reg2reg | 3860.3 ps | 2173.3 ps | 2293.0 ps | 2173.5 ps | 2148.7 ps, 465 MHz |
| `gmt_l1` reg2out | 2950.7 ps | 1806.5 ps | 2198.9 ps | 1501.4 ps | 1148.6 ps |
| `gmt_l1` in2reg, in2out | | | | | 1852.7 ps, 1768.6 ps |
| `gmt_l1` area | 70,733 um2 | 56,655 um2 | 229,297 um2 | 56,740 um2 | 230,384 um2 |
| `gmt_l1` Yosys run time | 1015 s | 131 s | 497 s | 132 s | 481 s |

- With the trees alone, the L1 at 64 PEs was 2293.0 ps, a tie with the PE. Its worst path was a
  store: the arbiter pointer, the pointer's mask (460 ps, a subtract and compares on the binary
  pointer), the request mux, the WCB line match over 128 entries, `ins_ready`, the bank's accept, and
  the tag array's address. Registering the mask took it to 2148.7 ps, 150 ps under the PE.
- The L1's worst path at both sizes is now inside `gmt_l1_bank`: the fill's set index, the victim
  pick, and an indexed write into `valid`, which Yosys lowers to a shifter with a linear overflow
  chain (680 ps of the path at 64 PEs), the pattern fixed in the WCB.
- [Likely] The chip at 64 PEs is slower than any one block. A request and its ready form one
  combinational loop across three blocks: the SQ's pick drives its request, `gmt_pe_array` picks one
  of four PEs, the L1's store pick, request mux, WCB match, and bank accept drive `req_ready_o`
  (1768.6 ps from input to output inside the L1 alone), and `gmt_pe_array` returns it to the SQ's
  accept, which updates its registers. Only blocks were timed, each with zero input and output delay,
  so the loop is untimed; [Guessing] it is 2.4 to 2.5 ns. Registering the masks did not shorten it,
  since it starts at the L1's inputs; earlier reports hid it because slower register-started paths
  ended at the same points. Section 5.11 breaks it with register slices on the L1's request ports.
- Write a loop body word-wide, not per bit, in a module without parameters. Yosys elaborates such a
  module as it reads it, and a per-bit loop inside the AND-OR mux functions made that grow from 17 s
  at 16 PEs to 154 s at 32 and over 13 hours, unfinished, at 64. Word-wide, it takes 2 s at 64.

**Checks.**

- `gmt_ffs`, `gmt_rr_pick`, `gmt_popcnt`: a Yosys SAT miter against the loop each replaces, at N = 1,
  2, 3, 4, 6, 16, 18, 64, 128, all inputs: equal. For `gmt_rr_pick`, every pointer value, with the
  mask from the loop's definition, and its `cur_o` and `nxt_o` checked against that definition.
- `gmt_l1_wcb` against the version at `HEAD`, Yosys sequential equivalence (`equiv_simple -seq 2`,
  `equiv_induct`): 32 entries at 4 PEs, 20,823 points proven (13 hours); 8 entries at 4 and 16 PEs,
  5,987 and 5,990 points. 32 entries at 16 PEs was stopped unfinished.
- `gmt_l1` against `main`, the same way, banks and WCB as black boxes whose outputs are free inputs
  shared by both sides (`equiv_induct -ignore-unknown-cells`): 1,472 points at 4 PEs, 3,735 at 16.
  At 64 PEs (12,909 points) the proof was still in its first pass after 2.5 hours. [Likely] The 4-
  and 16-PE proofs cover it, since the RTL changes with `N_PE` only through loop bounds and widths.
- The masks are loaded every cycle so that this induction closes: one held between advances is
  correct from reset, but its proof fails (157 points unproven), since induction starts from any
  state.
- Each kind of proof was checked with one-line mutants, which it caught: one in `gmt_ffs`; two in
  `gmt_rr_pick` (the search above the pointer skipping the pointer's own bit, `nxt_o` without the
  +1); one in the WCB; two in the L1 (a bank's select putting prefetch ahead of demand, the store
  mask update's arms swapped). `gmt_popcnt` had none; its miter shares the harness of the first two.
- `tb/l1/run.sh`: four runs of 300,000 cycles clean, with the same counts before and after the
  masks; its three negative controls (no O1, O2, O3) each caught.
- `run_all.sh` with `SKIP_SYNTH=1`: ALL PASSED, 33 checks, including legal parameters up to 64 PEs.
  It ran before the word-wide muxes and the registered masks; the final L1 is proved equal to `main`
  above.
- `make lint`: 0 warnings.

### 5.11 Register slices on the L1 request ports

`gmt_l1_inq` puts a `gmt_skid` on each requester's port, between the requesters and `gmt_l1`, which
breaks the request and ready loop of Section 5.10. A request reaches the L1 a cycle later;
throughput stays one request per requester per cycle. All [Certain] unless tagged.

**What a slice holds still counts.** A request in a slice has left its requester, but no L1 status
counts it.
- Reads go into `rd_busy` and stores into `wcb_busy`, so the scheduler does not finish or free a
  context while one is held.
- Stores also hold SYNC and PEWAIT (`gmt_ac`, `l1_inq_st_i`). Spec 8.8 counts a store as accepted only
  once the L1 has it. Without this, a read from another requester after SYNC could pass a store
  waiting in its slice behind the store arbiter, which takes one store per cycle for the whole cache.
- `dm_any` does not count reads in a slice, as it does not count reads in a bank's retry queue: a
  context can wake from BLOCKED a little early, which costs time, not correctness.
- `gmt_l1` is unchanged, so its proofs and bench stand. The slices sit outside it because `tb/l1/`
  checks visibility across requesters at the handshake, which is stronger than spec 8.8.

**Cycles**, `sw/eval.py`, L2 latency 200, before and after the slices:

| Kernel | 16 PEs | Change | 64 PEs | Change |
|---|---|---|---|---|
| nussinov | 82533 -> 82662 | +0.16% | 43347 -> 43321 | -0.06% |
| policy F16 | 23174 -> 23505 | +1.43% | 18925 -> 18889 | -0.19% |
| policy I32 | 14699 -> 14326 | -2.54% | 13419 -> 13278 | -1.05% |
| bsw | 15761 -> 15767 | +0.04% | 18907 -> 18909 | +0.01% |
| pairhmm | 29452 -> 29467 | +0.05% | 33599 -> 33608 | +0.03% |
| chain | 329738 -> 335237 | +1.67% | 569846 -> 575345 | +0.96% |
| poa | 108512 -> 108501 | -0.01% | 112854 -> 113497 | +0.57% |
| Geomean | | +0.11% | | +0.04% |

- Policy Evaluation sweeps at 64 PEs: 531, 1253, 1306, 1216 cycles, against 530, 1277, 1313, 1234.
- [Likely] The kernels that get faster do so because a cycle's delay reorders arbitration, not
  because the slice helps them.
- Spec 13.5 allows this: the L1 hit latency may rise if closure needs more stages, and the Section
  12 models should then be rerun with it.

**Timing**, `gmt_l1` behind its slices as one block (a scratch harness, `l1s_top`), 64 PEs, RVT:

| | `gmt_l1` alone | Behind its slices |
|---|---|---|
| reg2reg | 2148.7 ps | 2133.4 ps, 469 MHz |
| in2reg | 1852.7 ps | 155.9 ps |
| in2out | 1768.6 ps | none |
| reg2out | 1148.6 ps | 1071.7 ps |
| Liberty area | 230,384 um2 | 232,236 um2 (+0.8%) |
| Flops | 197,544 | 200,298 |

- No path now runs from a requester's request to its ready inside the block, and inputs reach a flop
  in 155.9 ps, so the requester side (the SQ's pick, `gmt_pe_array`) has nearly a whole cycle.
  [Likely] The request and ready loop no longer limits the chip, which has not been timed as a whole.
- The worst path is still the bank's `valid` write (Section 5.10); the 15 ps against `gmt_l1` alone
  is buffering, not a change. Paths from the slices into the store path are shorter.
- Total time at 64 PEs barely moves: 0.513 of `main` (RVT, geomean) before and after.

**Checks.**

- `make lint`: 0 warnings. `tb/leaf/` (which covers `gmt_skid`): 0 errors.
- `sw/test_random.py --pe 4 --n 10 --directed`: 13 blocks, 10 seeds each, 0 failures.
- The first regression with the slices failed one check, the WINDOW fault on an AC MEM read: the
  isolation assertion fired because a slice took an out-of-window read the AC offered in its faulting
  cycle. `main` has the same flaw, hidden by the bare L1's timing (Section 4). `gmt_ac` no longer
  offers such a read, and the check passes. `gmt_ac` at 64 PEs after the fix: reg2out 1365.2 ps
  (was 1334.8), reg2reg 1510.3 ps; it does not limit.
- Full regression with the slices and the `gmt_ac` fix (`run_all.sh`, `SKIP_SYNTH=1`): ALL PASSED,
  the same 24 sections and 42 checks as the run before the slices.

### 5.12 Control commit path: SQ slot state and RF writes decoded

At 64 PEs the PE's slowest path was the control engine's commit into the SQ: MV data, the SQ length
window check, `commit`, `cfg_we`, then about 800 ps inside `gmt_sq`. There, five updates of the slot
states `st` (fill, demand, RD_LEN restart, cancel, pop), three through variable indices, formed one
chain per bit in program order, and `cfg_we` entered at its head. All [Certain] unless tagged.

**Change.** `st_n` computes each slot's next state from its own decoded updates, with the same
precedence, so the late terms (`cfg_we`, `rd_pop_i`) only reach the last selects. The clocked block
loads `st <= st_n`.

**Checks.** Yosys sequential equivalence against the previous `gmt_sq`: 1,756 points at 1 context,
3,159 at 2, 5,968 at 4, all proven. A mutant without the pop's restart guard leaves 16 points unproven.
`make lint` is clean at 1, 2, and 4 contexts.

**Timing**, `gmt_pe` at 64 PEs:

| | Before | After |
|---|---|---|
| RVT | 2298.5 ps, 435 MHz | 2125.6 ps, 470 MHz |
| SLVT | 1902.5 ps, 526 MHz | 1782.8 ps, 561 MHz |
| Liberty area (RVT) | 49,102.5 um2 | 48,682.7 um2 |

- The commit path then ended in `gmt_rf`: its three write ports were indexed writes, chained the same
  way, with the control engine's write at the head.

**`gmt_rf` writes decoded per register.** Each register picks control (if no CU write hits it), else
CU1, else CU0, so the late control hit drives only the last select. Yosys sequential equivalence
against the previous `gmt_rf`: 1,440 points at 1 context, 2,464 at 2, 4,512 at 4, all proven; a
mutant that lets control win over CU0 is caught.

| `gmt_pe`, 64 PEs | SQ per slot | And RF per register |
|---|---|---|
| RVT, reg2reg | 2125.6 ps | 1896.8 ps, 527 MHz |
| RVT, in2reg | 1959.0 ps | 1959.0 ps, 510 MHz |
| SLVT, reg2reg | 1782.8 ps | 1629.7 ps, 614 MHz |
| SLVT, in2reg | 1645.1 ps | 1645.1 ps, 608 MHz |
| Liberty area (RVT) | 48,682.7 um2 | 38,197.0 um2 (-21.5%) |

- The control commit path no longer limits the PE. Register to register, the limit is E1b (the WB
  bypass into an FP16 add, Section 5.9).
- The worst path into a register now starts at an input, `cur_ctx_i`, and runs through the SQ's head
  data into compute issue. `cur_ctx_i` comes from a flop in `gmt_pe_array` and flips only with every
  pipeline empty and frozen (an assertion there), so [Likely] a real flow could treat it as
  multicycle. Taken as single-cycle, the PE is 1959.0 ps with RVT.
- The area drop is the RF: three 1024-bit shifters per context are gone.

### 5.13 L1 bank: valid and PLRU writes decoded

With RVT, the L1's slowest path at 64 PEs was inside `gmt_l1_bank`: the fill's set index, a read of
that set's valid bits, the victim pick, then `valid[fl_set][vic] <= 0`, an indexed write that Yosys
lowers to a shifter with a linear overflow chain (about 680 ps). All [Certain] unless tagged.

**Change.** `valid_n` and `plru_n` give each set and way its next value from the decoded set and way of
each update, in the old program order: the fill clears its victim, an install sets its way, invalidate
clears all, and a fill's PLRU touch wins over a hit's in the same set.

**Checks.** Yosys sequential equivalence against the previous bank, SRAMs as black boxes: 5,227 points
at 4 PEs (one 8 KB bank), 6,817 at 16 PEs, 5,553 at 64, all proven. A mutant that lets an install win
over invalidate leaves 256 points unproven. `tb/l1/run.sh`: the same counts as before, negative
controls caught. `make lint`: 0 warnings. With the SQ, RF, and bank changes all in, the full regression
passes (24 sections, 42 checks) and the 16-PE kernel cycle counts are unchanged.

**Timing**, `gmt_l1` behind its request slices, 64 PEs:

| | Before | After |
|---|---|---|
| RVT | 2133.4 ps, 469 MHz | 2077.3 ps, 481 MHz |
| SLVT | 1833.4 ps, 545 MHz | 1833.4 ps, 545 MHz |
| Liberty area (RVT) | 232,236 um2 | 218,803 um2 (-5.8%) |

- With RVT the gain is 56 ps because the next path was close behind: the MSHR join. A priority chain
  finds the matching MSHR (`mm_i`) and a free waiter slot (`wf_i`); their product with the waiter
  count indexes writes into the waiter arrays (`w_rid[mm_i][wf_i] <= ...`), which become shifters with
  linear overflow chains, the same pattern again.
- With SLVT the worst path was, and still is, the store path: from the request slice, the store pick,
  the request mux, the WCB line match over 128 entries, `ins_ready`, the bank's accept, and the tag
  address. [Guessing] The two rank differently because the store path carries large fanouts, which
  SLVT speeds up less.
- At 64 PEs the L1 now sets the chip clock: 481 MHz with RVT (PE 1959.0 ps) and 545 MHz with SLVT (PE
  1645.1 ps).

### 5.14 L1 bank: MSHR searches and writes decoded

With RVT, the L1's slowest path after Section 5.13 was the MSHR join: priority loops found the matching
MSHR (`mm_i`) and a free waiter (`wf_i`), and their product with the waiter count indexed writes into
the waiter arrays (`w_rid[mm_i][wf_i] <= ...`), shifters with linear overflow chains. All [Certain]
unless tagged.

**Change.** The three searches (matching MSHR, free MSHR, free waiter) are `gmt_ffs` trees. Every MSHR
field gets its next value per entry and waiter from the trees' one-hot outputs, in the old program
order: a store marks its MSHR no-install, a join adds a waiter, an allocation resets the entry and adds
a demand read's waiter, a fill marks its entry started, the last beat frees it, and invalidate marks
every entry no-install. Each write is gated by the search that found its entry, so a one-hot is never
empty when used.

**Checks.** Yosys sequential equivalence against the Section 5.13 bank, SRAMs as black boxes: 5,449
points at 4 PEs (one 8 KB bank), 8,607 at 16, 5,999 at 64, 5,606 with 4 MSHRs per bank, 6,097 with 4
contexts, all proven. A mutant that lets a waiter set by an allocation survive the last beat leaves 8
points unproven. `tb/l1/run.sh`: the same counts as before; its O2 and O3 negative controls now patch
the rewritten lines and give the same stale counts as before (294 and 67). `make lint`: 0 warnings.
The full regression passes (24 sections, 42 checks), and the 16-PE kernel cycle counts are unchanged.

**Timing**, `gmt_l1` behind its request slices, 64 PEs:

| | Before | After |
|---|---|---|
| RVT | 2077.3 ps, 481 MHz | 2068.5 ps, 483 MHz |
| SLVT | 1833.4 ps, 545 MHz | 1833.4 ps, 545 MHz |
| Liberty area (RVT) | 218,803 um2 | 193,252 um2 (-11.7%) |

- The MSHR join is gone, but the next path was 9 ps behind it: the store path, which already set the
  SLVT figure. In one cycle it runs from the request slice through the store pick, the request mux, the
  WCB line match over 128 entries, `ins_ready`, the bank's store accept and read grant, the L1's
  `req_ready_o`, and back into the slice.
- That path is logic the RTL asks for, not a chain Yosys made from a loop or an indexed write, so
  shortening it means changing behavior (Section 7, item 1).

## 6. Reproduce

```sh
export ASAP7_SC=<asap7sc6t_26 checkout> ASAP7_SRAM=<asap7_sram_0p0 checkout>
MAPPER=yosys SYNTH_OPTS="-noshare -extra-map +/choices/kogge-stone.v" TAG=ns syn/asap7/run.sh gmt_pe
MAPPER=yosys VT=SLVT SYNTH_OPTS="-noshare -extra-map +/choices/kogge-stone.v" TAG=ns syn/asap7/run.sh gmt_pe
GMT_EVAL_PE=16 /opt/homebrew/bin/python3.11 sw/eval.py kernels policy ttail link
/opt/homebrew/bin/python3.11 sw/test_random.py --pe 4 --n 10 --directed
SKIP_SYNTH=1 ./run_all.sh
```

For `main`, run the same commands in a checkout of `main` with this branch's `syn/asap7/run.sh`,
`gates_map.v`, and `buftree.py` copied in.

The adder proof, with the old module saved from `main` under the name `gmt_f16_add_old`:

```sh
git show main:rtl/gmt_f16_add.sv | sed 's/module gmt_f16_add (/module gmt_f16_add_old (/' > old.sv
yosys -p "read_verilog -sv old.sv rtl/gmt_f16_add.sv; proc; opt_clean; \
  miter -equiv -flatten -make_outputs -ignore_gold_x gmt_f16_add_old gmt_f16_add miter; \
  hierarchy -top miter; flatten; opt -fast; sat -verify -prove trigger 0 miter"
```

The L1 proof (Section 5.10), against `main` saved as `gmt_l1_old`, banks and WCB as black boxes.
`opt -nodffe -nosdff` keeps `equiv_make` from pairing wires that are aliases on one side only, and
`-ignore-unknown-cells` lets the induction treat the black boxes' outputs as shared free inputs:

```sh
git show main:rtl/gmt_l1.sv | sed 's/^module gmt_l1 (/module gmt_l1_old (/' > l1_old.sv
yosys -p "read_verilog -sv -DGMT_N_PE=16 rtl/gmt_pkg.sv rtl/gmt_ffs.sv rtl/gmt_rr_pick.sv \
  rtl/gmt_popcnt.sv rtl/gmt_l1_bank.sv rtl/gmt_l1_wcb.sv l1_old.sv rtl/gmt_l1.sv; \
  blackbox gmt_l1_bank gmt_l1_wcb; hierarchy -check; proc; flatten; opt -nodffe -nosdff; opt_clean; \
  equiv_make gmt_l1_old gmt_l1 eq; hierarchy -top eq; equiv_simple -seq 2; \
  equiv_induct -ignore-unknown-cells; equiv_status -assert"
```

The WCB proof is the same with `gmt_l1_wcb`, without the black boxes, and with
`-DGMT_WCB_ENTRIES=8` to finish in about two hours rather than thirteen.

## 7. Open

1. Shorten the L1's store path, now its slowest at both VTs (Section 5.14): for example, register
   `ins_ready` so the WCB match is not in the same cycle as the bank's accept, or let a bank grant a
   read without waiting on the store accept. Either changes behavior, so it needs cycle counts and the
   regression, not a proof.
2. Get a timing-driven mapping: ABC without its sizing commands plus `buftree.py`, or an ABC build
   without the `sclSize.c` assertion.
3. Gate synthesis of the branch with `make synth`, and the Genus PD3 sweep on the N22 kit.
4. Reschedule Chain to recover its 7.8% at 16 PEs, 15.6% at 64.
5. Fold the split into `spec.md` 5.7 and 12.5 if it merges (`optimization.md` Section 8).
6. Time the chip at 64 PEs as a whole: only blocks have been timed, each with zero input and output
   delay, so paths across blocks are unchecked.
7. Time `main`'s L1 at 64 PEs, which the 64-PE ratios leave out and which [Likely] favors `main`.
