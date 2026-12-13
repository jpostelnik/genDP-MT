# Batched PE array

Status: applied in the RTL on branch `rtl/batched`, switchable (Section 4) | 2026-12-03, timing
2026-12-05

**Summary.** Split the 64-PE chain into 4 batches of 16 PEs, and let each batch run its own task.
GenDP does the same thing with 16 independent arrays of 4 PEs. Each batch is a complete 16-PE
GenDP-MT slice, with its own AC, stream engines, loop FIFO, and contexts. The L1, AXI port, loader,
task queue, and CSRs stay shared. Kernels need no change, because they read `N_PE` and PEID at run
time, so a batch looks to them like today's 16-PE array. For independent items the throughput
ceiling over today's 1 x 64 rises 3.2x to 3.6x for Policy Evaluation, 1.4x for Nussinov, and 1.06x to
1.19x for the streaming kernels. A single item runs at 16-PE speed: about 2x slower for Nussinov
n = 256.

**Measured (Section 6.1).** The shared L1 takes most of the ceiling. With one item per slice, split
mode gains 1.65x to 1.77x for Policy, 1.18x to 1.24x for BSW and PairHMM, and nothing for POA and
Nussinov. With two items per slice, 8 resident in all, Policy thrashes the 256 KB L1 and runs at
0.37x to 0.65x of joined mode. On ASAP7 the clock drops 1.4% (RVT, 483 to 476 MHz) and 1.0% (SLVT,
545 to 540 MHz); the L1's store path still sets it (Section 6.2).

Tags follow `spec.md`: [Certain] read or measured, [Likely] strong inference, [Guessing] an estimate.

## 1. What GenDP does

- [Certain] 16 integer arrays of 4 PEs, each with its own control thread. They can be chained into
  one 64-PE array (spec 2.1, paper Sec. 3.1).
- [Certain] The GenDP baseline runs in `eval/gendp_baseline` measure one array and multiply by 16:
  each array takes its own batch of pairs (`bsw_summary.py`, "x16 arrays").
- GenDP-MT chose the opposite: one array of 64 PEs (requirement R2), sharing only in time (spec 1.2,
  "Running two programs at once on different parts of the array" is a non-goal). This proposal
  reverses that non-goal. It keeps R2 in that the PEs stay one physical chain, which can still run as
  one array (Section 4).

## 2. Why

RTL cycle counts from `pe64-evaluation.md` Section 6. Its throughput gain is 64 PEs over 16 on the
same work. Four independent 16-PE batches give at most 4x over 16 PEs, so the last column is the
ceiling on what batching gains over today's 1 x 64.

| Kernel | 64 PEs over 16, one item | 4 x 16 over 16, ceiling | 4 x 16 over 1 x 64, ceiling |
|---|---|---|---|
| Policy F16 | 1.24x | 4x | 3.2x |
| Policy I32 | 1.11x | 4x | 3.6x |
| Nussinov | 2.88x | 4x | 1.39x |
| BSW | 3.37x | 4x | 1.19x |
| PairHMM | 3.52x | 4x | 1.14x |
| POA | 3.79x | 4x | 1.06x |

- [Certain as arithmetic] The ceiling assumes four batches never slow one another down.
- [Guessing] They will, through the shared L1 (256 KB for up to 8 resident tasks), its 128-entry
  write-combining buffer, and the one AXI port. Policy and POA are the most sensitive: POA already
  writes 2.71 bytes per cycle to L2 at 64 PEs. [Certain] Measured, they do, through the L1: Section
  6.1.
- Chain is left out: its lookback grows with `N_PE`, so 16 and 64 PEs do different work.
- Latency per item is the 16-PE figure: Nussinov n = 256 takes 82532 cycles on 16 PEs against 40963
  on 64.

## 3. Design

