# GenDP-MT with independent PE arrays

This report evaluates one change to GenDP-MT: running its 64 PEs as several independent arrays instead of one 64-PE array.
What is not repeated here (the kernels, how results are checked against GenDP, GenDP's own numbers) is as in
`evaluation_report.md`, which evaluated GenDP-MT with one 64-PE array.

## Verdict: is the design worth it?

**What it is good for:**
- **Nussinov on long RNAs (256 to 1,022 bases): GenDP-MT is much faster than GenDP, and the gap grows with length.** GenDP's
  fast 8-bit mode only holds n <= 255; above that it folds one 32-bit RNA per array at about 0.46-0.47 add-max per cycle per PE.
  GenDP-MT is 1.7x faster at n = 256 and 2.75x at n = 350 (8 RNAs, Table 6), and 4.4x at n = 510 (one RNA on 64 PEs,
  `evaluation_report.md` section 4). Many real RNAs fall in this range, for example bacterial RNase P RNA (the 350-base RNA
  here) and other structural RNAs of a few hundred bases. Ribosomal RNAs (16S, about 1,500 bases) and longer RNAs exceed
  GenDP-MT's 1,022-base limit as well.
- **Policy Evaluation with 1,024 states**, which does not fit in GenDP's 512-word scratchpad (Table 7). This is a memory-capacity
  win more than a performance one: a 16-core CPU sweeps these problems at about the same speed (GenDP-MT 0.9x to 1.9x at an
  assumed 2 GHz, `evaluation_report.md` section 10.2).
- It handles both small and large tasks: 4 x 16 for many small tasks, one 64-PE array for one large task. On GenDP's
  own workloads, splitting is 1.6x to 2.7x faster than the first-evaluated design on BSW and PairHMM (Table 1).

**What it costs:**
- On GenDP's own workloads GenDP is 1.9x to 7.7x faster (BSW 7.7x, PairHMM 3.6x, POA 1.9x,
  Chain 5.3x; Table 1), mainly because each GenDP-MT PE takes more cycles per cell (BSW 4.5x, of which an estimated 1.85x is from
  having no 8-bit mode, section 2.1).