```
Figure B1: N_PE = 64 as 4 slices of 16

     L1: 16 banks, 16 group ports (4 per slice) + HS and TS of each slice; shared
     Task queue, scheduler, loader, CSRs, AXI: shared

  +--------------+    +--------------+    +--------------+    +--------------+
  | slice 0      |    | slice 1      |    | slice 2      |    | slice 3      |
  | HS           |    | HS           |    | HS           |    | HS           |
  |  -> PE0..15  |-J->|  -> PE16..31 |-J->|  -> PE32..47 |-J->|  -> PE48..63 |
  |  -> TS       |    |  -> TS       |    |  -> TS       |    |  -> TS       |
  | AC, loop FIFO|    | AC, loop FIFO|    | AC, loop FIFO|    | AC, loop FIFO|
  | N_CTX ctxs   |    | N_CTX ctxs   |    | N_CTX ctxs   |    | N_CTX ctxs   |
  +--------------+    +--------------+    +--------------+    +--------------+

  J: join, used only in 1 x 64 mode (Section 4): the last PE of a slice feeds the first of the next.
```

| Block | Today | Batched |
|---|---|---|
| PE array | 1 chain of 64 | 4 chains of 16; PEID and `N_PE` (PECSR, ACSR) read slice-relative |
| AC, HS, TS | 1 each, banked by context | 1 each per slice |
| Loop FIFO | 6144 words, windows per context | One per slice, each 6144 words, as a 16-PE array has today |
| Switch control | One `freeze`, `cur_ctx`, `pipe_empty` tree over 64 PEs | One per slice, over 16 PEs; slices switch independently |
| Scheduler | Binds a task to the lowest FREE context | Binds to the lowest FREE (slice, context); per-slice selection as today |
| Loader | Writes one context's banks in every PE | Writes one context's banks in one slice's PEs and AC |
| L1 requesters | 16 group ports + HS + TS = 18 | 16 group ports + 4 x (HS, TS) = 24 |
| Context ID on L1 requests, CSRs, status | `CTX_W` bits | Global context `s * N_CTX + c`, 2 more bits |

- **Kernels and images: unchanged.** [Certain] Kernels take the chain length from PECSR and ACSR
  (spec 6.5) and their PE indices from PEID. Only the host's task builders change, since some
  arguments scale with `N_PE` (BSW's reference padding, for example): they use 16.
- **Different kernels may run in different slices at once.** Each slice has its own instruction
  banks, so this costs nothing beyond what batching already needs.
- **SPM windows: unchanged.** SPM is per PE, so a slice's PEs belong to it alone.
- **L1 arbitration depth: unchanged.** [Certain] The request trees pad to a power of 2: 18 and 24
  requesters both build 32-leaf trees, 5 levels. The wider fan-out still costs the store path
  30 ps (Section 6.2).

## 4. Fixed split or switchable

Two ways to offer the split:

- **Fixed, at build time.** A parameter `N_SLICE` (1 or 4) selects today's design or four
  independent slices. `N_SLICE = 1` must be identical to today, cycle for cycle.
- **Switchable at run time**, as GenDP's arrays can chain. A `MODE` CSR, written only while every
  context is FREE, picks 4 x 16 or 1 x 64. In 1 x 64 the joins connect the slices, slice 0's AC and
  stream engines drive the chain, and slices 1-3 follow slice 0's `freeze` and `cur_ctx`. The
  scheduler binds tasks only to slice 0's contexts.

The run-time version is the fixed version plus three link muxes, the follower logic, and a scheduler
mode. [Guessing] It is about a quarter more work than the fixed version. Either way the first step
is the fixed version, since the run-time version needs every slice to work alone first.

### 4.1 As built

```
Figure B2: as built, N_PE = 64, N_CTX = 2 (4 slices of 16)

  Shared: CSRs (MODE at 0x02C), loader, task queue, scheduler (one switch engine per slice), AXI

  Split (MODE = 1): four chains of 16, one per slice s = 0..3, running at once

     HS s --> [PE 0-3] --> [PE 4-7] --> [PE 8-11] --> [PE 12-15] --> TS s
                 ^                                         |
                 +------------- loop FIFO s <--------------+

     AC s runs contexts 2s and 2s+1 (global numbering). PEID reads 0..15; PECSR and ACSR read 16.

  Joined (MODE = 0, reset): one chain of 64, run by slice 0

     HS 0 --> [PE 0-15] -J-> [PE 16-31] -J-> [PE 32-47] -J-> [PE 48-63] --> TS 0
                 ^                                                 |
                 +------------------- loop FIFO 0 <----------------+

     AC 0 runs contexts 0 and 1. AC, HS, TS, and loop FIFO of slices 1-3: idle and frozen.
     PEID reads 0..63; PECSR and ACSR read 64.

  L1: 256 KB, 16 banks, 24 ports: one per group of 4 PEs (16) + HS and TS of each slice (8)

  [PE a-b]: a group of 4 PEs sharing one L1 port (split), or one slice's 16 PEs (joined).
  J: the last PE of a slice feeds the first PE of the next.
```

- **Parameter.** `N_SLICE` defaults to `min(4, 8 / N_CTX)` from 16 PEs up, else 1; `-DGMT_N_SLICE`
  overrides it. `NG_CTX = N_SLICE * N_CTX` may not pass 8, the width of IRQ_STATUS's DONE and FAULT
  fields, so `N_CTX = 4` builds 2 slices. At 16 PEs the default is 4 slices of
  4 PEs, GenDP's own array size. [Certain]
- **MODE CSR at 0x02C**, bit 0 SPLIT, reset 0 (joined). A write is ignored unless `N_SLICE > 1`, BUSY
  is 0, and the task queue is empty, so no chain, tree, or context is in use when the links re-mux.
  A change drops the loader's image residency: joined and split write different PEs' banks for the
  same context number. CFG reports `N_SLICE` in `[20:17]`.
- **Contexts are global**: context `c` of slice `s` is `s * N_CTX + c`, in the CSR blocks, IRQ bits,
  L1 requests, and status. Joined, only slice 0's contexts take tasks, so the host sees today's
  numbering.
- **Dispatch**: context 0 of every slice before context 1 of any, lowest slice first.
- **Joined**: slice 0's AC and stream engines drive the chain; the other slices' engines stay idle
  and frozen. Every PE follows slice 0's `freeze`, `cur_ctx`, and PESTART through follower flops
  with the same 2-stage latency, and per-context PE inputs (windows, loader enables, clears) come from
  slice 0's contexts. The last slice's tail FIFO serves as slice 0's tail.
- **Split**: PEID is `p % SL_PE`, and PECSR and ACSR read `SL_PE` as `N_PE`.
- **Loop FIFO**: one full-size FIFO per slice (decision 2).

## 5. Costs

- **SRAM:** [Certain as arithmetic] three more loop FIFOs, 72 KB, and three more AC instruction
  memories, 24 KB: 96 KB more, 9.6% over the 1000 KB default. Dividing today's loop FIFO four ways
  instead would cost nothing, but would cut each slice's window to 768 words per context, a quarter
  of GenDP's depth, which shortens the longest BSW, PairHMM, and POA passes.
- **Logic:** 3 more ACs, HS/TS pairs, and per-slice scheduler state. [Certain] Measured on ASAP7
  (Section 6.2): about 68,800 um2 of liberty area, two PEs' worth, 3.1% of the 64 PEs.
- **Timing:** [Certain] measured on ASAP7 (Section 6.2): the clock drops 1.4% with RVT (2068.5 to
  2098.9 ps, 483 to 476 MHz) and 1.0% with SLVT. The L1's store path still sets it. The
  per-slice control trees made the PE array faster.

## 6. Verification

- `N_SLICE = 1` (or `MODE` = 1 x 64): the full regression and identical cycle counts on every kernel.
- Each kernel on each slice alone: golden-exact against the ISS.
- Four tasks at once, same kernel and mixed kernels, with contexts switching inside slices: every
  result golden-exact, and no slice's results depend on what the others run.
- The L1 ordering bench with 24 requesters, and its negative controls.
- Measure: throughput of 4 x 16 against 1 x 64 on every kernel with four independent items, at
  L2 latency 200, to replace the Section 2 ceilings with measured numbers.
- Timing: ASAP7 block timing of the changed blocks against the RTL before the split.

### 6.1 Results (2026-12-03)

Correctness, all [Certain]:

- **Joined is today's array.** Every kernel at 16 and 64 PEs, sized as `sw/eval.py` sizes it, on the
  default build against `-DGMT_N_SLICE=1`: identical cycle counts, output bytes, status records, and
  AXI statistics (`sw/test_batched.py --joined`).
- **Split is exact.** At 16 PEs (4 slices of 4), every task golden-exact and bit-identical to its
  solo run on a 4-PE build: 11 rotations putting every kernel on every slice, random mixes filling
  all 8 contexts under random QUANTUM, SW_THRESH, and latency, faults and an abort in one slice
  beside kernels in the others, and joined -> split -> joined with one image reused across both
  switches. Also at 2 slices x 4 contexts and 4 slices x 1 context. Two mutants fail it: no
  residency flush on a MODE change, and absolute PE IDs in split mode.
- **L1 ordering bench** at 12 requesters (16 PEs), with its three negative controls.
- **Full regression** (`SKIP_SYNTH=1 ./run_all.sh`): all 28 sections pass.

Throughput at 64 PEs, `N_CTX = 2`, L2 latency 200, no AXI stalls (`sw/eval_batched.py`). Items are
sized for 16 PEs so both modes do the same work; cycles are whole runs, image loads included.
Ceiling is 4 x (one item on 1 x 64) / (one item on 4 x 16).

| Kernel | One item, 1 x 64 | One item, 4 x 16 | 4 items, gain | 8 items, gain | Ceiling |
|---|---|---|---|---|---|
| Nussinov n = 256 | 44800 | 83860 | 0.97x | 0.92x | 2.14x |
| Policy F16 1024 x 8 | 20510 | 21000 | 1.65x | 0.37x | 3.91x |
| Policy I32 512 x 4 | 14770 | 14210 | 1.77x | 0.65x | 4.16x |
| BSW, reference 64 | 6300 | 16660 | 1.24x | 1.29x | 1.51x |
| PairHMM, reference 64 | 10920 | 30660 | 1.18x | 1.18x | 1.42x |
| POA, sequence 64 | 32340 | 110250 | 1.02x | 1.04x | 1.17x |

- [Certain] Policy F16, 8 items split: the L1 hit rate falls from 94% to 56-62%, each item reads
  about 300 KB from L2 instead of 39 KB, and stalls are 80% of its run time. Eight resident working
  sets overflow the 256 KB L1, and the two contexts of each slice evict each other at every switch
  (1230 switches against 157 joined).
- [Certain] Policy F16, 4 items split: the hit rate stays at 94%, but each item stalls 40-54% of its
  run against 9% alone, so even fitting working sets contend for the L1.
- [Guessing] Nussinov loses for the same reason; not profiled.
- [Likely] Split mode pays when the resident working sets fit in the L1: Policy with one item per
  slice, and the streaming kernels. Ways to widen that: restrict split mode to one context per slice,
  partition the L1 with the descriptor's WAYMASK, or a larger L1 in split builds. None is built.

### 6.2 Timing on ASAP7 (2026-12-05)

Block timing at 64 PEs by the method of `spec/pe64-results.md`: ASAP7 TT, `MAPPER=yosys` (no ABC),
`-noshare`, Kogge-Stone adders, `syn/asap7/sta.py`, each block alone with zero input and output
delay. "Before" is 435440c, the RTL this branch started from, timed the same way. All [Certain]
unless tagged.

| Block, 64 PEs | Before | Batched | Slowest path, batched |
|---|---|---|---|
| `gmt_l1` behind its request slices, RVT | 2068.5 ps, 483 MHz | 2098.9 ps, 476 MHz | Store pick, WCB match, bank grant, ready back to the slice |
| `gmt_l1` behind its request slices, SLVT | 1833.4 ps, 545 MHz | 1852.3 ps, 540 MHz | The same |
| `gmt_pe`, RVT | 2017.6 ps | 2017.6 ps | Unchanged |
| `gmt_pe`, SLVT | 1695.9 ps | 1695.9 ps | Unchanged |
| `gmt_hs_ts`, RVT | 1703.1 ps | 1703.1 ps | Unchanged |
| `gmt_pe_array`, PEs as black boxes, RVT | 1801.0 ps | 1186.5 ps | A tail FIFO's indexed write |
| `gmt_ac`, RVT | 1516.7 ps | 1511.9 ps | Unchanged |
| `gmt_sched`, RVT | 833.4 ps | 1411.6 ps | Watchdog compare into the fault-pending write |

- **The clock drops 1.4% with RVT and 1.0% with SLVT**: 483 to 476 MHz and 545 to 540 MHz. The L1
  still sets it, through the same store path, now 80 logic levels instead of 78. Of the extra
  30.4 ps (RVT), about 7 are in the store pick, 7 in the bank's read grant, and 16 in the ready
  fanned back to 24 request slices instead of 18, which takes one more buffer level. The request
  tree keeps its depth (Section 3); the wider fan-out costs the time.
- **Joined mode runs 1.5% longer (RVT) than before the split**, since its cycles are identical
  (Section 6.1). The split-mode gains in Section 6.1 shrink by the same factor.
- **The PE array got faster.** Its worst path was the fault-code priority over 64 PEs; each slice
  now picks over its own 16. [Likely] The tail FIFO write, now its worst path, was there before at
  the same delay.
- **The scheduler is slower and 5.6x larger** with four switch engines (liberty area 1,325 to
  7,375 um2), but still 687 ps under the L1.
- **Area, logic only** (RVT liberty area; [Likely] SRAM macros excluded): L1 +8,943 um2 (+5.1%),
  scheduler +6,050, PE array +11,789 (three tail FIFOs and the follower flops), three more AC and
  HS/TS pairs +41,998. [Certain as arithmetic] About 68,800 um2 in all: two PEs' worth (34,207
  each), 3.1% of the 64 PEs. The PE itself grows 0.4 um2.