- Small instances of the new algorithms: GenDP is 2.4x to 5.7x faster on RNAs up to n = 255, and at least 3.7x faster on the
  Policy problems GenDP can hold (Tables 6 and 7; GenDP's Policy numbers are a lower bound on its time).
- About 1.8x GenDP's area (estimate, 1.4x to 2.0x; `evaluation_report.md` section 11), plus about 96 KB for the independent
  arrays. Clock speed not known.
- A 16-core CPU is faster on Nussinov than a 16-PE GenDP-MT (0.16x to 0.57x at an assumed 2 GHz) and close on Policy
  Evaluation (`evaluation_report.md` section 10). The design's synthesis so far reaches 215 to 483 MHz (section 11), not 2 GHz.
- The second thread context gains 1.01x to 1.10x (`evaluation_report.md` section 6).

**Bottom line:** as a replacement for GenDP this is a negative result: it is slower on everything GenDP already runs and on
short RNAs. Its clear win is Nussinov on long RNAs, 1.7x to 4.4x faster than GenDP from 256 to 510 bases, growing with length.
For Policy Evaluation it adds capacity, not speed. Of the two additions, independent arrays are worth keeping (cheap, and they
recover part of the loss on small tasks); multithreading is not.

## 1. What changes

GenDP has 16 independent arrays of 4 PEs, each with its own control, and can chain them into one 64-PE array. GenDP-MT, as
first evaluated, has only the chained form: one 64-PE array, shared in time by two thread contexts. On GenDP's BSW and PairHMM
workloads it fell far behind GenDP (`evaluation_report.md` section 9) for two reasons of similar weight: one 64-PE array
cannot be kept busy by one short alignment while GenDP runs 16 at once (4.0x lost on BSW, 2.3x on PairHMM), and
each PE is slower than GenDP's (4.5x and 2.7x; Table 4 below). Independent arrays address only the first.

The 64 PEs run as 4 arrays of 16 (8 arrays of 8 in a second build), each with its own control unit, stream engines and loop
FIFO, each running its own task. A mode register joins them back into one 64-PE array for work that needs it (Nussinov,
section 4). Multithreading is off: one context per array (section 5).

![GenDP's arrays](fig_arrays_gendp.png)

*Figure 0a: GenDP.*

![GenDP-MT, first evaluated](fig_arrays_gendpmt_first.png)

*Figure 0b: GenDP-MT as first evaluated in `evaluation_report.md`.*

![GenDP-MT, independent arrays](fig_arrays_gendpmt_batched.png)

*Figure 0c: GenDP-MT with independent arrays, the version evaluated here. Only the grouping and control of the 64 PEs change.*

| | GenDP-MT, first evaluated | With independent arrays |
|---|---|---|
| Arrays | 1 x 64 PEs | 4 x 16 (or 8 x 8), or joined 1 x 64 |
| Control unit, stream engines, loop FIFO | 1 | 1 per array |
| Tasks running at once | 1 (2 contexts take turns) | 1 per array |
| Shared by all PEs | L1, memory port, task queue (8 tasks) | the same |
| Kernels | | unchanged (they read the array size at run time) |
| Extra memory | | about 96 KB: three more loop FIFOs and control-unit instruction memories (design estimate, not synthesized) |

## 2. GenDP's workloads, compared with GenDP

The same pairs and tasks as `evaluation_report.md` section 9 (BSW: 2,048 pairs, PairHMM: 1,024 pairs, POA: GenDP's tasks 1-4),
run by kernels that produce exactly GenDP's results; every result was checked against GenDP's golden output: 0 wrong.
The remaining differences in the work done (padding, early stops) are listed in `evaluation_report.md` section 9.
GenDP-MT is timed as in `evaluation_report.md` section 9, the same way as GenDP: each task's own run time, setup excluded,
divided evenly over the arrays (for GenDP, one 4-PE array's time divided by 16). The arrays still share the L1 and the
memory port while their tasks run, so any slowdown from that is included.

| GenDP workload | GenDP-MT, first evaluated (1 x 64) | Independent arrays, joined (1 x 64) | **4 x 16** | **8 x 8** |
|---|---|---|---|---|
| BSW | 0.06x | 0.05x | **0.13x** | **0.16x** |
| PairHMM | 0.17x | 0.16x | **0.28x** | **0.31x** |
| POA | 0.52x | 0.52x | **0.54x** | not run |
| Chain | not run | 0.03x | **0.19x** | **0.27x** |

*Table 1: throughput relative to GenDP (GenDP = 1) on the same work; higher is faster. Per cycle, equal clocks assumed.
GenDP-MT at L2 latency 200; GenDP's simulator has no memory latency, which favours GenDP (section 2.1). The first-evaluated
column is the earlier version of GenDP-MT; with the same single 64-PE array, the later version used for the other columns
takes 7% (BSW) and 1% (PairHMM) more cycles; Chain was not run on the earlier version. Chain: the
first 500 anchors of each of GenDP's first 20 reads (10,000 anchors), both sides; GenDP runs Chain on its 64 PEs as one array.*

![GenDP's workloads vs GenDP](fig_batched_vs_gendp.png)

*Figure 1: Table 1 as bars. Hatched: step 3 of Table 3 (sixteen 4-PE arrays, each running alone), the most any split can reach.*

- **Splitting the array helps BSW and PairHMM: 4 x 16 runs them 2.4x and 1.7x as fast as the joined array,
  and 8 x 8 a little faster again (0.16x and 0.31x of GenDP).** Both stay well below GenDP; section 2.1
  breaks the gap down.
- **POA is about 0.5x of GenDP in both arrangements measured**, as in `evaluation_report.md`. One POA task keeps a 64-PE array
  busy (one task alone takes 3.7x longer on 16 PEs than on 64), so splitting gains little.
- **Chain is GenDP-MT's weakest workload and gains most from splitting** (5.5x with 4 x 16, 8.0x with 8 x 8):
  GenDP-MT's Chain runs faster on a smaller array (one read takes 1.4x longer on 64 PEs than on 16), unlike
  GenDP's, which uses all 64 PEs.
- **Setup is excluded on both sides, but GenDP-MT's is much larger, so this favours GenDP-MT.** GenDP's excluded setup is 37
  cycles per batch of 4 pairs; GenDP-MT's (fetching the task, loading the kernel program) is about 1,000 cycles per task
  (`evaluation_report.md` section 9). Timed over whole runs, which also includes waiting for each group of 8 tasks (the task
  queue's size) before submitting the next, 4 x 16 drops to 0.09x and 0.25x.

Table 1 assumes there are enough independent tasks to keep every array busy, as GenDP's numbers do. Table 2 instead
compares one array with one array: how fast a single GenDP-MT array gets through a task, against a single GenDP 4-PE array.

| GenDP workload | GenDP-MT, first evaluated: one 64-PE array | Joined: one 64-PE array | **4 x 16: one 16-PE array** | **8 x 8: one 8-PE array** |
|---|---|---|---|---|
| BSW | 0.91x | 0.85x | **0.52x** | **0.32x** |
| PairHMM | 2.64x | 2.60x | **1.11x** | **0.63x** |
| POA | 8.31x | 8.30x | **2.16x** | not run |
| Chain | not run | 0.03x | **0.05x** | **0.03x** |

*Table 2: per task, relative to one GenDP 4-PE array (= 1), higher is faster: GenDP's total time for all tasks on one array,
divided by GenDP-MT's summed task times on one array of the given size. Same tasks, setup excluded, L2 latency 200. The 4 x 16
and 8 x 8 columns include the slowdown from the arrays sharing the L1 and memory port. Chain: relative to GenDP's one 64-PE
array, the only arrangement GenDP runs it in.*

- **Array for array, GenDP-MT finishes a task faster on PairHMM and POA, because its arrays have more PEs.** On BSW even a
  64-PE array is slower than GenDP's 4-PE array (0.85x); on Chain every GenDP-MT array is far slower than GenDP's 64-PE array.
- **This is what matters when there are fewer tasks than arrays.** POA's data has only 4 tasks (the alignments inside a task
  depend on each other), so GenDP can use only 4 of its 16 arrays and its total time is its longest task. On those 4 tasks
  GenDP-MT is 2.2x faster than GenDP with 4 x 16 and 2.2x with the joined array (`evaluation_report.md` section 9 states
  the same case).

### 2.1 Why 4 x 16 is still below GenDP

Table 3 starts from the measured 4 x 16 result and removes one cause at a time. Each row is GenDP-MT's throughput relative to
GenDP; the factor in brackets is how much that step gains. What is left after step 3 is the gap in per-PE throughput.

| | BSW | PairHMM | POA | Chain | What the step removes |
|---|---|---|---|---|---|
| 1. 4 x 16, as measured (Table 1) | 0.13x | 0.28x | 0.54x | 0.19x | |
| 2. Each 16-PE array as if it ran alone | 0.15x (1.15x) | 0.31x (1.13x) | 0.56x (1.05x) | 0.19x (1.02x) | The 4 arrays slowing each other through the shared L1 and memory port |
| 3. Split further, into 16 arrays of 4 PEs like GenDP | 0.22x (1.50x) | 0.37x (1.19x) | 0.58x (1.02x) | 0.38x (2.02x) | PEs left idle because one task cannot keep 16 PEs busy |
| **Remaining gap: per-PE throughput** | **4.5x** | **2.7x** | **1.7x** | **2.6x** | GenDP-MT's PE needs more cycles for the same work (Table 4) |

*Table 3: rows 2 and 3 are GenDP-MT's time for all tasks on one 16-PE (or 4-PE) array with nothing else running, divided by 4
(or 16), from `evaluation_report.md` section 9. Those runs used the earlier version of GenDP-MT, which is 7% (BSW) and
1% (PairHMM) faster on a single 64-PE array, so part of step 2 may be the version change rather than sharing.
Chain: rows 2 and 3 from the same build as row 1 (RUN 0177); GenDP runs Chain as one 64-PE array, so its remaining gap compares
GenDP-MT's sixteen 4-PE arrays with that array.*

- **Step 2: sharing costs up to 15% (BSW), 13% (PairHMM) and 5% (POA)** (see the caption). Memory latency costs
  more on top: with an ideal memory (L2 latency 1, closest to GenDP's simulator, which has none), 4 x 16 as measured reaches
  0.17x (BSW) and 0.32x (PairHMM).
- **Step 3: after it, splitting has no more to give,** since that is GenDP's own layout. It matters for BSW and PairHMM, whose short
  pairs leave PEs idle, and most for Chain; POA already keeps them busy. 8 x 8 recovers part of it (0.16x, 0.31x). 16 x 4 cannot be built
  without RTL changes: each array needs at least one thread context of its own, and the design has at most 8.
- **The remaining gap, per-PE throughput, is the largest factor, and no way of splitting the array changes it.** At GenDP's own
  array size, 4 PEs, the same tasks take GenDP-MT more cycles than GenDP:

| GenDP workload | Values per PE, GenDP | Values per PE, GenDP-MT | GenDP, 4 PEs (cycles) | GenDP-MT, 4 PEs (cycles) | GenDP-MT slower by |
|---|---|---|---|---|---|
| BSW | 4 pairs at once (8-bit) | 2 pairs at once (16-bit) | 2,932,313 | 13,074,060 | 4.5x |
| PairHMM | 1 pair (32-bit) | 1 pair (32-bit) | 24,827,172 | 66,302,960 | 2.7x |
| POA | 1 alignment (32-bit) | 1 alignment (32-bit) | 82,357,164 | 142,722,951 | 1.7x |
| Chain, 64 PEs | 1 anchor (32-bit) | 1 anchor (32-bit) | 166,100 | 4,888,540 | 29.4x |

*Table 4: same tasks, setup excluded, L2 latency 200 (`evaluation_report.md` section 9). GenDP's widths from its host code
(`bsw.cpp`: batches of `SIMD_WIDTH8` pairs; `phmm.cpp`, `poa.cpp`, `chain.cpp`: `simd = 0`); GenDP-MT has 32-bit, 2 x 16-bit and
2 x 16-bit float modes, and no 8-bit mode. Chain at 64 PEs, the only array size GenDP runs it on (Chain rows: RUN 0176, 0177).*

**Estimated effect of 16-bit instead of 8-bit values (BSW only).** GenDP packs four BSW pairs into each PE using 8-bit values;
GenDP-MT has no 8-bit mode, so it packs two. `evaluation_report.md` section 5 measured what doubling the lanes is worth on
GenDP-MT's BSW: going from one 32-bit pair to two 16-bit pairs per PE made it 1.84x to 1.86x faster. Assuming a further
doubling to four 8-bit pairs would gain the same, an 8-bit mode would make BSW about 1.85x faster (at most 2x), and BSW's
per-PE gap would shrink from 4.5x to about 2.4x. The rest is GenDP-MT's kernel taking more
cycles per cell. This is an estimate: GenDP-MT has no 8-bit mode to measure (its fourth data format is reserved).

For PairHMM, POA and Chain both designs use 32-bit
values, so all of their gap is more cycles per cell. On Chain GenDP takes 16.6 cycles per anchor and GenDP-MT 489. Which parts of GenDP-MT's PE cause the extra cycles was not measured.

## 3. Throughput on 8 independent tasks per kernel

A second test with 8 independent tasks per kernel; a task is one complete problem (Nussinov: one RNA of n = 256; Policy Evaluation: 1,024 states x 8 nonzeros
(F16) and 512 x 4 (I32), 8 sweeps; BSW and PairHMM: a 64-row reference against a 256-long query; POA: a 300-node graph against
a 64-long sequence), every task checked. GenDP is not in this test.

| Kernel | 4 x 16 vs 1 x 64, 1 context per array | 1 context, if arrays never slowed each other | 4 x 16 vs 1 x 64, 2 contexts per array | One task alone: time on 16 PEs vs 64 |
|---|---|---|---|---|
| nussinov | 1.00x | 2.15x | 0.92x | 1.86x |
| policy F16 | 1.26x | 3.91x | 0.37x | 1.02x |
| policy I32 | 1.87x | 4.16x | 0.65x | 0.96x |
| bsw | 1.03x | 1.51x | 1.29x | 2.64x |
| pairhmm | 1.17x | 1.42x | 1.18x | 2.81x |
| poa | 1.08x | 1.17x | 1.04x | 3.41x |

*Table 5: speedup from splitting, higher is faster, at the same number of contexts per array (2-context column: 8 contexts
split vs 2 joined). Column 2: 4 x (one task on 64 PEs) / (one task on 16 PEs).
Last column: how many times longer a single task takes on one 16-PE array than on all 64 PEs.*

![8 independent tasks](fig_batched_items.png)

*Figure 2: columns 1 and 3 of Table 5.*

- With one context per array, splitting gains up to 1.87x (Policy I32) and never loses.
- BSW gains only 1.03x here against 2.4x on GenDP's pairs (Table 1): each task here is large enough to
  keep a 64-PE array busy, so there is little to recover (at most 1.51x); GenDP's pairs are short and leave most of it idle.

## 4. Nussinov and Policy Evaluation, compared with GenDP

The workloads of `evaluation_report.md` sections 4 and 8, now with 8 independent tasks: 8 RNAs per
Nussinov size and 8 problems per Policy Evaluation case, each task on one array, one context per array, every result checked
against the golden model. GenDP's numbers are those of the main report.

| input | GenDP, best form | GenDP-MT joined (1 x 64) | 4 x 16 | 8 x 8 | 4 x 16 vs joined | 4 x 16 vs GenDP | 4 x 16 vs GenDP, ideal memory |
|---|---|---|---|---|---|---|---|
| random, n = 64 | 1.65 (batch of 4, 8-bit) | 0.08 | 0.30 | 0.24 | 3.75x | **0.18x** | 0.25x |
| random, n = 128 | 2.12 (batch of 4, 8-bit) | 0.39 | 0.50 | 0.35 | 1.28x | **0.24x** | 0.47x |
| random, n = 254 | 2.39 (batch of 4, 8-bit) | 0.99 | 0.99 | 0.56 | 1.00x | **0.41x** | 0.80x |
| random, n = 256 | 0.60 (one RNA, 32-bit) | 1.00 | 1.00 | 0.56 | 1.00x | **1.68x** | 3.23x |
| tRNA_76 (real RNA), n = 76 | 1.78 (batch of 4, 8-bit) | 0.12 | 0.31 | 0.24 | 2.58x | **0.17x** | 0.29x |
| 5S_rRNA_120 (real RNA), n = 120 | 2.09 (batch of 4, 8-bit) | 0.34 | 0.46 | 0.33 | 1.35x | **0.22x** | 0.44x |
| RNaseP_bact_a_350 (real RNA), n = 350 | 0.46 (one RNA, 32-bit) | 1.37 | 1.26 | 0.61 | 0.92x | **2.75x** | 3.97x |

*Table 6: Nussinov, add-max operations per cycle per PE (n(n^2 - 1) / 6 per RNA; higher is faster),
L2 latency 200 except the last column (latency 1). GenDP: its best form at each length (`evaluation_report.md` Table 4.1;
8-bit batches of 4 RNAs only up to n = 255). Random inputs: 8 different sequences; real RNAs: the same RNA 8 times (cycles
depend only on n).*

| problem | GenDP, many problems: at least | GenDP-MT joined (1 x 64) | 4 x 16 | 8 x 8 | 4 x 16 vs joined | 4 x 16 vs GenDP |
|---|---|---|---|---|---|---|
| I32, 512 states, 4 nonzeros/row | 192 | 1659 | 804 | 2325 | 2.06x | **0.24x** |
| F16, 256 states, 4 nonzeros/row | 96 | 843 | 359 | 984 | 2.35x | **0.27x** |
| F16, 1024 states, 4 nonzeros/row | does not fit | 1911 | 964 | 3991 | 1.98x | - |
| F16, 1024 states, 8 nonzeros/row | does not fit | 2350 | 1858 | 6765 | 1.26x | - |

*Table 7: Policy Evaluation, cycles per sweep per problem (lower is better), from the whole 8-sweep run
including the first sweep, L2 latency 200. GenDP: lower bound from its input rate with compute ignored (`evaluation_report.md`
Table 8.1), the better of one problem per 4-PE array (bound / 16) and one problem split over all 16 arrays; its real time is
higher, so the last column favours GenDP. The main report's steady-state difference between an 8- and a 4-sweep run is not used:
with independent arrays the tasks share the L1 and one task's time varies by up to 4x between runs, so the difference is noise.*

![Nussinov vs GenDP](fig_batched_nussinov.png)

*Figure 3: Nussinov, the "vs GenDP" columns of Table 6 for all three array forms.*

![Policy Evaluation vs GenDP](fig_batched_policy.png)

*Figure 4: Policy Evaluation, the same for Table 7 (problems GenDP can hold).*

- **Splitting helps both new kernels against the first-evaluated design.** Short RNAs gain the most (3.8x at n = 64,
  2.6x on tRNA): one short RNA leaves most of a 64-PE array idle. From n = 254 up the gain is gone
  (1.00x to 0.92x), because one RNA already fills the array and the four arrays then compete for the L1/L2
  (at ideal memory 4 x 16 still gains 1.8x at n = 256). Policy Evaluation gains 1.26x to 2.35x.
- **Against GenDP, Nussinov wins clearly on long RNAs.** GenDP's 8-bit form holds only n <= 255; above that it runs one
  32-bit RNA per array; there 4 x 16 is 1.68x (n = 256) and 2.75x (RNaseP, n = 350) faster than GenDP, and `evaluation_report.md` section 4 measured 4.4x at n = 510. For shorter RNAs GenDP packs 4 RNAs per PE in 8-bit
  and is 2.4x to 5.7x faster than the best GenDP-MT form here.
- These numbers are below the per-PE numbers of `evaluation_report.md` Table 4.1 (for example 0.85 add-max/cycle/PE at
  n = 64 on 4 PEs). Those came from one small array alone; GenDP-MT cannot be split into 16 independent arrays of 4 (at most 8
  arrays), and arrays that run at the same time slow each other through the shared L1 (16 PEs alone: 0.42 at n = 64; one of four 16-PE arrays: 0.30).
- **Policy Evaluation stays below GenDP's bound** on the problems GenDP can hold (0.24x to 0.27x): with many independent problems, each
  GenDP array takes its own, which is GenDP's best case. GenDP-MT's advantage remains the 1,024-state problems, which do not fit in GenDP's SPM.
- 8 x 8 is slower than 4 x 16 in every case here, and slower than joined except on the shortest RNAs (n <= 76) and on all Policy problems.

## 5. Multithreading

With 2 contexts per array, splitting loses on some kernels (Table 5): Policy Evaluation F16 runs at
0.37x and I32 at 0.65x of the joined array, Nussinov at
0.92x. The cause is not identified; Policy F16 split runs 3.7x slower with 2 contexts per array than with 1,
large enough that a design or harness problem has not been ruled out. On the joined array a second context changes these runs
by 0.72x to 1.04x (BSW 0.72x). That disagrees with `evaluation_report.md` Table 6.1 (+1% to +10% at the same
latency), which paired a task with a copy of itself sharing one program image; here the 8 tasks are all different, each
loading its own image, on a later version of the design. The difference was not isolated. One context per array is the
configuration evaluated in section 2.

## 6. Not measured
- Clock and area of this configuration.
- POA with 16 or more independent tasks.
- A host that keeps the task queue full instead of submitting groups of 8.
- The cause of the 2-context slowdowns in section 5.
- Chain on more than the first 500 anchors of 20 reads (GenDP-MT's Chain takes about 500 cycles per anchor, too slow to
  simulate whole reads), and Chain at L2 latency 1.

## Reproducibility
GenDP-MT branch `rtl/batched`, commit `9d93b54` (the later `53feb34` changes only a figure in its documentation, `spec/batched.md`,
which is also the source of the 96 KB estimate); 8 x 8 built with `-DGMT_N_SLICE=8`. L2 latency 200 unless stated.
Script `batched/gendp_workloads_batched.py` with the kernels of `baseline_on_mt/`. Table 1: RUN 0163, 0164 and 0166;
its 8 x 8 column: RUN 0167 and 0168; L2 latency 1: RUN 0169 and 0170; whole-run timing: RUN 0155 and 0156.
Chain: GenDP RUN 0176 (its golden output and simulator on the cut input, `chain/gendp_chain.sh`); GenDP-MT RUN 0177
(one array of 4, 16 and 64 PEs, `baseline_on_mt/chain_gendp_kernel.py`), RUN 0178 (4 x 16 and joined) and RUN 0179 (8 x 8).
Tables 6 and 7: RUN 0181 (Nussinov) and 0185 (Policy Evaluation), `batched/new_kernels_batched.py`; RUN 0184 is the per-task check behind the Table 7 note, and RUN 0183 a failed attempt at it. First-evaluated column, Table 3 rows 2-3 and Table 4 from RUN 0139, 0142 and 0144. Table 5: RUN 0152 and 0153 (1 and 2 contexts per array), the
design's `sw/eval_batched.py`, unchanged. Raw tables in `batched/`.