Not covered:

- Paths across blocks, in particular the joins: in `gmt_pe_array` a mux picks each slice's first
  PE's link input, which the black-box run cannot see. [Likely] One mux level on a PE-to-PE link
  path; not timed.
- 16 PEs, where the L1 request tree grows from 8 to 16 leaves (6 to 12 requesters).
- Absolute clocks: Yosys without ABC is pessimistic. Both sides are timed the same way, so
  [Likely] the differences hold.

Reproduce, in this branch and in a worktree at 435440c:

```sh
export ASAP7_SC=<asap7sc6t_26 checkout> ASAP7_SRAM=<asap7_sram_0p0 checkout>
export MAPPER=yosys N_PE=64 SYNTH_OPTS="-noshare -extra-map +/choices/kogge-stone.v"
TAG=bat syn/asap7/run.sh gmt_pe            # also VT=SLVT; likewise gmt_ac, gmt_sched, gmt_hs_ts
```

`gmt_pe_array` was timed with `blackbox gmt_pe` added to the generated `synth.ys` before
`hierarchy`. The L1 was timed through the scratch wrapper of `spec/pe64-results.md`, which
instantiates `gmt_l1_inq` and `gmt_l1` as `gmt_top` does, with its context ports widened to
`NG_CTX` on this branch.

## 7. Open decisions

1. Fixed at build time, or switchable at run time (Section 4). Decided 2026-12-03: switchable.
2. Loop FIFO: one full-size FIFO per slice (96 KB more SRAM) or today's FIFO divided four ways.
   Built: one full-size FIFO per slice, so a slice keeps GenDP's depth.
3. Slice count: fixed at 4, or a parameter (2, 4, 8, ...). Built: the parameter `N_SLICE`
   (Section 4.1).
4. L1 contention in split mode (Section 6.1): leave it to the host, or limit split mode to one
   context per slice, or partition the L1 by WAYMASK.
