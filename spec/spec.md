# GenDP-MT Accelerator Specification

Version 0.3 (draft) | 2026-11-07 | Source request: `spec/promt.md`

**Summary.** GenDP-MT is a SystemVerilog accelerator derived from GenDP (ISCA 2023). One linear
array of programmable PEs, 64 by default, runs six dynamic programs: the four GenDP kernels plus
Nussinov RNA folding and Policy Evaluation. Two hardware contexts let the array switch programs in
about 12 cycles (16 worst case) when an L1 miss stalls one of them. It computes in Int8, Int16, Int32,
and Float16, and uses a 256 KB hardware-managed SRAM L1 cache backed by the chip L2 over AXI4.

**How to read this.** Sections 1-3 give the whole design. Sections 4-10 are the normative hardware
contract. Section 11 shows how each dynamic program maps onto it. Sections 12-15 cover performance,
RTL, verification, and milestones. Section 16 lists decisions that need a human answer. Version 0.3
records what building the RTL decided or changed; Section 17 lists those changes.

**Conventions.**

- "Must" and "shall" are normative. Everything else is explanation.
- Non-normative factual claims carry a tag: [Certain] means read in a source or measured by a model
  that was run; [Likely] means strong inference; [Guessing] means an estimate that may be wrong.
- "Modelled" numbers come from the Python and C models described in Section 17, not from RTL.
  Section 12.5 gives what the RTL measures.
- Bit ranges are `[msb:lsb]`. Numbers are decimal unless prefixed `0x`.
- "Context" means a hardware thread of the array. GenDP's per-PE "control thread" and "compute
  thread" are called the control engine and compute engine here, to avoid confusing the two.

**Figures.**

| Figure | Shows | Section |
|---|---|---|
| 1 | Top-level block diagram | 3.1 |
| 2 | One PE array, links, L1 attachment | 7.1 |
| 3 | PE datapath | 5.1 |
| 4 | Compute unit | 5.3 |
| 5 | Memory hierarchy | 8.1 |
| 6 | Context state machine | 9.3 |
| 7 | Context switch sequence | 9.5 |
| 8 | Coarse multithreading timeline | 9.7 |
| 9 | Task lifecycle | 10.5 |
| 10 | Nussinov strip mapping | 11.5 |
| 11 | Nussinov column stream | 11.5 |
| 12 | Policy Evaluation sweep | 11.6 |

---

## 1. Scope

### 1.1 Requirement trace

| ID | Requirement from `spec/promt.md` | Met by |
|---|---|---|
| R0 | Based on GenDP, adds Nussinov and Policy Evaluation | Sections 2, 11.5, 11.6 |
| R1 | Written in SystemVerilog | Section 13 |
| R2 | One PE array | Sections 3, 7; it can also run as `N_SLICE` independent slices (`spec/batched.md`) |
| R3 | Dynamically switch between dynamic programs | Sections 9.5, 9.6 |
| R4 | Coarse multithreading between dynamic programs | Section 9 |
| R5 | SRAM L1, able to access the chip L2 | Section 8 |
| R6 | Int16, Int32, Float16 inputs | Sections 4, 5.4 |
| R7 | Diagrams of how the device works | Figures 1-12 |
| R8 | Hardware-managed L1 cache (added in v0.2) | Section 8 |
| R9 | Physical design closure (added in v0.2) | Section 13.5 |

### 1.2 Non-goals for v1

- **Traceback on the accelerator.** Tables and pointers are written out; the host walks them.
- **Int8 and FP32 datapaths.** Not requested. Section 3.3 states the consequences.
- **Virtual addresses, IOMMU, snooped L1.** All addresses are physical; the host owns coherence.
- **Running two programs at once on different parts of the array.** Dropped: MODE.SPLIT runs one
  task per slice (`spec/batched.md`). Within a slice, sharing is in time only.
- **Nussinov beyond n = 1022 and Policy Evaluation beyond the Section 11.6 limits.** Section 11.7
  describes the software extensions; no extra hardware is needed for them.
- **Adaptive bands.** Inherited GenDP limitation: active regions are fixed before a kernel starts.
- **Choosing a library or flow.** Closure is a goal, but tools, libraries, and clock targets belong
  to the separate physical design setup (Section 13.5).

---

## 2. Background

### 2.1 GenDP facts this design builds on

| Fact | Value | Source |
|---|---|---|
| Arrays | 16 integer arrays of 4 PEs, plus 1 floating-point array of 4 PEs | Paper Sec. 3.1, 4.1 |
| Concatenation | Integer arrays can chain into one 64-PE array | Paper Sec. 3.1 |
| PE | 2-way VLIW, 2 compute units, separate control and compute engines | Paper Sec. 4.2 |
| Compute unit | 2-level ALU tree (4-input and 2-input feeding a 2-input) plus multiplier | Paper Sec. 4.3 |
| Compute instruction | 3 operations and 6 operands per compute unit | Paper Sec. 4.4 |
| Precision | 32-bit or 4 x 8-bit integer; FP32 only on the FP array | Paper Sec. 4.2 |
| Long-range dependencies | Up to 128 cells via SPM; beyond that runs on the host (2.4% of POA) | Paper Sec. 6, 7.6.1 |
| Instruction loading | Preloaded before a kernel starts; the paper describes no switching | Paper Sec. 4.4 |
| Register file | 32 entries, 13 read ports, 3 write ports | Repo `sys_def.h` |
| SPM | 512 addresses per PE; 136 KB total across the design | Repo `sys_def.h`, paper Table 7 |
| Loopback FIFO | 3072 addresses | Repo `sys_def.h` |
| Implementation | TSMC 28 nm, 5.4 mm2, 3.6 W peak, expected 2 GHz | Paper Sec. 7.1, 7.2 |
| RTL availability | None published. The artifact is a C++ simulator | Repo listing |

All rows are [Certain]: read directly from the paper [1] or the repository [2].

### 2.2 Nussinov

Nussinov [3] finds the maximum number of nested base pairs in an RNA sequence `x[0..n-1]`.

```
N(i,i)   = 0
N(i,i-1) = 0
N(i,j)   = max( N(i+1,j-1) + d(i,j),
                max over i <= k < j of  N(i,k) + N(k+1,j) )      for i < j

d(i,j)   = s(x[i], x[j])  if j - i > L,  else 0
```

`s` is a pair score (1 for A-U, G-C, G-U by default) and `L` is the minimum hairpin loop length.

Three properties drive the hardware mapping:

- **The inner max is a (max,+) dot product** of row `i` and column `j`.
  - Total work is `n(n^2 - 1)/6` add-max steps, so O(n^3) rather than GenDP's O(n^2) kernels.
- **Dependencies are long-range and two-sided.** Cell `(i,j)` reads its whole row and whole column.
  - GenDP's near-neighbor wavefront does not cover this, and its SPM range of 128 cells is too short.
- **Prior FPGA work used a 2D array.** Jacob et al. [4] adapted string parenthesization to a 2D
  systolic array. We have a 1D chain, so Section 11.5 defines a new mapping. [Certain] for the
  abstract; the full text of [4] was not accessible.

### 2.3 Policy Evaluation

Iterative policy evaluation [5, Sec. 4.1] computes the value function of a fixed policy `pi`:

```
v_{k+1}(s) = sum_a pi(a|s) sum_{s',r} p(s',r|s,a) * ( r + gamma * v_k(s') )
```

Because `pi` is fixed, the host folds it away once, leaving a sparse matrix-vector product per sweep:

```
W(s,s') = gamma * sum_a pi(a|s) sum_r p(s',r|s,a)
R(s)    = sum_a pi(a|s) sum_{s',r} p(s',r|s,a) * r
v_{k+1} = R + W * v_k
```

Stop when `Delta = max_s |v_{k+1}(s) - v_k(s)| < theta`.

- **Convergence** needs `gamma < 1` or guaranteed termination from every state under `pi` [5].
- **Two arrays versus in place.** The in-place form usually converges faster [5]. GenDP-MT uses the
  two-array form, because its result does not depend on PE count or schedule, which makes
  bit-exact verification possible.
- **Stopping error.** `max_s |V(s) - v_pi(s)| <= theta * gamma / (1 - gamma)`.
  - Modelled at theta = 1e-3: error 9.03e-3 vs bound 9.0e-3 at gamma 0.9, and 9.96e-1 vs 9.99e-1
    at gamma 0.999. [Certain] The small excess at 0.9 is the model's quantization. So theta must be
    derived from the target error, not picked freely.

### 2.4 Coarse-grained multithreading

A coarse-grained (switch-on-event) design runs one thread until a long-latency event, then switches
to another hardware context [6]. It lets a single thread run at full speed and needs few contexts.
Its costs are the switch penalty and possible unfairness, since a thread that rarely stalls can hold
the machine [6]. GenDP-MT applies this at the granularity of a whole dynamic program on the whole
array, and uses a time quantum to bound unfairness (Section 9.4).

---

## 3. Architecture overview

### 3.1 Block diagram

```
Figure 1: Top level (drawn at N_PE = 16)

   Host CPU                                                Chip L2
      | AXI4-Lite                                             ^
      v                                                       | AXI4, 128-bit
+-----+-------------------------------------------------------+-----------+
|     |                     gmt_top                           |           |
|  +--v------------+      +---------------+         +---------+--------+  |
|  | CSR and       |----->| Context       |         | AXI master       |  |
|  | task queue    |      | scheduler     |         +---+----------+---+  |
|  +---------------+      +--+---------+--+             |          |      |
|                   cur_ctx, |         | start,         |          |      |
|                   freeze   |         | stop           |          |      |
|                            |   +-----v---------+      |        +--+----+ |
|                            |   | Array         |   fills,     | Kernel| |
|                            |   | controller    |   write-     | loader| |
|                            |   +--+------+--+--+   through    +--+----+ |
|                            |      |      |  |         |          |      |
|                            |      | PE   |  | HS, TS  |          |      |
|                            |      | start|  | control |          |      |
|                            |      |      |  v         v          |      |
|                            |      |      | +----------------+    |      |
|                            |      |      | | L1 cache       |    |      |
|                            |      |      | | 4 banks x 64KB |    |      |
|                            |      |      | | MSHRs, WCB     |    |      |
|                            |      |      | +-+-----------+--+    |      |
|                            |      |      |   | head/tail | group |      |
|                            |      |      |   | streams   | ports |      |
|                            v      v      v   v           v       v      |
|                          +-----------------------------------------+    |
|                          |  PE array: PE0 -> PE1 -> ... -> PE15    |    |
|                          |  (loop FIFO closes the ring)            |    |
|                          +-----------------------------------------+    |
+-------------------------------------------------------------------------+
```

How the parts cooperate:

- **Host** writes a task descriptor to memory and pushes its address to the task queue.
- **Context scheduler** binds the task to a free context and tells the **kernel loader** to fetch
  the program image if it is not already resident.
- **Array controller (AC)** runs the task's top-level program: it starts PEs and describes the data
  streams at the head and tail of the array. It is GenDP's per-array control thread, with one
  instance and banked state per context.
- **PEs** execute the inner loops. Words move PE to PE over elastic links.
- **L1 cache** serves every memory access. Misses, stream prefetches, and write-through traffic go
  to L2 in the background, regardless of which context is running.
- **When a miss leaves the array idle**, the scheduler freezes the array, flips `cur_ctx`, and the
  other program resumes where it stopped.

### 3.2 Parameters

Defaults below are the v1 configuration. RTL must take these as parameters in `gmt_pkg`. A build
overrides one with a define of the same name, for example `-DGMT_L1_WAYS=8`.

| Parameter | Default | Legal | Meaning |
|---|---|---|---|
| `N_PE` | 64 | 4, 8, 16, 32, 64 | PEs in the single array |
| `N_CTX` | 2 | 1, 2, 4 | Hardware contexts |
| `N_SLICE` | `min(4, 8 / N_CTX)` from 16 PEs up, else 1 | divides `N_PE / 4`; `N_SLICE * N_CTX <= 8` | Slices of the chain, each with its own AC, stream engines, loop FIFO, and contexts; MODE joins or splits them (`spec/batched.md`) |
| `N_BANK` | `N_PE/4` | derived | L1 banks, line-interleaved; also the number of PE groups |
| `L1_BANK_BYTES` | 65536 up to 16 PEs, then `262144 / N_BANK` | power of 2 | Data bytes per L1 bank; L1 is 256 KB from 16 PEs up |
| `L1_WAYS` | 4 | 2, 4, 8 | L1 associativity |
| `L1_LINE_BYTES` | 64 | 64 | L1 line size |
| `MSHR_PER_BANK` | 8 | `>= 4` | Outstanding line fills per bank |
| `WCB_ENTRIES` | `max(32, 2 * N_PE)` | `>= 4` | Write-combining buffer entries, one line each (Section 8.5) |
| `HS_QUEUE` | 8 | `>= 4` | HS and TS descriptors per context |
| `HS_PF_LINES` | 32 | `>= 4` | How far HS prefetch may run ahead, in lines |
| `SQ_PF_LINES` | 4 | `>= 1` | How far SQ prefetch may run ahead, in lines |
| `SPM_BANK_WORDS` | 512 | power of 2 | 32-bit words per SPM bank; 2 banks per PE |
| `LINK_DEPTH` | 20 | `>= T_TAIL + 2` | Words per link FIFO, per context |
| `SQ_DEPTH` | 16 | `>= 8` | Words per side-port queue, per context |
| `LOOP_WORDS` | 6144 | any | Loopback FIFO words per slice, shared by its contexts |
| `CTRL_WORDS` | 256 | power of 2 | Control bundles per context, per PE |
| `AC_CTRL_WORDS` | 512 | power of 2 | Control bundles per context, in AC |
| `COMP_WORDS` | 32 | power of 2 | Compute bundles per context, per PE |
| `LUT_ENTRIES` | 256 | fixed | 16-bit LUT entries per context, per PE |
| `AXI_DATA_W` | 128 | 128 | AXI data width in bits |
| `ADDR_W` | 32 | 32 | Physical address width; ARF and descriptors are 32-bit |
| `T_TAIL` | 16 | budget | Nussinov non-streaming cycles per column (Section 11.5) |
| `SWITCH_LAT` | 16 | contract | Maximum cycles from switch trigger to first new bundle |

SRAM totals at default parameters, and at 16 PEs for comparison:

| Memory | 64 PEs, default | 16 PEs | GenDP equivalent |
|---|---|---|---|
| L1 data | 256 KB | 256 KB | Data buffers, 200 KB |
| L1 tags | 8 KB | 8 KB | None |
| SPM (4 KB per PE) | 256 KB | 64 KB | 136 KB |
| PE control instructions | 256 KB | 64 KB | Instruction buffers, 208 KB total |
| PE compute instructions | 64 KB | 16 KB | Included above |
| AC instructions (one AC per slice, 4 slices) | 32 KB | 32 KB | Included above |
| LUTs (two copies, Section 5.6) | 128 KB | 32 KB | Not stated |
| Loopback FIFO (one per slice) | 96 KB | 96 KB | FIFO, 276 KB |
| **Total** | **1096 KB** | **568 KB** | **820 KB** |

- [Certain as arithmetic] The slices (`spec/batched.md`) add 3 AC instruction memories and 3 loop
  FIFOs, 96 KB at both sizes. `-DGMT_N_SLICE=1` builds the unsliced array, 1000 KB and 472 KB.

### 3.3 What changes relative to GenDP

| Item | GenDP | GenDP-MT | Reason |
|---|---|---|---|
| PE arrays | 16 integer + 1 FP | 1 unified array | R2 |
| PEs | 64 + 4 | 16 (parameter) | R2; see Section 16 D2 |
| Data types | I32, 4 x I8, separate FP32 | I32, 2 x I16, 2 x F16, 4 x I8 in one compute unit | R6 |
| Kernels | BSW, PairHMM, POA, Chain | Those plus Nussinov, Policy Evaluation | R0 |
| Inter-PE links | Single register, statically timed | Elastic FIFO, per context | Self-timed skew; safe freeze (9.5) |
| Contexts | 1 | 2 banked | R4 |
| Program load | Before kernel start | Background, per context | R3 |
| Data memory | Per-array buffers, DRAM behind | L1 cache, L2 over AXI4 | R5, R8 |
| Latency hiding | Software-managed buffers | Stream prefetch and miss-driven switching | R4, R8 |
| L1 reach | Input at first PE, output at last PE | Also one port per group of 4 PEs | Policy Evaluation and POA feed rate |
| Control engine | Two slots, two PCs | Two slots, one PC | Simpler RTL and programming model |
| Operands | Register file only | Also stream operands (5.5) | 1 MAC per cycle without move instructions |
| Compute unit | Multiplier output bypasses ALU tree | Multiplier feeds the last ALU; accumulator feedback | 1 MAC per cycle |

Consequences worth stating plainly:

- **BSW raw throughput drops.** 16 PEs with 2 lanes versus GenDP's 64 PEs with 4 lanes is about 1/8
  the cell rate at equal clock and cycles per cell. [Likely] This is the direct cost of R2 and of
  Int16 replacing Int8. The default, `N_PE = 64`, recovers a factor of 4, leaving 1/2. I8x4
  (Section 4.1) gives 4 lanes where scores fit 8 bits, but its MATCH looks up one lane per cycle
  (Section 5.6), and no reference program uses it.
- **Dropping the FP array is safe for PairHMM** only because the evaluated GenDP implementation
  already uses logarithms and fixed point (paper Sec. 7.2). Section 11.2 does the same. FP16 cannot
  replace it: PairHMM probabilities fall far below FP16's smallest subnormal, 2^-24. [Certain]

---

## 4. Data formats and numerics

### 4.1 Formats

Each compute slot selects a format with its `fmt` field, so one program can mix formats.

| `fmt` | Name | Lanes | Element |
|---|---|---|---|
| 00 | I32 | 1 | Signed two's complement, 32 bits |
| 01 | I16x2 | 2 | Signed two's complement, 16 bits |
| 10 | F16x2 | 2 | IEEE 754 binary16 |
| 11 | I8x4 | 4 | Signed two's complement, 8 bits |

- Memory, links, and registers carry 32-bit words.
- In the 16-bit formats lane 0 is bits `[15:0]` and lane 1 is bits `[31:16]`. In I8x4 lane `k` is bits
  `[8k+7:8k]`. Memory is little-endian, so I8x4 lane `k` is byte `k` of the word.
- Operations act on lanes independently unless Section 5.4 says otherwise.

### 4.2 Kernel mode register (KMODE)

Each context has a KMODE value, set from its kernel image (Section 10.4).

| Bits | Field | Meaning |
|---|---|---|
| 0 | `SAT` | 1: integer ADD, SUB, MUL saturate to the element range. 0: they wrap |
| 5:1 | `QSHIFT` | Right shift applied after integer MUL, 0 to 31 |
| 9:6 | `LSHIFT` | Input right shift for LOGSUM (Section 5.6) |

### 4.3 Integer rules

- **ADD, SUB:** two's complement, wrapping or saturating per `SAT`.
- **MUL:** full product of signed elements (64-bit for I32, 32-bit per lane for I16x2, 16-bit per lane
  for I8x4), then
  `(product + (1 << (QSHIFT-1))) >>> QSHIFT` when `QSHIFT > 0`, otherwise `product`. The result is
  truncated or saturated to the element width per `SAT`.
  - Rounding is required. Truncation biases every product toward negative infinity, and that bias
    is amplified by `1/(1-gamma)` in Policy Evaluation.

### 4.4 FP16 rules

FP16 must match IEEE 754 binary16 so that a standard library is a valid oracle.

| Topic | Rule |
|---|---|
| Rounding | Round to nearest, ties to even. No other modes |
| Subnormals | Fully supported on input and output |
| Multiply-add | Not fused. MUL rounds to FP16, then ADD rounds to FP16 |
| NaN output | Canonical quiet NaN, `0x7E00` |
| MAX, MIN with one NaN | Return the non-NaN operand |
| MAX, MIN with two NaNs | Return `0x7E00`, set NV |
| MAX(+0,-0), MIN(+0,-0) | MAX returns +0, MIN returns -0 |
| Comparisons with NaN | CMPGT and CMPEQ are false; set NV |
| ABS | Clears the sign bit, including on NaN |
| Exceptions | No traps. Sticky flags per context: NV (invalid), OF (overflow), UF (underflow) |

Sticky flags are readable by the AC and reported in the task status record.

### 4.5 Format support by kernel

| Kernel | I16x2 | I32 | F16x2 | Reference program uses |
|---|---|---|---|---|
| BSW | Yes, 2 tables per PE | Yes | Not useful | I16x2 |
| PairHMM | No (range) | Yes, log domain | No (underflow) | I32 |
| POA | If scores fit | Yes | Not useful | I32 |
| Chain | No (range) | Yes | Not useful | I32 |
| Nussinov | Yes | Yes | Yes, fractional scores | I16x2 |
| Policy Evaluation | Yes, low accuracy | Yes, best accuracy | Yes, default | F16x2 |

The hardware does not restrict these combinations. A program image targets one combination.

I8x4 fits a kernel only where every score and intermediate stays within [-128, 127], or saturates
there harmlessly. No reference program uses it.

### 4.6 Measured precision for Policy Evaluation

Error floor relative to `max|v_pi|`, iterating until `Delta` stops changing. Model, 1024-state random
MDPs with 8 successors, except the 32 x 32 gridworld row. [Certain] as measurements of the model.

| Case | F16x2 | F16 with FP32 accumulate | I32, V in Q16.16 | I16x2, V in Q7.8 |
|---|---|---|---|---|
| Gridworld 32 x 32, gamma 0.99 | 1.2e-2 | 8.3e-3 | 9.8e-4 | 7.2e-3 |
| Random, gamma 0.9 | 1.0e-3 | 4.7e-4 | 6.8e-5 | 8.6e-3 |
| Random, gamma 0.99 | 2.7e-3 | 1.4e-3 | 1.1e-4 | 1.1e-2 |
| Random, gamma 0.999 | 3.3e-2 | 1.8e-2 | 4.2e-4 | 4.5e-2 |

The F16x2 column uses the normative summation order of Section 11.6.

Design conclusions:

- **No FP32 accumulator.** It improves the floor by at most about 2x, because the dominant errors
  are V storage and weight rounding. Weight rounding alone costs up to 2.4e-2 in FP16. It would need
  an FP32 adder per lane for little gain.
- **I32 is the accuracy mode.** Its floor is set by Q1.15 weights, not by arithmetic.
- **FP16 overflows** when `|V|` exceeds 65504. Modelled with reward 100 and gamma 0.999 (true V about
  1e5): V reached infinity at sweep 1079. The program must detect this (Section 11.6) and the host
  must scale rewards so that `R_max / (1 - gamma) < 2^15`.
- **FP16 stagnation terminated in all 90 test runs** (`Delta` reached 0 within 3089 sweeps), but
  nothing guarantees that, so every run is capped by `K_MAX`.

---

## 5. Processing element

### 5.1 Datapath

```
Figure 3: PE datapath (per-context state is banked; see Section 9.2)

      link-in from PE p-1                     L1 cache, group port
            |                                     |          ^
            v                                     v          |
   +-----------------+                   +-------------+ +-------------+
   | Link FIFO       |                   | SQ read     | | SQ write    |
   | LINK_DEPTH      |                   | queue       | | queue       |
   +---+---------+---+                   +--+-------+--+ +------^------+
       |         |                          |       |           |
       |         |     +--------------------+       |           |
       |         |     |                            v           |
       |         |     |                     +------------+     |
       |         |     |                     | Gather     |     |
       |         |     |                     | unit       |     |
       |         |     |                     +--+------+--+     |
       |         v     v                  SGW,  |      | SPM    |
       |    +----------------------------+ SGV  |      | read   |
       |    | Operand select             |<-----+      |        |
       |    | RF, SIN, SP0, SP1, SQ,     |             |        |
       |    | SGW, SGV, ACC, constants   |<-----+      |        |
       |    +----+------------------+----+      |      |        |
       |         |                  |           |      v        |
       |         v                  v      +----+----------+    |
       |    +---------+       +---------+  | SPM           |    |
       |    | CU0     |       | CU1     |  | 2 banks       |    |
       |    +----+----+       +----+----+  | 512 x 32 each |    |
       |         |                 |       +----+----------+    |
       |         v                 v            ^               |
       |    +--------------------------+        |               |
       |    | Writeback: RF, SPM, SOUT |--------+---------------+
       |    | SQ write, ACCR           |
       |    +-----+--------------------+
       |          |
       v          v
   +-----------------+   +----------------+ CSET  +----------------+
   | Link-out mux    |   | Control engine |------>| Compute engine |
   | (FWD and SOUT)  |   | 2-slot bundles |<------| bundle fetch,  |
   +--------+--------+   | ARF, PC, IMEM  | CWAIT | interlock, loop|
            |            +----------------+       +----------------+
            v
      link-out to PE p+1
```

A PE has two engines that run concurrently:

- **Control engine:** moves data between memories and starts compute blocks. Section 6.
- **Compute engine:** executes VLIW bundles on two compute units.

The register file has 32 words per context, with 13 read and 3 write ports as in GenDP: 12 reads
and 2 writes for the CUs, and 1 of each for the control engine.

### 5.2 Compute bundle format

A compute bundle is 128 bits. Each compute unit (CU) has a 59-bit slot.

| Bits | Field | Meaning |
|---|---|---|
| 58:0 | `slot0` | CU0 slot |
| 117:59 | `slot1` | CU1 slot |
| 118 | `LOOP` | Execute this bundle `REPCNT` times; skip it if `REPCNT` is 0 |
| 119 | `FWD` | Every SIN pop in this bundle also pushes the same word to link-out |
| 120 | `END` | Last bundle of the block |
| 127:121 | reserved | Must be 0 |

Slot layout, matching GenDP's order with 6-bit operand addresses and a format field:

| Bits | Field |
|---|---|
| 58:57 | `fmt` |
| 56:52 | `op0` (ALU A) |
| 51:47 | `op1` (ALU B) |
| 46:42 | `op2` (ALU C) |
| 41:36 | `in0` |
| 35:30 | `in1` |
| 29:24 | `in2` |
| 23:18 | `in3` |
| 17:12 | `in4` |
| 11:6 | `in5` |
| 5:0 | `out` |

**Block execution.** `CSET pc` (Section 6.3) starts at compute bundle `pc` and runs to the `END`
bundle. If the snapshot `BLKCNT` is greater than 1, the block restarts at `pc` until it has run
`BLKCNT` times. `BLKCNT = 0` is treated as 1. Bundle addresses do not wrap; running past
`COMP_WORDS - 1` without `END` raises ILLEGAL_COMP, as does a `CSET` with `pc >= COMP_WORDS`.

Every `LOOP` bundle runs the full `REPCNT` on each pass of the block; `REPCNT` is not consumed. AGUs
are not reset between passes, so a block that repeats keeps walking its SPM pointers.

### 5.3 Compute unit

```
Figure 4: Compute unit (one of two per PE)

        in0  in1       in0..in3         in4  in5
         |    |            |             |    |
         v    v            v             v    v
      +---------+    +-----------+    +----------+
  E1  |   MUL   |    |   ALU A   |    |  ALU B   |
      |         |    | (4-input) |    | (2-input)|
      +----+----+    +-----+-----+    +----+-----+
           |               |               |
           v               v               v
      +---------------------------+   +-------------+
      | x select (op0 = MUL?)     |   | y select    |<--- ACCR ---+
      +-------------+-------------+   | (op1 = ACC?)|             |
                  x |                 +------+------+             |
                    |                      y |                    |
                    v                        v                    |
             +---------------------------------------+            |
  E2         | ALU C (2-input)                       |            |
             +-------------------+-------------------+            |
                               z |                                |
                                 +--------------------------------+
                                 v
                            out (at WB)
```

Per-bundle semantics, per CU:

```
x = (op0 == MUL) ? in0 * in1 : ALU_A(op0, in0, in1, in2, in3)
y = (op1 == ACC) ? ACCR      : ALU_B(op1, in4, in5)
z = ALU_C(op2, x, y)

if op2 != NOP:  ACCR := z;  destination(out) := z
```

- `op2 = NOP` means the CU does nothing this bundle: no write to `out` or ACCR, and no operand in
  that slot is popped or read.
- `op0 = NOP` gives `x = 0`. `op1 = NOP` gives `y = 0`.
- ACCR is CU-local and banked per context. It is what allows one MAC per cycle: ALU C reads last
  cycle's result directly, so the accumulate loop does not go through the register file.

### 5.4 Operations

Codes 0 to 14 follow the GenDP opcode table.

| Code | Name | Result | ALU A | ALU B | ALU C | Formats |
|---|---|---|---|---|---|---|
| 0 | ADD | `a + b` | Y | Y | Y | all |
| 1 | SUB | `a - b` | Y | Y | Y | all |
| 2 | MUL | `a * b` per 4.3, 4.4 | Y | | | all |
| 3 | CARRY | carry out of unsigned `a + b` | Y | Y | Y | I32, I16x2, I8x4 |
| 4 | BORROW | `(a <u b) ? 1 : 0` | Y | Y | Y | I32, I16x2, I8x4 |
| 5 | MAX | larger of `a`, `b` | Y | Y | Y | all |
| 6 | MIN | smaller of `a`, `b` | Y | Y | Y | all |
| 7 | LSH16 | whole word `a << 16` | Y | Y | Y | all |
| 8 | RSH16 | whole word `a >> 16`, logical | Y | Y | Y | all |
| 9 | COPY | `a` | Y | Y | Y | all |
| 10 | MATCH | LUT score, Section 5.6 | Y | | | I32, I16x2, I8x4 |
| 11 | LOG2 | LUT, Section 5.6 | Y | | | I32 |
| 12 | LOGSUM | LUT, Section 5.6 | Y | | | I32 |
| 13 | CMPGT | `(in0 > in1) ? in2 : in3` | Y | | | all |
| 14 | CMPEQ | `(in0 == in1) ? in2 : in3` | Y | | | all |
| 15 | NOP | see Section 5.3 | Y | Y | Y | all |
| 16 | reserved | GenDP HALT, replaced by `END` | | | | |
| 17 | ACC | `y = ACCR` | | Y | | all |
| 18 | HMAX | every lane `=` the largest lane of `y`; I32: `y` | | | Y | all |
| 19 | PACK | `{y[15:0], x[15:0]}`, which is `{y.lane0, x.lane0}` in 16-bit formats | | | Y | all |
| 20 | ABS | absolute value of `a` | Y | Y | Y | all |
| 21-31 | reserved | | | | | |

- **Operands.** ALU A: `a = in0`, `b = in1`. ALU B: `a = in4`, `b = in5`. ALU C: `a = x`, `b = y`.
- **Illegal combinations.** An operation in a position or format marked blank raises ILLEGAL_COMP.
- **I16x2 ABS of -32768** saturates to 32767 when `SAT = 1` and wraps otherwise. I8x4 ABS of -128
  likewise gives 127 or -128.
- **CMPGT, CMPEQ** act per lane. Comparison is signed for integers.
- **Unused operands** are not read. A slot may name any address in an unused operand field.

### 5.5 Operand addresses

| Address | Name | Read | Write |
|---|---|---|---|
| 0-31 | `r0`-`r31` | Register | Register |
| 32 | ZERO | 0 | Discard |
| 33 | SIN / SOUT | Pop link-in | Push link-out |
| 34 | SP0 | SPM at AGU0, then `AGU0 += stride0` | Same address behavior |
| 35 | SP1 | SPM at AGU1, then `AGU1 += stride1` | Same address behavior |
| 36 | SQ | Pop SQ read queue | Push SQ write queue |
| 37 | SGW | Gather weight (Section 5.8) | Illegal |
| 38 | SGV | Gather value (Section 5.8) | Illegal |
| 39 | SLAST | Last word popped by SIN in a `LOOP` bundle | Set SLAST |
| 40 | ACC0 | ACCR of CU0 | Illegal |
| 41 | ACC1 | ACCR of CU1 | Illegal |
| 42 | PEID | This PE's index | Illegal |
| 43 | SW0 | Illegal | Lane write at `WPTR0` |
| 44 | SW1 | Illegal | Lane write at `WPTR1` |
| 45-63 | reserved | Illegal | Illegal |

Rules:

- **SW0 and SW1** store lane 0 of the result into one lane of an SPM word, chosen by the `a8` and `a9`
  snapshots (Section 6.2). They let a block update memory without a control-engine round trip. They
  always write 16 bits: in I32 and I8x4 that is bits `[15:0]` of the result (I8x4 lanes 0 and 1).
- **One pop per bundle.** If both slots name SIN, they see the same popped word. The same holds for
  SQ, SP0, SP1, and for the SGW and SGV pair.
- **SQ with SGW or SGV in one bundle is illegal.** They share one queue.
- **Two writes to the same destination in one bundle are illegal.**
- **`FWD` with SOUT in one bundle is illegal.** That would be two pushes on one link in one bundle.
- **SLAST only changes** on `LOOP` bundles and on explicit writes.
- **`ZERO` as `out`** is how a block updates ACCR without touching a register.

### 5.6 Lookup table

Each context has a 256-entry, 16-bit LUT per PE, loaded from the kernel image. Two physical copies
give one read per CU per cycle. In I16x2, the two lanes of one CU take 2 cycles, and in I8x4 the four
lanes take 4.

| Op | Entries | Index |
|---|---|---|
| MATCH | 0-63 | `8 * (in0 & 7) + (in1 & 7)` |
| LOG2 | 64-127 | For unsigned `a`: `e = floor(log2 a)`, `f` = bit below the leading 1 (0 if `e = 0`), index `{e[4:0], f}`. `a = 0` gives index 0 |
| LOGSUM | 128-255 | `min(a >> LSHIFT, 127)` for `a >= 0`; 0 for `a < 0` |

- Results are sign-extended to the element width. In I8x4 each lane takes bits `[7:0]` of its entry.
- Symbol encoding for MATCH: A = 0, C = 1, G = 2, T or U = 3, N or padding = 4.
- A kernel that needs a plain 64-entry table can address the MATCH region with `in0 = idx >> 3`,
  `in1 = idx & 7`. PairHMM uses this for quality tables.

### 5.7 Compute pipeline and hazards

| Stage | Work |
|---|---|
| IS | Check issue conditions, read operands, pop streams |
| E1 | ALU A, ALU B, MUL |
| E2 | ALU C, ACCR update |
| WB | Write RF, SPM, SOUT, SQ |

A bundle issues only when all of these hold:

1. No RF or ACC operand has a write pending in E1 or E2, except through the bypass below.
2. Link-in is non-empty, if SIN is read.
3. Link-out has a free credit, if SOUT is written or `FWD` applies.
4. The SQ read queue has data, if SQ, SGW, or SGV is read.
5. The SQ write queue has a free credit, if SQ is written.
6. No SPM write from an earlier bundle is pending in E1, E2, or WB, if this bundle reads SP0 or SP1.
7. `freeze` is low.

Further rules:

- **Issue is atomic.** Either every pop in the bundle happens, or none does. This is what makes a
  context switch safe at any cycle.
- **Bypass.** E2 output forwards to E1 input, so a dependent bundle can issue 2 cycles after its
  producer. `op1 = ACC` needs no RF path and sustains 1 bundle per cycle.
- **Sequential semantics.** Hardware interlocks make every program behave as if bundles execute one
  at a time. Timing can change; results cannot.
- **Link-out order.** All pushes from the compute engine, including `FWD`, happen at WB in program
  order. Otherwise a forwarded word could overtake an earlier SOUT.
- **SPM bank conflict.** If two SPM accesses in one cycle hit one bank, the bundle takes 1 more cycle.

### 5.8 Gather unit

The gather unit gives one irregular SPM read per cycle.

Entry format: `{w[15:0], col[15:0]}` in bits `[31:16]` and `[15:0]`.

The unit takes the word at the head of the SQ read queue and forms the address `GBASE + index`. The
bundle that reads SGW or SGV reads SPM and pops the word when it issues, and E1 receives the data.

| `fmt` of the reading slot | `index` | SGV value | SGW value |
|---|---|---|---|
| I16x2, F16x2 | `col >> 1` | Lane `col[0]` of the SPM word, placed in lane 0; lane 1 is 0 | `w` in lane 0; lane 1 is 0 |
| I32 | `col` | Whole SPM word | `w` sign-extended to 32 bits |
| I8x4 | `col >> 2` | Lane `col[1:0]` of the SPM word, placed in lane 0; lanes 1-3 are 0 | `w[7:0]` in lane 0; lanes 1-3 are 0 |

- `GBASE` comes from the CSET snapshot of `a15`.
- This sustains 1 entry per cycle with no holding register. The pop happens only when a bundle naming
  SGW or SGV issues, so plain SQ reads are not disturbed.
- An index outside the SPM window raises WINDOW when that bundle issues. A word at the head that is
  not an entry has no effect until such a bundle issues.

### 5.9 SQ side port

Each PE has one read queue and one write queue into L1, each `SQ_DEPTH` words deep. The 4 PEs of a
group share one L1 port and take turns round robin.

- Read queue: fetches 16-byte beats from `RD_BASE`, delivering `RD_LEN` words in order.
- Write queue: writes words to `WR_BASE`, `WR_LEN` words in order.
- Bases are physical byte addresses, 4-byte aligned.
- Each beat reserves a queue slot when requested. Responses may return out of order and fill their
  slots; words pop in order. A miss therefore never blocks a later hit from landing.
- Requests and prefetch (Section 8.6) continue while the context is not running, up to the queue's
  capacity. The write queue also keeps draining.
- With `PACK16` set, the write queue packs two consecutive lane-0 values into one word, the first
  in lane 0. `WR_LEN` then counts values, and an odd final value is written with lane 1 unchanged.
  The window check at the start counts the words stored, not the values.
- A program must supply all `WR_LEN` values when `PACK16` is set. A last value with no partner and
  `WR_LEN` not yet reached waits for its partner, so PEWAIT does not complete and WATCHDOG fires.
- Starting a read while a previous read has words left discards them. Starting a write while the
  queue is draining stalls the control engine until it is empty.

Peak rate is 1 word per cycle per PE: each group port moves one beat per cycle. Bank conflicts lower
it (Section 8.3).

---

## 6. Control ISA

The same ISA runs on PE control engines and on the AC, with a different set of legal locators and
operations.

### 6.1 Bundles

A control bundle is 64 bits: `slot0` in `[31:0]` and `slot1` in `[63:32]`.

- Both slots read state as it was before the bundle, and execute in the same cycle.
- Only slot 0 may hold a branch, JMP, CSET, CWAIT, REP, HALT, or any operation with code 16 to 22.
- A slot 1 instruction with any of those raises ILLEGAL_CTRL.
- Per bundle: at most one RF read, one RF write, one SPM access, one pop per queue. A violation
  raises ILLEGAL_CTRL.
- A blocking slot 0 or slot 1 operation stalls the whole bundle. Issue is atomic, as in Section 5.7.
- A taken branch costs 1 extra cycle. Branch offsets are in bundles, relative to the branch.

### 6.2 Address registers

ARF has 16 registers `a0`-`a15` of 32 bits, per context, in each PE and in the AC. Comparisons are
signed.

CSET snapshots these PE registers, so the control engine may change them right after CSET:

| Register | Snapshot into | Meaning |
|---|---|---|
| `a8` | `WPTR0` | SW0 target: `[15:0]` SPM address, bit 16 lane |
| `a9` | `WPTR1` | SW1 target, same layout |
| `a10` | `BLKCNT` | Block repeat count |
| `a11` | `REPCNT` | `LOOP` bundle count |
| `a12` | `AGU0` | SP0 start address |
| `a13` | `AGU1` | SP1 start address |
| `a14` | `stride0`, `stride1` | Signed 16-bit strides: `a14[15:0]`, `a14[31:16]` |
| `a15` | `GBASE` | Gather base address |

### 6.3 Instruction formats

Common: `[31:27] op`. Fields an operation does not use must be 0.

**Register form** (ADD, SUB, AND, ADDI, SRLI, branches, JMP):

| Bits | Field |
|---|---|
| 26:23 | `rd` |
| 22:19 | `rs1` |
| 18:15 | `rs2` |
| 14:0 | `imm15`, signed |

**Immediate form** (LI, LUI, REP, CSET, PESTART, HS):

| Bits | Field |
|---|---|
| 26:23 | `rd` |
| 22:16 | zero |
| 15:0 | `imm16` |

**Move form** (MV):

| Bits | Field |
|---|---|
| 26:23 | `dst` locator |
| 22:19 | `src` locator |
| 18:15 | `areg`, the ARF register holding a memory address |
| 14:9 | `rreg`, register or index on the non-memory side |
| 8 | `inc`: after the move, `ARF[areg] += 1` |
| 7:6 | `half`: 00 word, 01 lane 0, 10 lane 1, 11 illegal |
| 5 | `fwd`: a word popped from LINK also pushes to link-out |
| 4:0 | `off`, signed, added to `ARF[areg]` |

`half` applies only when `dst` is a memory locator. It writes one lane of the destination word,
taken from lane 0 of the source, and leaves the other lane unchanged. Both `src` and `dst` being
memory locators is illegal.

How MV finds its operands:

- Memory locators (SPM, LUT, MEM) use the address `ARF[areg] + off`.
- RF, SQCFG, PECSR, and ACSR use the index `rreg`.
- ARF uses index `rreg[3:0]` if the other side is a memory locator, otherwise index `areg`.

### 6.4 Operations

| Code | Name | Effect | PE | AC |
|---|---|---|---|---|
| 0 | ADD | `rd = rs1 + rs2` | Y | Y |
| 1 | SUB | `rd = rs1 - rs2` | Y | Y |
| 2 | ADDI | `rd = rs1 + imm15` | Y | Y |
| 3 | LUI | `rd[31:16] = imm16`, `rd[15:0]` kept | Y | Y |
| 4 | LI | `rd = sext(imm16)` | Y | Y |
| 5 | MV | Move one word | Y | Y |
| 6 | REP | Next bundle runs `ARF[rd]` times, or `imm16` times if `rd = 0` and `imm16 != 0` | Y | Y |
| 7 | CWAIT | Block until compute engine idle and pipeline empty | Y | |
| 8 | BNE | Branch if `rs1 != rs2` | Y | Y |
| 9 | BEQ | Branch if `rs1 == rs2` | Y | Y |
| 10 | BGE | Branch if `rs1 >= rs2` | Y | Y |
| 11 | BLT | Branch if `rs1 < rs2` | Y | Y |
| 12 | JMP | `PC += imm15` | Y | Y |
| 13 | CSET | Snapshot, start compute block at `imm16`; blocks while a block is issuing | Y | |
| 14 | NOP | No operation | Y | Y |
| 15 | HALT | PE: stop until next PESTART. AC: task finished | Y | Y |
| 16 | reserved | Raises ILLEGAL_CTRL | | |
| 17 | SYNC | Block until this context's HS and TS descriptors finish and its stores are accepted by L1 | | Y |
| 18 | YIELD | Offer the array to another READY context | | Y |
| 19 | PESTART | Wait for all PEs to be HALTed, then set their PC to `imm16` and run | | Y |
| 20 | PEWAIT | Block until every PE is idle (Section 7.4) | | Y |
| 21 | HS | Enqueue a head stream (Section 7.2) | | Y |
| 22 | TS | Enqueue a tail stream (Section 7.2) | | Y |
| 23 | AND | `rd = rs1 & rs2` | Y | Y |
| 24 | SRLI | `rd = rs1 >> imm15[4:0]`, logical | Y | Y |
| 25-31 | reserved | Raises ILLEGAL_CTRL | | |

- A REP count of 0 skips the next bundle. The bundle under REP must not be a branch, JMP, or HALT.
- `HS` and `TS` block if their queue is full.
- A PE HALT keeps RF, ARF, and SPM. They persist across PESTART.
- An AC program must run PEWAIT before its HALT. PE state of a finished task is otherwise left
  frozen until the context is reloaded.
- AC HALT cancels the context's unfinished HS, TS, and SQ work, which would otherwise need the array
  or keep fetching. A program that wants its TS stores must run SYNC first.

### 6.5 Locators

| Code | Name | Source | Destination | PE | AC |
|---|---|---|---|---|---|
| 0 | RF | `r[rreg]` | `r[rreg]` | Y | |
| 1 | ARF | ARF register, Section 6.3 | ARF register, Section 6.3 | Y | Y |
| 2 | SPM | Flat SPM word | Flat SPM word | Y | |
| 3 | LUT | LUT entry | LUT entry | Y | |
| 4 | LINK | Pop link-in | Push link-out | Y | |
| 5 | SQ | Pop SQ read queue | Push SQ write queue | Y | |
| 6 | SQCFG | Illegal | SQ register `rreg` (below) | Y | |
| 7 | PECSR | `rreg` 0: PEID, 1: `N_PE` | Illegal | Y | |
| 8 | reserved | | | | |
| 9 | HEAD | Illegal | Push into PE0 link-in | | Y |
| 10 | TAIL | Pop last PE link-out | Illegal | | Y |
| 11 | LOOP | Pop loop FIFO | Push loop FIFO | | Y |
| 12 | MEM | Memory word through L1, at `ARF[areg] + off` | Same | | Y |
| 13 | ACSR | AC register `rreg` (below) | Same | | Y |
| 14-15 | reserved | | | | |

SPM and LUT addresses are window-relative. SPM addresses are flat: word `a` is in bank
`a / SPM_SIZE`, at offset `a mod SPM_SIZE` of the window. MEM, HS, TS, and SQ use physical addresses,
taken from task arguments and checked against the context's memory window (Section 8.3).

An `MV` into ARF takes the whole word. A locator used on an engine whose column is blank raises
ILLEGAL_CTRL. LUT reads sign-extend the entry. LUT writes take lane 0 and update both copies; a
control-engine LUT access stalls any CU lookup in that cycle.

SQCFG registers: 0 `RD_BASE`, 1 `RD_LEN` (writing starts the read), 2 `WR_BASE`, 3 `WR_LEN` (writing
starts the write), 4 `WR_MODE` (bit 0 `PACK16`).

ACSR registers:

| `rreg` | Name | Access |
|---|---|---|
| 0-6 | ARG0-ARG6 from the task descriptor | Read |
| 7 | `N_PE` | Read |
| 8 | LINKCFG (Section 7.3) | Read, write |
| 9 | RESULT0 | Write |
| 10 | RESULT1 | Write |
| 11 | RESULT_CODE | Write |
| 12 | FP sticky flags: bit 0 NV, 1 OF, 2 UF, OR of all PEs | Read |
| 13 | Context ID | Read |

### 6.6 Engine synchronization

Control and compute engines share RF and SPM. Only CSET and CWAIT order them.

- A program must not have the control engine read or write a register, or an SPM address, that a
  running block accesses, unless CWAIT separates them.
- The same rule covers queues. Both engines must not use link-in, link-out, or an SQ queue at once.
- Violations are program bugs with undefined results; hardware need not detect them.
- The instruction-set simulator must detect and report them (Section 14.1).
- Programs that want to overlap prepare the next block's constants in a disjoint register set.

---

## 7. PE array

### 7.1 Structure

```
Figure 2: The single PE array (N_PE = 16)

                       L1 cache: crossbar in front of 4 banks
         ^|                  ^|                  ^|                  ^|
         |v group port       |v                  |v                  |v
     +----------+        +----------+        +----------+        +----------+
     | group 0  |        | group 1  |        | group 2  |        | group 3  |
HEAD | PE0..PE3 |  link  | PE4..PE7 |  link  | PE8..PE11|  link  |PE12..PE15| TAIL
 --->|          |------->|          |------->|          |------->|          |--->
  ^  +----------+        +----------+        +----------+        +----------+  |
  |                                                                            |
  |                         +------------------------+                         |
  +-------------------------| Loop FIFO (per context |<------------------------+
                            | window)                |
                            +------------------------+

   Each hop: 32-bit data, valid/ready, FIFO of LINK_DEPTH words per context.
```

- PEs form one linear chain. There is no other inter-PE path.
- A group of 4 PEs shares one L1 port (Section 5.9).
- The loop FIFO closes the ring, as in GenDP. It holds `LOOP_WORDS` words, divided by per-context
  windows from the task descriptor, with a default of 3072 words each, GenDP's depth.

### 7.2 Head and tail streams

The **head stream engine (HS)** feeds PE0. The **tail stream engine (TS)** drains the last PE. Each
is per context, with a queue of `HS_QUEUE` descriptors. Both go through L1.

| Op | Arguments in AC ARF | Meaning |
|---|---|---|
| HS | `a5` header word, `a6` address, `a7` word count | Read `a7` words and push them into HEAD |
| TS | `a8` address, `a9` word count, `a10` skip count | Discard `a10` words, then store `a9` words |

HS instruction field: `imm16[0]` HDR. When set, HS pushes `a5` before the words it reads.

- HS sustains 1 word per cycle, using one 16-byte L1 read per 4 words.
- HS and TS run only while their context owns the array, and they finish in order. HS prefetch
  (Section 8.6) continues regardless.
- HDR exists so that a per-column header does not need `MV HEAD`, which would stop the AC from
  queueing ahead. Keeping the queue full is what lets prefetch see future columns.
- An HS with count 0 pushes only its header if HDR is set, as the first columns of a Nussinov strip
  need, and otherwise does nothing. A TS with `a9 = 0` only discards `a10` words.
- Arguments are copied when the descriptor is enqueued.
- `a0`-`a10` are ordinary registers between these operations, so programs may reuse them.
- `MV HEAD` waits until all earlier HS descriptors have finished, so HEAD pushes stay in AC order.
- `MV ... TAIL` waits until all earlier TS descriptors have finished.
- When no TS descriptor is active and LINKCFG does not send the tail to the loop FIFO, tail words
  wait in the link. A program that leaves them there will stall the chain.

### 7.3 Head and tail routing

LINKCFG bits, per context:

| Bit | Name | 0 | 1 |
|---|---|---|---|
| 0 | `HEAD_LOOP` | HEAD comes from HS and `MV HEAD` | Loop FIFO feeds PE0 automatically |
| 1 | `TAIL_LOOP` | TAIL goes to TS and `MV TAIL` | Last PE feeds the loop FIFO automatically |

With `HEAD_LOOP = 1`, using HS or `MV HEAD` raises ILLEGAL_CTRL. With `TAIL_LOOP = 1`, using TS or
`MV TAIL` raises ILLEGAL_CTRL. AC `MV LOOP` stays available in all modes. Kernels such as Chain that
mix sources leave both bits 0 and move words with the AC.

### 7.4 Barrier

PEWAIT completes when, for every PE: the control engine has HALTed, the compute engine is idle with
an empty pipeline, and the SQ write queue is empty with all its stores accepted by L1. Words left in
link FIFOs do not prevent completion. PEWAIT says nothing about TS; use SYNC for that.

### 7.5 Deadlock

Elastic links can deadlock if a program is wrong: for example, the loop FIFO fills while the chain
waits on it.

- Hardware does not prevent this. The program must keep occupancy within the window.
- A push into a full loop FIFO stalls; it does not overwrite.
- The watchdog (Section 9.8) raises WATCHDOG when no progress is made.

### 7.6 Passing parameters to PEs

PEs cannot read task arguments directly. The AC sends them through the chain:

1. The AC pushes each value with `MV HEAD`, and issues a TS with `a9 = 0` to discard them at the tail.
2. Each PE reads them with `MV ARF, LINK` and `fwd` set, so the next PE sees them too.
3. A PE derives per-PE values from PEID, read with `MV ARF, PECSR`.

---

## 8. Memory system

### 8.1 Hierarchy

```
Figure 5: Memory hierarchy and who can reach what (drawn at N_PE = 16)

  Level   Memory          Size       Reached by                 Latency
  -----   -------------   --------   ------------------------   -----------------
  L0      Register file   32 x 32b   CU, control engine         0, in-pipe
  L0      Link FIFOs      20 x 32b   Neighbor PEs               1 cycle per hop
  L0      SPM             4 KB/PE    CU, control, gather        1 cycle
  L1      L1 cache        256 KB     SQ, HS, TS, AC             4 cycles on a hit
  L2      Chip L2         system     L1 misses, stores, loader  system
  L3+     DRAM            system     Through L2                 system

     PEs <--(SQ, group ports)--+
     PE0 <--(HS)---------------+--> crossbar --> 4 banks --> MSHRs, WCB --> AXI4 --> L2
     PEn ---(TS)---------------+
     AC  <--(MV MEM)-----------+
```

### 8.2 SPM

- Two single-port banks per PE of `SPM_BANK_WORDS` words of 32 bits.
- Each word has lane write enables.
- Each context has a window from its descriptor: offsets `[SPM_BASE, SPM_BASE + SPM_SIZE)` in both
  banks. `SPM_SIZE` must be a power of 2. Default: context `c` gets `SPM_BASE = 256c`,
  `SPM_SIZE = 256`.
- The window gives 512 words per context, the same capacity GenDP gives POA.
- A context may use the whole SPM (`SPM_SIZE = 512`) when no other context is active. This is
  "exclusive mode". The host must guarantee no other context is active.
- Hardware does not clear the SPM. Reads of never-written words return an unspecified value.
  Reference programs zero their windows at task start, so 4-state simulation stays free of X.

### 8.3 L1 cache organization

L1 is a hardware-managed, physically addressed, non-blocking cache shared by all contexts.

| Item | Value |
|---|---|
| Capacity | `N_BANK * L1_BANK_BYTES`, 256 KB |
| Line | `L1_LINE_BYTES`, 64 bytes, moved as 4 beats of 16 bytes |
| Associativity | `L1_WAYS`, 4 |
| Banks | `bank = (addr / 64) mod N_BANK`, so lines interleave across banks |
| Sets | 256 per bank; 1024 in total |
| Replacement | Tree pseudo-LRU, among the ways the context may fill |
| Write policy | Write-through, no write allocate |
| Hit latency | 4 cycles, pipelined at one beat per bank per cycle |
| Valid bits | Separate from tag memory, so that all lines can be invalidated in one cycle |

**Requesters.** N_BANK group ports, HS, TS, and the AC, through one crossbar. HS and AC share a
requester slot. Each bank grants one beat per cycle, round robin. Requests carry a context ID and a
slot number, and responses may return out of order. Stores enter through one arbiter, at most one per
cycle for the whole cache. A store needs only the tags, so stores to a bank may be granted every cycle.
A read waits for the data write of any store before it, and gets a turn after 4 stores in a row.

**Memory window.** Each context has `[MEM_BASE, MEM_BASE + MEM_SIZE)` from its descriptor. A demand
access outside it raises WINDOW. A prefetch outside it is dropped.

**Fill mask.** Each context has a 4-bit WAYMASK from its descriptor, naming the ways it may fill. It
may hit in any way. Reserving ways protects a resident working set from a streaming task (Section
12.3). The default is all ways.

**Bank layout rule.** Bank conflicts depend on addresses. Streams read in step by many PEs must not
start in the same bank: modelled, aligned streams run 2.65x slower (Section 12.2). Reference data
layouts space PE streams so that the stride in lines is 1 modulo `N_BANK`.

### 8.4 Reads and misses

A read that hits returns its beat in 4 cycles. A read that misses allocates or joins an MSHR.

- **MSHR.** One per line in flight, `MSHR_PER_BANK` per bank. Holds the line address, context, and up
  to 4 waiting requesters. If no MSHR or waiter slot is free, the requester retries.
- **Fill.** A 64-byte AXI read. Beats are written to the data array and forwarded to each waiter.
- **Delivery rule.** A demand miss returns its beat to the requester's own queue. Forward progress
  must not depend on the line surviving in the cache until the context next runs.
- **Demand count.** `DM[ctx]` counts that context's MSHRs with at least one demand waiter. It drives
  switching (Section 9.4). A demand read that joins a prefetch fill counts.

Fills, like all L1 miss handling, complete regardless of which context owns the array.

### 8.5 Writes

Every store goes to L2. A store that hits also updates the line. A store that misses allocates
nothing.

Stores pass through a write-combining buffer (WCB) of `WCB_ENTRIES` lines, shared by contexts, with
one context per entry. An entry flushes to AXI when all 16 of its words are written, when it has been
idle for 64 cycles, when the WCB needs the entry, when a read miss needs that line, or during DRAIN.
Partial lines use `WSTRB`. An entry waiting to be sent still takes stores to its line, until the sender
starts on it. An entry frees when its last beat leaves. Its line stays pending in a table of 8 entries,
the Section 8.7 limit, until the B response arrives.

`WCB_ENTRIES` must cover the lines stored to at the same time. If it does not, entries flush with one
word each. Measured on RTL at `N_PE = 16`, Policy Evaluation F16, 1024 states, D = 8: a sweep takes
11563 cycles with 8 entries, 2007 with 16, and 1850 with 32. [Certain as RTL measurement]

This policy leaves L1 with no dirty data, so there is no flush at task end, no eviction write-back,
and no cross-context data hazard. It fits these kernels: what they write is either output that must
reach L2 anyway, or a small array that stays resident because earlier reads allocated it.

**Ordering rules.** These are normative. Section 17 records that removing any one causes stale reads.

| Rule | Statement |
|---|---|
| O1 | A read miss to a line with a write pending waits until the write is acknowledged. Pending means in the WCB, or sent to AXI with no B response yet. A prefetch to such a line is dropped |
| O2 | A store to a line with a fill in flight marks that fill no-install. The fill still serves its waiters, but the line is not installed |
| O3 | A read must not join a no-install fill. It retries, and O1 then applies |

O1 is needed because AXI does not order reads against writes. O2 is needed because the fill may
have sampled L2 before the store.

### 8.6 Stream prefetch

HS and SQ know their future addresses, so they prefetch instead of relying on a predictor.

- HS looks up to `HS_PF_LINES` lines ahead, across all queued descriptors.
- Each SQ read looks up to `SQ_PF_LINES` lines ahead.
- Prefetches have the lowest arbitration priority. They are dropped if no MSHR is free.
- Prefetch runs whether or not its context owns the array.
- Lookahead must cover L2 latency: `HS_PF_LINES * 64` bytes at the stream's byte rate. Modelled in
  Section 12.1.

### 8.7 L2 interface

The accelerator is an AXI4 master. The L2 itself is outside this design.

| Item | Rule |
|---|---|
| Data width | `AXI_DATA_W`, 128 bits |
| Address width | `ADDR_W`, 32 bits |
| Reads | One 4-beat INCR burst per line |
| Writes | INCR bursts within a line, with `WSTRB` |
| IDs | Reads: one ID per bank. Writes: one ID. Loader and task fetch: one ID |
| Outstanding | Reads up to the MSHR total, 32. Writes up to 8 |
| Arbitration | Round robin over banks, WCB, and loader |
| `AxCACHE` | Parameter `AXI_CACHE`, default `4'b1111` (allocate in L2) |
| `AxPROT` | `3'b000` |
| Errors | `SLVERR` or `DECERR` faults the owning context with AXI_ERR. A prefetch error is ignored. A fill with any bad beat installs nothing. An error on a status write is ignored |

The loader reads images and writes status directly over AXI, not through L1.

### 8.8 Ordering and coherence

Within one context:

- A store is **accepted** when L1 takes it. Any read issued after that sees it, by rules O1 to O3.
- Stores from one requester are accepted in order.
- Different requesters are ordered only by PEWAIT and SYNC. For example, TS stores from one strip are
  visible to HS reads of the next only because the program runs SYNC between them.
- AC HALT does not reach DONE until the context's WCB entries are flushed and acknowledged.

Across contexts, tasks must not share writable memory.

With the host:

- The host must clean CPU caches before pushing a task, unless the chip keeps L2 coherent with them.
- L1 is not snooped. Valid bits are cleared when a task is bound, so a task cannot read lines left
  over from before the host's writes. `KEEP_L1` skips this for back-to-back tasks on unchanged data.
- Clearing also marks in-flight fills no-install. The other context loses only performance, because
  L1 holds no dirty data.
- After DONE, all results are in L2. The host invalidates CPU caches if needed.

---

## 9. Multithreading and dynamic switching

### 9.1 Model

A context is one dynamic program instance with its own program, state, and memory windows. Exactly
one context owns the array at a time; `cur_ctx` names it. L1 miss handling, prefetch, write-through,
and the loader work for all contexts at once. That concurrency is where the benefit comes from.

### 9.2 State classes

Every piece of mutable array state falls in exactly one class:

| Class | State | Switch action |
|---|---|---|
| Banked | RF, ARF, ACCR, control PC and REP counter, compute PC, `REPCNT`, `BLKCNT`, AGUs, strides, `WPTR0`, `WPTR1`, `GBASE`, SLAST, FP flags, KMODE, link FIFOs, SQ queues and pointers, AC PC, AC ARF, HS and TS state, LINKCFG | Index by `cur_ctx`; nothing moves |
| Windowed | SPM, loop FIFO | Base and limit registers select the window |
| Per-context bank | Control, compute, and AC instruction memories, LUTs | Fetch from the bank of `cur_ctx` |
| Shared, drained | CU pipelines, decoders | Drained before the flip |
| Global | L1 data and tags, MSHRs, WCB, AXI, loader, task queue | Always active; requests carry a context ID |

Why banking, not save and restore [Certain as arithmetic]:

- At one RF move per cycle (Section 6.1), saving and restoring 32 registers costs 64 cycles per PE,
  before counting ARF, link FIFOs, and queues, and needs SPM space per context.
- Banking keeps a switch within `SWITCH_LAT`, and needs no reasoning about what is live.
- Cost: state storage roughly doubles. The RF is about 30% of GenDP's PE area, so PE area grows by
  perhaps 20-30%. [Guessing]

Banking also makes the rule uniform: no state is ever copied, so switch correctness does not
depend on where a program happens to be.

### 9.3 Context states

```mermaid
stateDiagram-v2
    [*] --> FREE
    FREE --> LOADING: task bound
    LOADING --> READY: image resident
    LOADING --> FAULT: bad image or AXI error
    READY --> RUNNING: scheduler selects
    RUNNING --> READY: YIELD or quantum
    RUNNING --> BLOCKED: stall event with switch
    BLOCKED --> READY: demand misses returned
    RUNNING --> DRAIN: AC HALT
    RUNNING --> FAULT: fault raised
    BLOCKED --> FAULT: AXI error or abort
    READY --> FAULT: abort
    DRAIN --> DONE: writes complete
    DONE --> FREE: status written
    FAULT --> FREE: status written
```

Figure 6: Context state machine.

### 9.4 Switch triggers

| Event | Condition | Next state of old context |
|---|---|---|
| Stall | `DM[ctx] > 0`, **and** no PE or AC bundle issued for `SW_THRESH` cycles, **and** another context is READY | BLOCKED |
| Yield | AC executes YIELD and another context is READY | READY |
| Quantum | Context has run `QUANTUM` cycles since its first issue after selection, and another context is READY | READY |
| End | AC HALT | DRAIN |
| Fault | Any fault | FAULT |

- **If no other context is READY,** Stall, Yield, and Quantum do nothing. The context keeps the array
  and resumes the moment its data returns. YIELD is then a NOP.
- **A busy array is not stalled.** A miss does not switch contexts by itself. While PEs still issue,
  they are doing that context's useful work, and prefetch usually hides the miss anyway.
- **Selection** is round robin over READY contexts, starting after `cur_ctx`.
- **Idle.** If End or Fault leaves no READY context, the array idles. The first context to become
  READY is selected with no further event.
- **Quantum** enforces fairness, the known weakness of switch-on-event designs [6]. It applies at
  any bundle boundary, which is safe because all state is banked. `QUANTUM = 0` disables it.
- **Wake-up.** A BLOCKED context becomes READY when `DM[ctx]` reaches 0.

Defaults: `SW_THRESH = 8`, `QUANTUM = 65536`, from CSRs (Section 10.2).

**Why this cannot deadlock or starve.** Three rules carry the argument, and Section 17 records that
removing any one breaks it:

| Rule | Without it |
|---|---|
| Fills complete while their context is not running | BLOCKED contexts never wake: 51 of 52 program mixes can deadlock |
| A demand miss delivers data to the requester's queue (Section 8.4) | A competitor can evict the line first, every time, and the context starves |
| A selected context issues one bundle before Quantum can fire | With a small `QUANTUM`, a context can be selected forever without running |

### 9.5 Switch protocol

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant A as AC and stream engines
    participant P as All PEs
    Note over S: trigger, next context chosen
    S->>A: freeze
    S->>P: freeze
    Note over A,P: stop issuing at a bundle boundary
    Note over P: E1, E2, WB drain
    P-->>S: pipe_empty, AND of all PEs
    A-->>S: pipe_empty
    Note over S: flip cur_ctx
    S->>A: new cur_ctx, unfreeze
    S->>P: new cur_ctx, unfreeze
    Note over A,P: fetch from new context banks
    Note over A,P: first bundle issues
```

Figure 7: Context switch sequence, typically 12 cycles. That includes 2 register stages each way for
`freeze`, `pipe_empty`, and `cur_ctx`, which long wires need (Section 13.5). A bundle already in
flight with a LUT lane or SPM bank stall can add cycles, so the contract is `SWITCH_LAT` = 16.

Correctness argument:

- Issue is atomic, so no half-executed bundle exists at freeze. A PE waiting on an empty link or
  queue simply has not issued. It re-evaluates in the new context.
- Drain finishes every issued bundle, so nothing is in flight during the flip.
- L1 requests already sent complete into their own context's queue, by the slot and context ID they
  carry. Nothing about a miss depends on who owns the array.
- Link FIFO contents stay in the old context's bank. In-flight words between PEs are safe.
- HS and TS stop at a word boundary. Their state is banked.

### 9.6 Dynamic program switching

"Switching programs" happens at three levels:

| Level | What happens | Cost |
|---|---|---|
| Context switch | Flip between two resident programs | Typically 12 cycles, at most 16 |
| Hidden reload | One context runs while the loader replaces another context's program | 0 when hidden |
| Exposed reload | The only context finishes and the next task needs a new image | Image size / 16 bytes per cycle, plus L2 latency |

A full image is at most 9248 bytes, so an exposed reload is about 580 beats plus latency. [Certain as
arithmetic]

**Loader.** When a task is bound to a context:

1. If `KERNEL_ID` and `IMG_ADDR` match what that context holds, and `FORCE_RELOAD` is 0, skip to 5.
2. Fetch the image header. Check the magic, that each section fits, and that the sizes add up to
   `IMG_BYTES`. Otherwise fault IMAGE.
3. Stream sections over AXI. Write AC code to the AC bank. Broadcast control code, compute code, and
   LUT data to that context's banks in all PEs, on one shared write bus.
4. Set KMODE.
5. Reset the context's banked state to zero, set its AC PC to 0, and mark it READY.

The loader only writes a context's banks while that context is LOADING, which is never the running
context, so no port conflict with instruction fetch exists. Each context's instruction memory is a
physically separate bank.

All PEs get the same program. A program distinguishes PEs by reading PEID.

### 9.7 Timeline

```
Figure 8: Coarse multithreading, two contexts (not to scale)

 Array   |ctx0 BSW tile 3   |s|ctx1 Nussinov columns       |s|ctx0 BSW tile 4   |s|
 ctx0    |RUNNING           | |BLOCKED ......... READY ....| |RUNNING           | |
 ctx1    |LOADING ... READY | |RUNNING                     | |READY             | |
 Loader  |ctx1 image -->    | |                            | |                  | |
 L2 port |ctx0 prefetch, ctx0 miss fill ---->|ctx1 prefetch ---->|ctx0 fills --->
                            ^                               ^
                            |                               |
                 ctx0 miss, PEs idle 8 cycles     ctx1 miss, PEs idle 8 cycles

 s = context switch, at most SWITCH_LAT cycles
```

### 9.8 Faults and watchdog

| Code | Name | Cause |
|---|---|---|
| 1 | ILLEGAL_CTRL | Reserved or illegal control operation, locator, or bundle |
| 2 | ILLEGAL_COMP | Reserved or illegal compute operation, operand, or format |
| 3 | WINDOW | Access outside a window |
| 4 | AXI_ERR | AXI error response |
| 5 | WATCHDOG | No progress for `WATCHDOG` cycles |
| 6 | IMAGE | Bad image magic or section size |
| 7 | ABORT | Host wrote `CTX_ABORT` |

- A fault affects one context only. Its HS, TS, and prefetch work is cancelled, its outstanding fills
  finish and are discarded, its WCB entries drain, and the status record is written. Other contexts
  continue.
- **Watchdog** counts while the context is RUNNING and nothing progresses: no bundle issues in any PE
  or the AC, no HS or TS word moves, and `DM[ctx] = 0`. Any of those resets it. Default
  `WATCHDOG = 2^20`; 0 disables it. A hung AXI response never fires it, because the miss stays
  outstanding.
- **Abort** of a RUNNING context uses the normal switch protocol first.
- A second fault on a context already in FAULT is ignored.

---

## 10. Host interface

### 10.1 Top-level ports

| Port | Width | Meaning |
|---|---|---|
| `clk_i` | 1 | Single clock domain |
| `rst_ni` | 1 | Active-low synchronous reset |
| `s_axil_*` | 32-bit | AXI4-Lite CSR slave |
| `m_axi_*` | 128-bit | AXI4 master to L2 |
| `irq_o` | 1 | Level interrupt |

### 10.2 CSR map

Global registers:

| Offset | Name | Access | Fields |
|---|---|---|---|
| 0x000 | ID | RO | `0x474D5458` |
| 0x004 | CFG | RO | `[7:0]` N_PE, `[11:8]` N_CTX, `[16:12]` N_BANK, `[20:17]` N_SLICE |
| 0x008 | CTRL | RW | bit 0 ENABLE, bit 1 SOFT_RESET (self-clearing) |
| 0x00C | STATUS | RO | bit 0 BUSY, bit 1 Q_OVERFLOW (sticky, cleared by CTRL write) |
| 0x010 | IRQ_STATUS | W1C | bit `c` DONE for context `c`, bit `8+c` FAULT |
| 0x014 | IRQ_ENABLE | RW | Same layout |
| 0x018 | TASK_PUSH | WO | Descriptor address, 64-byte aligned |
| 0x01C | TASKQ_STATUS | RO | `[3:0]` count, bit 8 FULL |
| 0x020 | QUANTUM | RW | Cycles, default 65536 |
| 0x024 | SW_THRESH | RW | Cycles, default 8 |
| 0x028 | WATCHDOG | RW | Cycles, default 2^20 |
| 0x02C | MODE | RW | bit 0 SPLIT: one task per slice. Reset 0, joined. A write is ignored unless `N_SLICE > 1`, BUSY is 0, and the queue is empty (`spec/batched.md`) |

Per-context block at `0x100 + 0x40*c`, for `c` from 0 to `N_SLICE * N_CTX - 1`. Context `c` of
slice `s` is global context `s * N_CTX + c`, here, in IRQ_STATUS, and in IRQ_ENABLE. Joined, only
slice 0's contexts take tasks, so the numbering is the unsliced array's.

| Offset | Name | Access | Fields |
|---|---|---|---|
| 0x00 | CTX_STATE | RO | `[3:0]`: 0 FREE, 1 LOADING, 2 READY, 3 RUNNING, 4 BLOCKED, 5 DRAIN, 6 DONE, 7 FAULT |
| 0x04 | CTX_PC | RO | AC PC |
| 0x08 | CTX_DESC | RO | Current descriptor address |
| 0x0C | CTX_FAULT | RO | Last fault code |
| 0x10 | CTX_ABORT | WO | Write 1 to abort |
| 0x14 | PERF_RUN_LO | RO | Cycles owning the array, low word |
| 0x18 | PERF_RUN_HI | RO | High word |
| 0x1C | PERF_STALL | RO | Cycles owning the array with no bundle issued |
| 0x20 | PERF_SWITCH | RO | Switches away from this context |
| 0x24 | PERF_BUNDLES | RO | Compute bundles issued, all PEs |
| 0x28 | PERF_L2_RD | RO | Bytes read from L2 |
| 0x2C | PERF_L2_WR | RO | Bytes written to L2 |
| 0x30 | PERF_L1_HIT | RO | L1 demand hits |
| 0x34 | PERF_L1_MISS | RO | L1 demand misses |

Counters reset when a task is bound. A write to a RO register is ignored. Reads of unmapped
offsets return 0.

Behavior of the global controls:

- **Reset:** all contexts FREE, the queue empty, `ENABLE = 0`, and CSRs at their defaults.
- **ENABLE = 0** stops new dispatches. Tasks already bound keep running.
- **SOFT_RESET** returns to the reset state at once. No status records are written. The core stays
  in reset until AXI traffic already in flight has finished, so a stale response cannot reach new work.
  A task pushed during that time waits in the queue.
- **`irq_o`** is high while `IRQ_STATUS & IRQ_ENABLE` is non-zero.
- **DONE** bits set only for tasks with IRQ_ON_DONE. FAULT bits always set.

### 10.3 Task descriptor

64 bytes in memory, 64-byte aligned.

| Offset | Field |
|---|---|
| 0x00 | MAGIC `0x474D5431` |
| 0x04 | `[15:0]` KERNEL_ID, bit 16 IRQ_ON_DONE, bit 17 FORCE_RELOAD, bit 18 KEEP_L1, `[23:20]` WAYMASK (0 means all ways) |
| 0x08 | IMG_ADDR |
| 0x0C | IMG_BYTES |
| 0x10 | MEM_BASE, physical byte address |
| 0x14 | MEM_SIZE, bytes |
| 0x18 | `[15:0]` SPM_BASE, `[31:16]` SPM_SIZE, words within each bank |
| 0x1C | `[15:0]` LOOP_BASE, `[31:16]` LOOP_SIZE, words |
| 0x20-0x38 | ARG0-ARG6 |
| 0x3C | STATUS_ADDR, 32-byte aligned |

Kernel IDs: 1 BSW, 2 PairHMM, 3 POA, 4 Chain (matching GenDP's simulator), 5 Nussinov, 6 Policy
Evaluation. IDs from 256 upward are free for user kernels.

A descriptor with a bad MAGIC, or a task whose descriptor fetch fails, is reported as fault IMAGE
or AXI_ERR on the context it was bound to. No status record is written, because STATUS_ADDR cannot be
trusted. CTX_FAULT and the FAULT interrupt still report it.

- `SPM_SIZE` or `LOOP_SIZE` of 0 means the default window: equal shares of the memory over `N_CTX`.
- `IMG_ADDR` must be 16-byte aligned, or the task faults IMAGE.
- The low bits of an unaligned descriptor or status address are ignored, so bursts stay within 4 KB.

### 10.4 Kernel image

Header, 32 bytes:

| Offset | Field |
|---|---|
| 0x00 | MAGIC `0x474D5449` |
| 0x04 | `[15:0]` KERNEL_ID, `[31:16]` KMODE |
| 0x08 | AC_WORDS, 64-bit bundles |
| 0x0C | CTRL_WORDS, 64-bit bundles |
| 0x10 | COMP_WORDS, 128-bit bundles |
| 0x14 | LUT_ENTRIES, 16-bit entries |
| 0x18 | Reserved, 0 |
| 0x1C | Reserved, 0 |

Payload: AC code, PE control code, PE compute code, LUT data, each padded to a 16-byte boundary.

### 10.5 Task flow

```mermaid
sequenceDiagram
    participant H as Host
    participant Q as Task queue
    participant S as Scheduler
    participant L as Loader
    participant A as AC and array
    participant M as L2
    H->>M: write descriptor and data
    H->>Q: TASK_PUSH address
    Q->>S: task available
    S->>S: find FREE context
    S->>M: fetch descriptor
    S->>L: bind task to context
    L->>M: read image if not resident
    L->>S: image resident
    S->>A: select context
    A->>M: L1 misses and write-through
    A->>A: run program
    A->>S: AC HALT
    S->>S: wait for write-through to finish
    S->>M: write status record
    S->>H: interrupt if requested
```

Figure 9: Task lifecycle.

Tasks are dispatched from the queue in FIFO order to the lowest-numbered FREE context. The queue
holds 8 entries. A push while full is dropped and sets `Q_OVERFLOW`, so the host must check
`TASKQ_STATUS`.

### 10.6 Status record

32 bytes written to STATUS_ADDR, in this order, before DONE is reported:

| Offset | Field |
|---|---|
| 0x00 | RESULT_CODE: 0 OK, 1 NOT_CONVERGED, 2 NONFINITE, 3 BAD_ARGS, `16 + fault code` for faults |
| 0x04 | RESULT0 |
| 0x08 | RESULT1 |
| 0x0C | FP sticky flags |
| 0x10 | Run cycles, low word |
| 0x14 | Run cycles, high word |
| 0x18 | Switch count |
| 0x1C | Fault detail: faulting PC for ILLEGAL and WINDOW faults, else 0 |

---

## 11. Kernel mappings

### 11.1 Overview

| Kernel | Dependency | Mapping | Format | Hardware features used |
|---|---|---|---|---|
| BSW | Last 2 wavefronts | Row per PE, query streamed, loop FIFO between passes | I16x2 | ALU tree, lanes, loop FIFO |
| PairHMM | Last 2 wavefronts | Same shape as BSW, log domain | I32 | LOGSUM, MATCH |
| POA | Graph, long range | Row per PE, predecessors in SPM | I32 | SPM, SQ side port, branches |
| Chain | Last N anchors | Anchors held in PEs, broadcast through chain | I32 | MUL, LOG2, AC-driven head |
| Nussinov | Whole row and column | Strips of rows, column stream | I16x2 | Stream operands, ACCR, HMAX, PACK |
| Policy Evaluation | Sparse, global | State rows per PE, V replicated in SPM | F16x2 | Gather, MUL into ACCR, SQ |

The GenDP kernels follow the paper's mappings. Only differences are given.

### 11.2 PairHMM

- Runs in log2 domain on I32, as the evaluated GenDP design does. The sum of probabilities uses the
  LOGSUM table: `log2(2^a + 2^b) = max(a,b) + LOGSUM(|a - b|)`.
- Quality-to-probability tables live in the LUT's MATCH region (Section 5.6).
- As in GenDP, the pruning-based scan phase runs here, and the host re-computes pruned cases. A cell
  below the threshold in the parameter block becomes the neutral value.
- Values are log2 in units of 1/256, with neutral `-2^24`. `LSHIFT = 4` indexes LOGSUM in steps of 1/16.
- Stream, per column, 4 words: symbol, then M, I, D of the row above. Each PE keeps the three values
  of column `j-1` of that row, and M, D of its own row.
- The last row sums its cells. Its `LOOP` bundles run with `REPCNT = 1`; every other row skips them.

### 11.3 POA

- Same row-per-PE mapping. Each cell's H, E, F are also stored in SPM for later rows.
- The 512-word window holds the paper's 128-cell range at 4 words per cell.
- Predecessor lists arrive through the SQ read queue, and move directions leave through the SQ write
  queue. These were GenDP's POA bottlenecks at the first and last PE (paper Sec. 7.2).
- Dependencies beyond the window run on the host, as in GenDP.
- Rows are sequence positions, columns are graph nodes in topological order. Stream, per node, 3 words:
  base, then H, F of the row above.
- The ring holds H, E, F, and the H received from above, because the row above's values at a
  predecessor are not otherwise reachable from this PE.
- Predecessor lists are a count, then that many distances `v - u`. The control engine walks them.
- Move word: code in `[7:0]`, diagonal distance in `[15:8]`, E distance in `[23:16]`. Each PE writes a
  table row per pass. RESULT0 is the best H, RESULT1 its position, `row << 16 | node`.

### 11.4 Chain and BSW

- **Chain** uses the reordered algorithm (paper Sec. 2.3) with `N = 64`. With 16 PEs, each PE holds 4
  anchors and processes them in turn, so `N = N_PE * C` with `C = 4`.
  - Per step the AC pushes anchor `i`, its replacement `i + N`, and a reduce seed. The PE holding
    `i + 1` puts its final score on the reduce word, which returns through the tail.
  - Score word: `(f << 8) + (predecessor index mod 256)`, so one MAX updates score and pointer.
    `QSHIFT = 8` scales the gap term, so a MUL by `2^16` shifts a score left by 8.
- **BSW** runs two independent tables per PE, one per I16x2 lane, where GenDP ran four 8-bit tables.

### 11.5 Nussinov

**Approach.** A strip of `R = 2 * N_PE` rows runs at a time, bottom strip first. Each PE owns 2 rows
of the strip, one per CU. For each column `j`, a single stream of column values flows down the chain.
Every PE combines each passing word with its own row data, then appends its finished cells to the
same stream, where they feed the PEs above.

```
Figure 10: Strip mapping (N_PE = 4, so R = 8 rows per strip)

                     columns j -->
          +---+---+---+---+---+---+---+---+---+---+---+---+
   row 0  | 0 |   |   |   |   |   |   |   |   |   |   |   |  top strip, runs second
   row 1  |   | 0 |   |   |   |   |   |   |   |   |   |   |  PE3 = rows 0, 1
   row 2  |   |   | 0 |   |   |   |   |   |   |   |   |   |  PE2 = rows 2, 3
   row 3  |   |   |   | 0 |   |   |   |   |   |   |   |   |  PE1 = rows 4, 5
   ...    |   |   |   |   | . |   |   |   |   |   |   |   |  PE0 = rows 6, 7
   row 7  |   |   |   |   |   |   |   | 0 |   |   |   |   |
          +---+---+---+---+---+---+---+---+---+---+---+---+
   row 8  |                               | 0 |   |   |   |  bottom strip, runs first
   ...    |                               |   | . |   |   |  already complete when
   row 11 |                               |   |   | 0 |   |  the top strip runs
          +-------------------------------+---+---+---+---+

   PE0 owns the BOTTOM rows of a strip, because finished cells
   flow downstream toward the rows that need them.
```

**Indexing.** For a strip with rows `[i_top, i_bot]`, `i_bot` is odd, and:

```
PE p, CU0:  i0(p) = i_bot - 2p        (odd row)
PE p, CU1:  i1(p) = i_bot - 2p - 1    (even row)
```

**Why one stream suffices.** Cell `(i,j)` needs `N(m,j)` for all `m` in `(i, j]`, in the form
`N(i,m-1) + N(m,j)`. Rows below the strip are complete and come from memory. Rows inside the strip
are produced just upstream. Taken in descending `m`, those two ranges form one continuous stream:

```
Figure 11: Column stream for column j, as seen on each link

        memory words (A_j of them)        appended by PEs
   HS -> [x_j] [q=j/2] [...] [q=(i_bot+1)/2] -> PE0 appends [w0]
                                                  PE1 appends [w1]
                                                  PE2 appends [w2] ...

   PE p consumes the header, the A_j memory words, and w0..w(p-1),
   forwarding each. Then it finishes its two cells and appends w(p).

   link into PE0: [hdr][A words]
   link into PE1: [hdr][A words][w0]
   link into PE2: [hdr][A words][w0][w1]
   tail         : [hdr][A words][w0]...[w(P-1)]  -> skip hdr and A, store w
```

**Word format (I16x2).** A stream word holds a row pair of one column:
`lane 0 = N(2q, j)`, `lane 1 = N(2q+1, j)`. PE `p` emits `w(p) = {v0, v1}` with `v1` in lane 0,
`q = i1(p)/2`, so PE output and memory words have the same format.

**Row store.** Each CU keeps its row in SPM, one bank per CU, in a matching pairing so a single
bundle does two MACs per CU:

```
Row word q holds:  lane 0 = N(i, 2q-1),  lane 1 = N(i, 2q)
Stream word q holds: lane 0 = N(2q, j),  lane 1 = N(2q+1, j)

Lane by lane this gives N(i, m-1) + N(m, j) for m = 2q and m = 2q+1.
```

**Rules for neutral values.** These make the lanes safe without any masking logic:

- Set `SAT = 1`. The neutral value is -32768 for I16x2, `0x80000000` for I32, and -infinity for
  F16x2.
- Any value plus neutral loses to any valid cell, even if the row store holds stale data. This
  relies on saturation: `x + (-32768) <= -1`, and valid cells are `>= 0`.
- F16x2 relies on `MAX` ignoring NaN, for the `+inf + -inf` case.
- A PE emits, for each of its rows at column `j`: neutral if `i > j`, 0 if `i = j`, the computed
  value otherwise.
- All pair scores must be `>= 0`. The mapping relies on `N` being monotone.

**Per-column values for PE `p`:**

```
A_j   = (j > i_bot) ? floor(j/2) - (i_bot+1)/2 + 1 : 0     memory words in the stream
REPCNT = A_j + p
q0    = (j > i_bot) ? floor(j/2) : (i_bot-1)/2              first row word; stride -1
AGU0  = q0 - i_top/2                                        row store of CU0, bank 0
AGU1  = q0 - i_top/2 + SPM_SIZE                             row store of CU1, bank 1
WPTR0 = word (j+1)/2 - i_top/2, integer division            row store write at k = j
WPTR1 = the same word, plus SPM_SIZE
Lane of both writes: lane 0 if j is odd, lane 1 if j is even
```

The `q0` value matters. With no memory words, the first word a PE sees is `w0`, at pair
`(i_bot-1)/2`, not `j/2`. The first model of this mapping got it wrong and failed 216 of 400 tests.

**Compute block for one column:**

```
B0       FWD   CU0: r2 <- COPY(SIN)                     ; pop header x_j
B1 (I32)       CU0: r4 <- MIN(MATCH(r0,r2), COPY(lim0)) ; d(i0,j)
               CU1: r5 <- MIN(MATCH(r1,r2), COPY(lim1)) ; d(i1,j)
B2             CU0: ACC <- ADD(MAX(SLAST,ZERO), COPY(r4))  ; pair term seeds ACCR
               CU1: ACC <- ADD(MAX(r9,ZERO),    COPY(r5))
B3 LOOP FWD    CU0: ACC <- MAX(ADD(SIN,SP0), ACC)       ; 2 MACs per CU per cycle
               CU1: ACC <- MAX(ADD(SIN,SP1), ACC)
B4             CU0: r7 <- HMAX(ACC)                     ; N0
               CU1: r8 <- HMAX(ACC)
B5             CU0: r9 <- CMPGT(d0,ZERO,r7,c0)          ; v0
               CU1: r8 <- MAX(COPY(r7), COPY(r8))       ; N1
B6             CU0: SW0 <- COPY(r9)                     ; row store, row i0
               CU1: r10 <- CMPGT(d1,ZERO,r8,c1)         ; v1
B7 END         CU0: SOUT <- PACK(COPY(r10), COPY(r9))   ; append w(p)
               CU1: SW1 <- COPY(r10)                    ; row store, row i1
```

Register roles: `r0`, `r1` are this PE's row symbols. `lim` is `0x7FFF` if `j - i > L`, else 0.
`d0`, `d1` hold `j - i` per lane. `c0`, `c1` are 0 if `i = j`, else neutral. `r9` carries `v0` into
the next column as `N(i0, j-1)`.

**Tail budget.** From the last `LOOP` issue at cycle 0, with dependent bundles 2 cycles apart: B4 at
1, B5 at 3, B6 at 5, B7 at 7, next CSET takes effect at 8, next B0 at 9, B1 at 11, B2 at 13, next
`LOOP` at 14. That is 13 non-streaming cycles plus the header pop, inside the budget `T_TAIL = 16`.
[Likely] An earlier draft stored rows from the control engine after CWAIT, which cost about 19
cycles. SW0 and SW1 exist to remove that.

Two details that look wrong but are correct:

- **Pair term, row `i0`.** It needs `N(i0+1, j-1)`, which is lane 0 of the last word this PE
  consumed in the previous column. That is SLAST. Lane 1 of SLAST gives `N(i0+2, j-1) + d`, which is
  a harmless lower bound because `N` is monotone.
- **`MAX(x, ZERO)` in B2.** When `j = i+1`, the inner cell is empty and must count as 0, but the
  stream gives neutral.

Row stores are unconditional: a store at `k = j` for a row with `i > j` writes a cell that is never
read, and the store at `k = i` writes the 0 that row `i` needs, so row stores need no per-strip
setup. The next column's constants (`lim`, `d`, `c`, `a8`-`a13`) are prepared by the control engine
while the current block runs. Even and odd columns use separate constant registers for this.

**Strip start.** The AC passes `i_top` to the PEs (Section 7.6), then streams the strip's symbol
words in ascending row order, so the last PE's rows come first. PE `p` forwards `2(N_PE - 1 - p)`
words, then keeps 2: `r1` first, then `r0`. Each PE then sets SLAST and `r9` to neutral.

**AC flow.**

```
zero row stores (once per task)
for each strip, bottom to top:
    pass i_top to PEs; PESTART strip program; HS strip's symbol words
    for j in the strip's columns:
        MV a5 <- MEM symbol word of j
        HS  HDR, column j at COL + 4*col_base(j), A_j words
        TS  column j at COL + 4*(col_base(j) + floor(j/2) - q_first),
            N_PE - inv words, skip 1 + A_j + inv
    PEWAIT
    SYNC                        ; stores accepted before the next strip reads
RESULT0 <- MEM word of pair q = 0 in column n-1
```

`inv` counts leading PEs whose rows are all below the diagonal at column `j`:
`inv = max(0, ceil((i_bot - 1 - j) / 2))`. The first stored word is pair
`q_first = (i_bot - 1 - 2*inv) / 2`.

There are no explicit switch points. If prefetch falls behind and the array idles on a miss, the
scheduler switches (Section 9.4). The cache also reuses column data across strips for free, cutting
L2 traffic about 5x (Section 12.1).

The AC does about 12 bundles of work per column, against a minimum column time of about
`N_PE + T_TAIL + 2` = 34 cycles at `N_PE = 16`, so it stays ahead and the HS queue stays full. [Likely]

**Column store in L2.** Packed, column-major, with each column starting from its bottom row, so the
prefix of a column is exactly what a strip streams:

```
col_base(j) in words:  h = floor(j/2);  j even: h(h+1);  j odd: (h+1)^2
word of pair q in column j:  col_base(j) + floor(j/2) - q
column j holds floor(j/2) + 1 words;  n = 510 needs 261120 bytes
```

If `j` is even, the top pair's lane 1 (`row j+1`) holds neutral, which PEs emit by the rule above.

**Arguments and limits.**

| Item | Value |
|---|---|
| ARG0 | Address of symbol words `{x, x}`, 32 bits each, padded by the host to a multiple of `R` |
| ARG1 | `n` |
| ARG2 | `L` |
| ARG3 | Column store address (`COL`) |
| ARG4 | `SPM_SIZE` of the task, which the program needs for its row stores. 0 means 256 |
| RESULT0 | Lane 0 is `N(0, n-1)`; lane 1 is `N(1, n-1)` |
| Max `n`, I16x2 or F16x2, default window | 510 |
| Max `n`, I16x2 or F16x2, exclusive mode | 1022 |
| Max `n`, I32 | 254, or 510 exclusive |
| Score range, I16x2 | Sum of all pair scores must stay below 32767 |
| Bad arguments | RESULT_CODE 3 BAD_ARGS, set by the program |

Rows are padded to a multiple of `R`. Padded rows use symbol 4 and never produce valid cells.

**I32 and F16x2.** The block has the same shape. F16x2 is identical with -infinity as neutral. I32
carries one value per word, so PEs emit `v0` then `v1` as two words, `REPCNT = A_j + 2p`, and peak
rate halves. SW0 and SW1 write one lane, so I32 row stores use a one-bundle store block through SP0
and SP1. The I32 column store keeps column `j` at word `j(j+1)/2`, with row `i` at offset `j - i`. All
three variants were checked against the golden model (Section 17).

### 11.6 Policy Evaluation

**Approach.** Rows are split evenly across PEs. V is replicated in every PE's SPM, so each gather is
local. Each sweep has three phases: broadcast V, process rows, reduce `Delta`.

```
Figure 12: One Policy Evaluation sweep

     V in memory            PE chain                     Row streams in memory
     (through L1)                                        (through L1)
                                                     +-------------------+
  +-------------+  HS   +---------------------+  SQ  | D+1 words per row,|
  | V_k, all    |------>| 1. Broadcast: every |<-----| same every sweep, |
  | states      |       |    PE stores V_k    |      | so cached after   |
  +-------------+       |    in SPM           |      | the first sweep   |
        ^               |                     |      +-------------------+
        |               | 2. Rows: gather,    |
        |   SQ write    |    MAC, write V_k+1 |
        +---------------|    per row, track   |
                        |    local Delta      |
                        |                     |
                        | 3. Reduce: MAX      |--> TAIL --> AC compares
                        |    along the chain  |            Delta < theta
                        +---------------------+
```

**Data layout.**

- Host pads the state count to `S_pad = N_PE * S_P`, with `S_P` even. PE `p` owns states
  `[p*S_P, (p+1)*S_P)`.
- All rows have `D` entries, the largest out-degree, padded with `w = 0`, `col = 0`.
- PE `p`'s row stream starts at `ARG0 + p * ARG6`. The stride `ARG6` is at least the stream size,
  and in lines it must be 1 modulo `N_BANK` (Section 8.3).
- ARG3 holds `V_0` for all `S_pad` states, in state order, at the task's element size. PEs update it
  in place, so it holds the result at the end.
- Padded states need `R = 0`, `s` = own index, all `w = 0`. They stay 0, so they cannot pollute
  `Delta`. A row with `s` pointing elsewhere would.
- Terminal states use the same form: `R = 0` and `w = 0`.
- `gamma` is folded into `w` by the host.

Row stream, read through L1. It stays cached across sweeps when it fits:

| Format | Words per row | Word 0 | Word 1 | Remaining words |
|---|---|---|---|---|
| F16x2, I16x2 | `D + 1` | `{R, s}` | `{w, col}` | `{w, col}` |
| I32 | `D + 2` | `R`, 32-bit | `{0, s}` | `{w, col}` |

The first gather word reads `V_k(s)` at no extra cost, because `V_k` is already in SPM. Nothing in
the stream changes between sweeps. In I32, weights are Q1.15 and `V`, `R` are Q16.16, with
`QSHIFT = 15`. In I16x2, `V`, `R` are Q7.8 with Q1.15 weights.

**Compute block, one row (F16x2):**

```
B0           CU0: ACC <- COPY(SGW)                ; ACCR = R(s)
             CU1: r3  <- COPY(SGV)                ; V_k(s), same pop
B1 LOOP      CU0: ACC <- ADD(MUL(SGW,SGV), ACC)   ; D times
B2           CU0: r4  <- SUB(COPY(ACC0), COPY(r3))
             CU1: SQ  <- COPY(ACC0)               ; V_k+1(s), PACK16 write
B3 END       CU0: r5  <- MAX(ABS(r4), COPY(r5))   ; running Delta
```

`CSET` runs this with `BLKCNT = S_P` and `REPCNT = D`, so no control instruction runs per row.

The I32 block adds one bundle at the front: `ACC <- COPY(SQ)` pops the 32-bit `R`, and B0 then only
does `r3 <- COPY(SGV)`, consuming the `{0, s}` word. I16x2 matches F16x2, with integer operations.

Summation order is normative: `ACCR` starts at `R(s)`, then adds products in entry order. FP16
addition is not associative, so this order is what makes results bit-exact and independent of
`N_PE`, `N_CTX`, and scheduling.

**Reduce block:**

```
B0 END       CU0: SOUT <- MAX(COPY(SIN), COPY(r5))
```

**PE program, one sweep:**

```
REP words:  MV SPM[a1++], LINK, fwd        ; receive V_k, forward it
clear r5                                   ; running Delta starts at 0 each sweep
arm SQ read (row stream), arm SQ write (V region, PACK16)
CSET row block;  CWAIT
CSET reduce block;  CWAIT
HALT
```

**AC flow:**

```
pass parameters to PEs (Section 7.6)
k = 0
loop:
    PESTART sweep
    TS  discard-only (a9 = 0, a10 = S_pad / values-per-word)
    HS  V, S_pad / values-per-word words
    MV HEAD <- 0
    MV a_d <- TAIL                                      ; Delta
    PEWAIT
    k = k + 1
    if ACSR flags AND 3 != 0:  code = NONFINITE, exit   ; NV or OF
    if a_d < theta:            code = OK, exit
    if k == K_MAX:             code = NOT_CONVERGED, exit
    YIELD                                               <-- context switch point
RESULT0 <- k;  RESULT1 <- a_d;  RESULT_CODE <- code;  HALT
```

- **Comparing `Delta` on the AC needs no FP hardware.** For non-negative FP16 values, IEEE bit
  patterns order the same as the numbers, so an integer compare is correct. [Certain]
- **V updates in place.** By the time V' is written, every PE already holds V in SPM. Stores hit the
  lines the broadcast allocated, so the next broadcast also hits.
- **`MV HEAD <- 0`** seeds the reduction at PE0.
- **PEWAIT** includes SQ store acceptance, so the next broadcast cannot read stale V.

**Arguments and limits.**

| Item | Value |
|---|---|
| ARG0 | Row stream image address |
| ARG1 | `S_P` |
| ARG2 | `D` |
| ARG3 | `V_0` address, updated in place |
| ARG4 | `theta`, in the task's format, as bits |
| ARG5 | `K_MAX`, at least 1 |
| ARG6 | Row stream stride between PEs, bytes |
| RESULT0 | Sweeps executed |
| RESULT1 | Final `Delta` bits |
| Max `S_pad`, F16x2 or I16x2, default window | 1024 |
| Max `S_pad`, F16x2 or I16x2, exclusive mode | 2048 |
| Max `S_pad`, I32 | 512, or 1024 exclusive |
| Working set | Row streams plus V; sweeps after the first hit in L1 if it fits |

**Host obligations.**

- Pick `theta = eps * (1 - gamma) / gamma` for target error `eps` (Section 2.3).
- Keep `theta` above the format's floor, or rely on `K_MAX`. In FP16, `Delta` moves in steps of one
  unit in the last place of `V`.
- Scale rewards so `R_max / (1 - gamma) < 2^15` in FP16 (Section 4.6).

### 11.7 Software extensions, no new hardware

- **Nussinov beyond the row-store limit.** Block the `k` range: hold one block of row data in SPM,
  stream the matching column block, and keep per-column partial maxima in memory. The in-strip wave only
  needs the final block.
- **Larger MDPs.** Tile columns of `V` so one tile fits SPM, with partial sums in SPM, and use
  CSR-style row visits driven by the control engine. Expect about 8 extra cycles per row visit.
  V is rebroadcast once per row tile.

---

## 12. Performance

Numbers in Sections 12.1 to 12.3 are from models, not RTL, and 12.1 and 12.2 assume L1 hits unless
stated. Section 12.5 gives what the RTL measures.

### 12.1 Nussinov

Modelled at `LINK_DEPTH = 20`, `T_TAIL = 16`, 256 cycles between strips. Peak is 4 MACs per PE per
cycle. [Certain] as model output; `T_TAIL` itself is an estimate.

| n | N_PE | Cycles | MACs per cycle | Utilization |
|---|---|---|---|---|
| 64 | 16 | 4464 | 9.8 of 64 | 15.3% |
| 128 | 16 | 16288 | 21.5 of 64 | 33.5% |
| 256 | 16 | 78400 | 35.7 of 64 | 55.7% |
| 510 | 16 | 466272 | 47.4 of 64 | 74.1% |
| 1022 | 16 | 3230400 | 55.1 of 64 | 86.1% |
| 510 | 4 | 1723904 | 12.8 of 16 | 80.2% |
| 510 | 8 | 884288 | 25.0 of 32 | 78.1% |
| 510 | 32 | 260848 | 84.8 of 128 | 66.2% |
| 510 | 64 | 165304 | 133.7 of 256 | 52.2% |

**Link depth is a hard sizing rule.** At n = 512, N_PE = 16, tail 16:

| `LINK_DEPTH` | 2 | 4 | 8 | 12 | 14 | 16 | 18 | 20+ |
|---|---|---|---|---|---|---|---|---|
| Utilization | 25.7% | 30.4% | 41.9% | 55.0% | 61.7% | 68.3% | 74.2% | 74.2% |

- When a PE pauses for `T_TAIL` cycles, its input FIFO must absorb the stream. If it cannot, the
  stall reaches upstream, and pauses at different PEs add up along the chain.
- The knee is at `T_TAIL + 2`. Below it, each missing word costs about 3%. Above it, nothing changes.
- 20 gives a margin of 2 over the estimate. If RTL shows a longer tail, raise `LINK_DEPTH` with it.

Per-column floor: a column costs at least `A_j + N_PE + T_TAIL + 2` cycles on the last PE. That
fixed part is why short sequences have low utilization.

**Through the cache.** With the L1 model in the loop, the tables above still hold, provided prefetch
looks far enough ahead. At n = 510, N_PE = 16, HS queue 8:

| `HS_PF_LINES` at L2 latency 200 | 0 | 4 | 8 | 16 | 32 |
|---|---|---|---|---|---|
| Utilization | 30.2% | 46.8% | 66.9% | 74.1% | 74.1% |

| L2 latency, `HS_PF_LINES` = 32 | 100 | 200 | 400 | 800 |
|---|---|---|---|---|
| Utilization | 74.1% | 74.1% | 74.1% | 58.4% |

| `HS_QUEUE` at L2 latency 200, 16 lines | 1 | 2 | 4 | 8 |
|---|---|---|---|---|
| Utilization | 40.9% | 65.2% | 74.1% | 74.1% |

- Without prefetch, utilization falls to 30%, so prefetch is required, not an optimization.
- Each line of lookahead buys 16 words, and the stream averages about 0.7 words per cycle, so the
  rule is `HS_PF_LINES >= L2 latency * 0.7 / 16`.
- The real L2 latency is unknown (D3). The defaults hold full speed up to 400 cycles.

L2 read traffic is 0.55 bytes per cycle at n = 510, because the 261 KB table nearly fits L1 and is
reused across strips. Without reuse it would be 2.7. At n = 1022 the table does not fit, and it is
3.1. Writes add 0.6. All are well under the 16 bytes per cycle port. [Certain as model output]

`T_TAIL = 16` is a budget. The schedule in Section 11.5 predicts 13, so these tables are conservative
if RTL meets that schedule. [Likely]

### 12.2 Policy Evaluation

Cycles per sweep, where `VPW` is values per word (2 for 16-bit formats, 1 for I32):

```
T_sweep = S_pad / VPW  +  S_P * (D + 5)  +  3 * N_PE  +  32
```

Add 1 to `D + 5` for I32. The first term is the V broadcast. The third is the reduction, at about 3
cycles per hop. The last is AC overhead. [Likely]

| Format | States | D | Cycles per sweep | Nonzeros per cycle (peak 16) |
|---|---|---|---|---|
| F16x2 | 256 | 4 | 352 | 2.9 |
| F16x2 | 1024 | 4 | 1168 | 3.5 |
| F16x2 | 1024 | 8 | 1424 | 5.8 |
| F16x2, exclusive | 2048 | 8 | 2768 | 5.9 |
| I32 | 512 | 4 | 912 | 2.2 |
| I32, exclusive | 1024 | 8 | 2000 | 4.1 |

This kernel uses a small fraction of peak, for two reasons: the broadcast is limited to one word per
cycle, and each row pays about 5 cycles beyond its `D` MACs. Expect a modest win over a CPU core,
not an order of magnitude. [Likely] Section 16 lists hardware that would improve this.

**Bank conflicts.** PEs no longer own banks, so stream placement matters. Row phase only, all hits,
S_P = 64, cycles relative to the ideal `S_P * (D + 5)`:

| Layout | `SQ_DEPTH` | D = 4 | D = 8 |
|---|---|---|---|
| Aligned, stride in lines 0 modulo `N_BANK` | 16 | 2.14 | 2.65 |
| Staggered, stride in lines 1 modulo `N_BANK` | 8 | 1.01 | 1.16 |
| Staggered, stride in lines 1 modulo `N_BANK` | 16 | 1.01 | 1.01 |
| Aligned, with XOR bank hash in hardware | 16 | 1.12 | 1.15 |

Aligned streams march through the same bank in step. Staggering is free and beats a hardware hash,
so it is the reference layout, and no hash is specified. The two staggered rows at D = 8 are why
`SQ_DEPTH` is 16.

### 12.3 Benefit of multithreading

Two tasks alternate compute `C` and exposed miss wait `M` per phase, with switch cost `s`:

```
Utilization, 1 context:   C / (C + M)
Utilization, 2 contexts:  2C / max(2(C + s), C + M)
```

Example: `C = 1000`, `M = 1500`, `s = 12` gives 40.0% with one context and 80.0% with two. [Certain as
arithmetic]

Be realistic about when this helps. [Likely]

- **Helps:** task starts on a cold cache, irregular access prefetch cannot see, memory-bound kernels
  such as POA, and short tasks where image loading matters.
- **Does not help:** Nussinov at moderate `n`, because prefetch already hides its misses.
- **Cannot help when the shared AXI port is the limit.** Multithreading hides latency, not bandwidth.

**Contexts share L1, so they can hurt each other.** Policy Evaluation (38 KB working set) sharing with
streaming Nussinov at n = 510, steady state:

| Fill masks | Nussinov lines between sweeps | Policy hit rate | Nussinov hit rate |
|---|---|---|---|
| Shared | 1000 | 100% | 78% |
| Shared | 8000 | 62% | 90% |
| Shared | 30000 | 12% | 96% |
| Policy 1 way, Nussinov 3 ways | 30000 | 100% | 67% |
| Policy 2 ways, Nussinov 2 ways | 30000 | 100% | 38% |

One reserved way protects the small working set, and Nussinov can afford the loss because it has
bandwidth to spare. WAYMASK leaves this choice to the host.

Measuring all of this is part of the evaluation (Section 14.4).

### 12.4 Area

Scaled from GenDP's 28 nm figures. [Guessing]

| Item | Basis | 64 PEs, default | 16 PEs |
|---|---|---|---|
| SRAM | GenDP: 2.845 mm2 per 820 KB | 1000 KB, 3.5 mm2 | 472 KB, 1.6 mm2 |
| PE logic | GenDP 0.035 mm2 per PE, times about 1.8 for banking and FP16 | 4.0 mm2 | 1.0 mm2 |
| AC, L1 control, CSR, loader | Small relative to the above; the L1 crossbar grows with `N_BANK` | 0.2 mm2 or more | 0.2 mm2 |
| **Total** | | **About 8 mm2** | **About 3 mm2** |

GenDP is 5.4 mm2. The first synthesis measured 15.4 mm2 at 16 PEs, because the physical kit had no
placeable SRAM macros then and every memory became flops. [Certain] Since 2026-12-02 every memory is
an ARM macro: 724 at 64 PEs, 8.19 Mbit in 4.05 mm2 (`docs/rtl/gmt_sram_1rw.md`). See
`spec/optimization.md`.

### 12.5 Measured on RTL

Measured with `sw/eval.py` at `N_PE = 16` unless stated, on RTL cycle counts. Tables are in
`docs/evaluation.md`. All [Certain] as measurements. Results stayed golden-exact in every run.

**Nussinov** matches the model: 465562 cycles and 74.2% at n = 510, against 466272 and 74.1%.

| Item | Model | RTL |
|---|---|---|
| `HS_PF_LINES` 8, L2 latency 200 | 66.9% | 66.1% |
| `HS_PF_LINES` 16 and up | 74.1% | 74.2% |
| L2 latency 400 | 74.1% | 70.2% |
| L2 latency 800 | 58.4% | 46.1% |
| `T_TAIL`, 8 and 16 PEs | 16 budget | 12.5, 14.0 |
| `LINK_DEPTH` 12 | About 55% | 74.1% |

- The defaults hold full speed to L2 latency 200, and lose 5% at 400.
- `T_TAIL` is inside its budget, so `LINK_DEPTH = 20` is safe. The RTL shows no knee down to 12, so it
  may be oversized. The model's stall behavior is more pessimistic than the RTL's.
- At `N_PE = 4`, one bank gives 64 KB of L1 and 8 MSHRs against a 261 KB table, and large Nussinov is
  L2-bound: 23.1% at n = 510 and L2 latency 200.

**Policy Evaluation** runs slower than the 12.2 formula, by 1.24x to 1.54x in steady state:

| Format | States | D | Cycles per sweep | Model |
|---|---|---|---|---|
| F16x2 | 256 | 4 | 437 | 352 |
| F16x2 | 1024 | 4 | 1583 | 1168 |
| F16x2 | 1024 | 8 | 1850 | 1424 |
| I32 | 512 | 4 | 1401 | 912 |

**Multithreading.** Across three task mixes and L2 latencies from 50 to 800, two contexts finish
1.00x to 1.06x sooner than one. Prefetch already hides most misses, as Section 12.3 expects, so the
gain is small. At 16 PEs two contexts are never slower; at 64 PEs a mix of all seven kernels was
1% slower (`spec/pe64-ctx2-evaluation.md`).

**Area.** Yosys maps `N_PE = 4` to about 1.28 million generic cells, without the 49 SRAMs. The PE array
is 76.5%, and L1 13.9%, of which the WCB is most. In a PE, the register file is 35.4%, the control
engine 20.9%, and the two compute units 20.5%. This is a relative breakdown, not a Section 12.4 estimate.

---

## 13. RTL and physical design

### 13.1 Hierarchy

```
gmt_top
  gmt_csr            AXI4-Lite slave, CSRs, task queue
  gmt_sched          Context state machines, triggers, switch protocol
  gmt_loader         Descriptor fetch, image load, status writeback
  gmt_axi_m          AXI4 master, ID and burst management
    gmt_skid           Registered elastic slice, one per AXI channel
  gmt_l1             Crossbar, banks, and write path
    gmt_l1_bank        Tags, data, pseudo-LRU, MSHRs
    gmt_l1_wcb         Write-combining buffer, pending-write lookup
  gmt_ac             Array controller (uses gmt_ctrl_core)
  gmt_hs_ts          Head and tail stream engines, HS prefetch
  gmt_loop_fifo      Windowed loop FIFO
  gmt_pe_array       Chain, head and tail routing, barrier tree
    gmt_pe (x N_PE)
      gmt_ctrl_core  Control bundle fetch, decode, ARF
      gmt_comp_ctrl  Compute fetch, loop counters, interlock
        gmt_slot_dec   Compute slot decode and legality
        gmt_spm_map    Flat SPM address to window, bank, offset
      gmt_rf         Banked register file
      gmt_spm        2 banks, windowing, lane writes
      gmt_lut        2 copies
      gmt_link_fifo  Per-context elastic FIFO
      gmt_sq         Side-port queues, SQ prefetch
      gmt_gather     Gather unit
      gmt_cu (x 2)
        gmt_alu (x 3)
        gmt_mul
        gmt_f16_add, gmt_f16_mul
gmt_pkg              Parameters, enums, packed structs
gmt_sram_1rw         Single-port SRAM wrapper, the only memory primitive
```

### 13.2 Coding rules

- SystemVerilog, IEEE 1800-2017, synthesizable subset.
- Use `logic`, `always_ff`, `always_comb`, and `unique case`. No latches.
- One module per file, named after the module. All types in `gmt_pkg`.
- Avoid SV `interface` constructs and classes in RTL. Use packed structs in ports, because Yosys
  support for interfaces is limited.
- Synchronous active-low reset. Every control register has a defined reset value. Data registers
  that are written before they are read, and flop arrays used as memories, need none: a reset there
  costs a gate per bit and buys nothing. A regression run starts all such state at random values, and
  results must not change.
- No `initial` blocks, no delays, and no vendor primitives in RTL.
- All FIFOs, arbiters, and SRAM wrappers are written in this repo. No third-party IP is required.
- Every state banked per Section 9.2 is indexed by a context ID signal, not duplicated by hand.

### 13.3 Tools

Available on the development machine [Certain]: Verilator 5.052, Icarus Verilog 13.0, Yosys 0.70,
Python 3.11 with NumPy. Not available: cocotb, commercial simulators, Vivado.

| Purpose | Tool |
|---|---|
| Lint | `verilator --lint-only -Wall`, zero warnings |
| Main simulation | Verilator with SystemVerilog or C++ testbench |
| Cross-check | Icarus Verilog on leaf modules, for 4-state X detection |
| Synthesis check | Yosys `read_verilog -sv; synth`, to generic gates, SRAMs as black boxes |

### 13.4 Software deliverables

The RTL is not usable without these:

- `gmt_asm.py`: assembler for control and compute code, and image packer.
- `gmt_iss.py`: instruction-set simulator, sequential semantics, flags rule violations.
- Golden models: Nussinov, Policy Evaluation, and the four GenDP kernels. `spec/models/` has the
  first two as a starting point; `spec_iss.py` there is also a seed for the ISS.
- Reference programs: one image per kernel and format in Section 4.5.

### 13.5 Physical design closure

RTL must close physically. Tools, libraries, constraints, and the clock target belong to the separate
physical design setup, not to this spec. This section is what RTL owes that setup.

**Done means:** zero setup and hold violations post-route at that setup's sign-off corners and clock
target, and the Section 14.2 conformance vectors passing on the post-route netlist.

| Rule | Why |
|---|---|
| All top-level inputs and outputs are registered | Keeps boundary timing independent of the chip |
| `freeze`, `cur_ctx`, `pipe_empty`, barrier, and FP flags are registered trees of up to 2 stages | They span the array. `SWITCH_LAT` already includes this |
| Reset is synchronous and distributed through a registered tree | Same reason |
| Links, the loop path, and the L1 crossbar may gain register stages without any functional change | They are elastic, so long wires can be pipelined after floorplanning |
| Compute pipeline depth is not architectural | Interlocks give sequential semantics, so stages may be added |
| One clock. No latches and no clock gating in RTL | Keeps closure in the physical setup's hands |
| All PE instances are identical, with PE index as an input | One PE can be closed and replicated |
| All memories go through `gmt_sram_1rw` | The setup maps wrappers onto its own memories |

If closure needs more stages, `T_TAIL`, `LINK_DEPTH`, `SWITCH_LAT`, and the L1 hit latency may rise.
These are parameters and contracts, not ISA. Update them and rerun the Section 12 models.

**Likely critical paths.** [Likely]

- **ACCR loop.** ALU C feeding itself in one cycle is the one path pipelining cannot fix without
  changing throughput, and FP16 add is its worst case. If it cannot close, ACC may take 2 cycles
  behind an interlock. Results stay the same, and the FP16 MAC rate halves.
- **Register file read.** Select the active context's bank first, then read. Banking behind the read
  ports would double the read multiplexers.
- **I32 multiply.** It may span two stages, with an interlock for a dependent bundle.

Logical memories at default parameters (64 PEs, 16 L1 banks of 16 KB). The setup may split or
merge these inside wrappers.

| Memory | Words x bits | Instances | Notes |
|---|---|---|---|
| L1 data | 256 x 128 | 64 | One per way per bank |
| L1 tags | 64 x 64 | 16 | One per bank; 4 ways of 16 bits |
| SPM | 512 x 32 | 128 | 2 per PE |
| PE control code | 256 x 64 | 128 | 1 per context per PE |
| PE compute code | 32 x 128 | 128 | 1 per context per PE |
| LUT | 256 x 16 | 256 | 2 copies per context per PE |
| AC code | 512 x 64 | 2 | 1 per context |
| Loop FIFO | 6144 x 32 | 1 | Read and write in one cycle needs 2 ports, or 2 banks |

---

## 14. Verification

### 14.1 Layers

| Layer | Oracle | Check |
|---|---|---|
| Leaf modules | Directed and random tests | FIFOs, ALUs per format, FP16 flags against exact arithmetic. Arbiters are inline, and covered by the L1 and system tests |
| FP16 units | NumPy `float16` | Random 1e8 pairs plus all special-value pairs; MUL and ADD bit-exact |
| L1 cache | Shadow memory | Random loads, stores, prefetches, invalidates, and AXI delays; no stale read |
| ISS vs golden | Python golden models | Each reference program, before RTL exists |
| RTL vs ISS | ISS trace | A hash of compute results at each block end, plus CSET snapshots, HS and TS enqueues, memory, and flags. Reference programs and random programs |
| Kernel | Golden models | Bit-exact outputs |
| System | Scheduling invariance | Section 14.3 |

The ISS must flag: an uninitialized SPM read that reaches a result, a control/compute race per
Section 6.6, and one-pop-per-bundle violations.

A result hash stands in for the register file at a block end, because Section 6.6 lets the control
engine change registers a block does not use, so the register file is not defined at that moment.

### 14.2 Conformance vectors

Nussinov, pair scores A-U, G-C, G-U = 1. [Certain] from the golden model.

| Sequence | L | N(0, n-1) |
|---|---|---|
| `A` | 0 | 0 |
| `AAAA` | 0 | 0 |
| `ACGU` | 0 | 2 |
| `GGGAAAUCC` | 0 | 3 |
| `GGGAAAUCC` | 3 | 3 |
| `GCAUCUAUGC` | 0 | 4 |
| `GCAUCUAUGC` | 3 | 3 |
| `GGGGAAAACCCC` | 3 | 4 |
| `CAGAUUUUCAUAUUAUGCAGAAAAUCUACUUCGCCUGAUACGAGUCGGUUAUCUUCGGAUACUG` | 3 | 24 |

Compare the whole table, not only the corner cell.

Policy Evaluation, 4 x 4 gridworld from [5, Example 4.1]: equiprobable policy, reward -1, gamma 1,
terminal corners, theta = 1e-3. Exact values from [5] are:

```
  0  -14  -20  -22
-14  -18  -20  -20
-20  -20  -18  -14
-22  -20  -14    0
```

| Format | Sweeps | Result, top row |
|---|---|---|
| F16x2, spec order (Section 11.6) | 101 | 0, -13.945, -19.906, -21.875 |
| I32, Q16.16 | 131 | 0, -13.989, -19.984, -21.982 |

These gridworld numbers come from a NumPy model. FP16 output must match the golden model bit for
bit; the table is a sanity check.

### 14.3 Multithreading tests

The key property: **a task's output and status are independent of scheduling.**

- Run each kernel alone. Save output bits.
- Run all pairs of kernels together with: random `QUANTUM` down to 1 cycle, random `SW_THRESH`,
  random AXI latency, and random arbiter stalls.
- Every output must match the solo run bit for bit.
- Force a switch at every bundle boundary of a short program, one run per boundary. QUANTUM counts
  from a task's first issue, so sweeping `QUANTUM` from 1 to the program's length does this.
- Faulting one context must leave the other's output unchanged.
- With `QUANTUM = 1` and a thrashing competitor, every task must still finish.

### 14.4 Assertions and measurements

Required SVA or equivalent checks:

| Assertion | Meaning |
|---|---|
| Link FIFO never overflows or underflows | Credits are correct |
| Nothing issues while `freeze` is high | Freeze is effective |
| `cur_ctx` flips only with pipelines empty | Switch protocol |
| Switch completes within `SWITCH_LAT` | Latency contract |
| One context RUNNING at most | Exclusive ownership |
| Loader never writes the running context's banks | Port safety |
| AXI bursts never cross 4 KB | Protocol |
| A read miss never issues to a line with a pending write | Rule O1 |
| A no-install fill never sets a valid bit | Rule O2 |
| A read never joins a no-install fill | Rule O3 |
| `DM[ctx]` returns to 0 at DONE | Miss accounting |
| No access outside windows without WINDOW fault | Isolation |

Measurements for the evaluation:

- Utilization per kernel, against Section 12.
- Actual `T_TAIL`, against the 16-cycle estimate, and whether `LINK_DEPTH` needs to change.
- L1 hit rate and L2 traffic per kernel, against Section 12.
- Prefetch lookahead needed at the chip's real L2 latency.
- Throughput with `N_CTX = 1` versus 2 on mixed workloads, sweeping L2 latency.
- Yosys cell counts per module, as a relative area breakdown.

---

## 15. Milestones

Ordered so that each step can be tested on its own. Each depends on the one before.

| # | Milestone | Done when |
|---|---|---|
| M0 | Assembler, ISS, golden models | BSW, Nussinov, Policy Evaluation run on ISS and match golden |
| M1 | CU, RF, SPM, one PE | Single-PE tests pass; FP16 matches NumPy |
| M2 | Array, links, HS, TS, AC, one context | BSW runs on RTL, against an always-hit memory model |
| M3 | Nussinov on RTL | All vectors pass in I16x2, I32, F16x2 |
| M4 | Policy Evaluation on RTL | Gridworld and random MDPs match golden bit for bit |
| M5 | L1 cache, prefetch, AXI, loader, CSR, task queue | L1 ordering tests pass; a host-style test submits tasks through CSRs |
| M6 | Multithreading | Section 14.3 passes |
| M7 | POA, Chain, PairHMM | Each matches golden |
| M8 | Evaluation | Section 14.4 measurements reported |
| M9 | Physical design closure | Section 13.5 criteria met |

If time runs short, M7 is the place to cut. The project's new content is in M3 to M6. Closure can
start at M1 on single blocks, because the PE is identical everywhere.

Status: M0 to M8 are done. M9 needs a physical design setup, which does not exist yet (Section 13.5).

---

## 16. Open decisions and risks

### 16.1 Decisions needing confirmation

| ID | Decision taken | Alternative | Why this default |
|---|---|---|---|
| D2 | `N_PE = 64`, `N_CTX = 2` | 16 PEs, or one 4-PE GenDP array | "One array" is ambiguous on size. Over 16 PEs, 64 gain 2.9x to 3.8x on Nussinov, BSW, PairHMM, and POA, but 1.1x to 1.2x on Policy, for 2x to 4x the area (`spec/pe64-evaluation.md`). The regression runs at 4 and 16 PEs for speed; it is only a parameter |
| D3 | AXI4 as the L2 interface, latency up to 400 cycles | Whatever the target chip uses | No chip was named. Latency sets prefetch depth |
| D5 | Six kernels in scope, three required first | Drop POA, Chain, PairHMM from v1 | Section 15 keeps the option open |
| D6 | Nussinov `n <= 1022`, MDP `<= 2048` states | Add Section 11.7 extensions to v1 | Keeps the first version small |
| D7 | L1 is write-through, no write allocate | Write-back | No dirty data means no flush, no write-back path, and simple ordering. Kernel writes are mostly output anyway |

Decided in v0.2:

- **D1: L1 is a hardware-managed cache**, not a scratchpad with DMA. Sections 8 and 9.4 follow from it.
- **D4: Closure is a goal.** Tools, library, and clock target belong to the separate physical design
  setup (Section 13.5).

### 16.2 Risks

| Risk | Impact | Mitigation |
|---|---|---|
| `T_TAIL` exceeds 18 in RTL | About 3% utilization per cycle | Raise `LINK_DEPTH`, it is a parameter |
| Hand-written programs are slow to debug | Schedule | ISS comes first (M0) |
| ACCR loop does not close at the clock target | FP16 MAC rate halves, or a lower clock | Section 13.5 |
| L1 ordering bugs | Stale data that is hard to find | Rules O1 to O3, randomized test, assertions |
| Real L2 latency above 400 cycles | Nussinov utilization falls | Raise `HS_PF_LINES`, `HS_QUEUE` (D3) |
| Contexts thrash shared L1 | Hit rate falls as low as 12% | WAYMASK (Section 12.3) |
| CGMT gain is small on compute-bound kernels | Weaker result | Report it honestly; evaluate on memory-bound mixes |
| Control program size | `CTRL_WORDS` may be wrong | POA, the largest, needs 132 of 256 bundles (Section 11.3) |

### 16.3 Future hardware, out of scope

- Row-end flag in gather entries, removing most per-row overhead in Policy Evaluation.
- A second link for V broadcast, overlapping it with row processing.
- In-place sweeps for faster Policy Evaluation convergence, giving up bit-exact independence from
  `N_PE`.

---

## 17. Validation log

v0.1 was validated on 2026-11-06. v0.2, which made L1 a cache, was validated on 2026-11-07. Each pass
combined a line-by-line review for ambiguity, missing instructions, and logical holes with executable
checks, because a review by the spec's author is weak evidence on its own. The models are in
`spec/models/`, and `spec/models/run_all.sh` reruns them. v0.3 reconciles this document with the RTL.
`run_all.sh` at the top of the repository is the RTL regression.

### 17.1 Checks run

| Check | Method | Result |
|---|---|---|
| Two Nussinov recurrences agree | Bifurcation form vs an independent form, random sequences, L = 0, 1, 3 | 0 of 400 differ |
| Section 11.5 as written, I16x2 | Bundle-level interpreter of the listing, formulas, column store, TS skip, full-table compare | 0 of 400 fail |
| Conformance vectors, Section 14.2 | Same interpreter, `N_PE = 16` | All 9 pass |
| Mapping, I32 with weighted scores | Mapping model, full-table compare | 0 of 300 fail |
| Mapping, F16 with fractional scores | Mapping model, inf and NaN planted in unwritten SPM | 0 of 120 fail |
| Section 11.6 as written, F16x2 | Interpreter with packing, gather lanes, padding | Matches Section 14.2 |
| Result independent of `N_PE` | Same interpreter at 4, 8, 16 PEs | Bit-identical |
| Scheduler liveness, Section 9.4 | Exhaustive reachability, 52 program mixes, 2 and 3 contexts | 0 can deadlock, 93752 states |
| Starvation under eviction | Fair-cycle search, endless competitor that can evict | None |
| Same, 3 negative controls | Each Section 9.4 rule removed | Each fails: 51 of 52 deadlock, or starvation found |
| L1 ordering, Section 8.5 | Randomized, shadow memory, unordered AXI, prefetch, invalidate | 0 stale in 57106 loads |
| Same, 3 negative controls | Each of O1, O2, O3 removed | Each gives stale reads: 86413, 163, 37 |
| Elastic chain throughput | Cycle-level C model | Section 12.1 |
| Cache, prefetch, L2 latency | Cycle-level C model with tags and LRU | Section 12.1 |
| Bank conflicts, interference | Cycle model and trace-driven LRU | Sections 12.2, 12.3 |
| FP16 and fixed-point precision | NumPy model vs exact linear solve | Section 4.6 |
| Bit fields | Script: each format covers its width, no overlaps | 128, 59, 32, 32, 32 bits all exact |
| Encodings | Script: opcodes unique, operands cover 0-63 | Pass |
| Layouts | Script: descriptor, image, status offsets contiguous | Pass |
| Cross-references | Script: all Section and Figure references resolve | Pass |
| Mermaid | Mermaid 10.9.1 parser, with a broken diagram as negative control | 3 of 3 parse |
| ASCII only | Script | Pass |
| RTL regression, v0.3 | `run_all.sh`: lint, leaf tests, all kernels at 4 and 16 PEs, RTL vs ISS, Section 14.3, parameters | All pass |
| Random programs vs ISS, v0.3 | `sw/test_random.py`, results, memory, flags | 0 of 5100 differ |

### 17.2 Findings and fixes

| # | Found by | Problem | Fix |
|---|---|---|---|
| 1 | Model | Row pointer wrong when a column has no memory words; 216 of 400 failed | `q0` rule, Section 11.5 |
| 2 | Cycle model | Link depth below `T_TAIL + 2` collapses throughput: 42% at depth 8 vs 74% | Sizing rule, `LINK_DEPTH = 20` |
| 3 | Cycle count | Row stores after CWAIT made the tail about 19 cycles, over budget | SW0, SW1 write from the block |
| 4 | Liveness model | A context could block on work that needs the array, and never wake | Stall clause, Section 9.4 |
| 5 | Review | TS completion was invisible, so DMA could read staging too early | AFTER_TS flag, Section 8.5 |
| 6 | Review | Whole-chunk prefetch would block the AC and idle the array | Per-column prefetch, Section 11.5 |
| 7 | Review | PEs had no way to receive task arguments | Section 7.6 |
| 8 | Review | AC could not test bits or unpack bytes | AND, SRLI; symbols stored as words |
| 9 | Review | Programs could not know `L1_BASE` | All addresses are window-relative |
| 10 | Review | MV had one register field but could need two | Operand rule, Section 6.3 |
| 11 | Review | SPM read after write broke sequential semantics | Issue condition 6, Section 5.7 |
| 12 | Review | `Delta` register never cleared; padded rows could pollute `Delta` | Clear per sweep; padding rule |
| 13 | Review | `SWITCH_LAT` of 8 ignored LUT and bank stalls in flight | Contract raised to 12 |
| 14 | Review | Save and restore estimate assumed 2 RF moves per cycle | Corrected to 64 cycles |
| 15 | Review | Blocking on `HS` in `HEAD_LOOP` mode would hang | Now ILLEGAL_CTRL |
| 16 | Review | Gather peek could fault on a non-entry word | Fault at issue only |
| 17 | Script | `ADDR_W` allowed 48 bits with 32-bit ARF and descriptors | Fixed at 32 |
| 18 | Review | FP16 table used a different summation order than the normative one | Re-measured |

Findings 4 to 6 concerned the DMA design that v0.2 removed. They are kept as history.

v0.2 findings:

| # | Found by | Problem | Fix |
|---|---|---|---|
| 19 | Liveness model | With a small `QUANTUM`, a context could be selected forever without issuing | Quantum counts from first issue |
| 20 | Ordering model | Reads could get stale data three different ways | Rules O1, O2, O3 |
| 21 | Liveness model | Eviction could starve a context that only installed its fills | Delivery rule, Section 8.4 |
| 22 | Cycle model | Nussinov fell to 30% without prefetch | Stream prefetch is required, Section 8.6 |
| 23 | Review, cycle model | `MV HEAD` per column stopped the AC queueing ahead, so prefetch went blind: 41% at queue depth 1 | HS HDR flag, `HS_QUEUE = 8` |
| 24 | Contention model | Lost private banks: aligned PE streams ran 2.65x slower | Staggered layout, `SQ_DEPTH = 16` |
| 25 | Trace model | Streaming task cut a resident task's hit rate to 12% | WAYMASK |
| 26 | Review | Registered global signals did not fit `SWITCH_LAT` of 12 | Raised to 16 |

v0.3 findings, from building and checking the RTL:

| # | Found by | Problem | Fix |
|---|---|---|---|
| 27 | Random programs | A task could reach DONE with demand reads outstanding, and halting with a TS unfinished hung DRAIN | HALT cancels stream work; DRAIN waits for L1 to go quiet |
| 28 | 32-PE build | A control-engine forward into ARF ignored link credits and overflowed the FIFO | Issue rule 3 applies to it |
| 29 | Directed test | One bad beat in a fill could install a line with stale data, silently for a prefetch | A fill with any bad beat installs nothing |
| 30 | Directed test | PACK16 writes near the window top raised WINDOW, because `WR_LEN` counts values | The check counts words |
| 31 | Review | SOFT_RESET left the CSRs and task queue untouched | It resets them, as Section 10.2 says |
| 32 | Measurement | One store per 3 cycles per bank held Nussinov to 65.5%, since each column stores `N_PE` words | Stores run back to back |
| 33 | Measurement | 8 WCB entries thrashed on Policy Evaluation stores | See finding 36 |
| 34 | Review | HS with count 0 was specified to drop its header, which Section 11.5 needs | Section 7.2 |
| 35 | Review | CFG could not hold `N_BANK = 16` | Field widened to 5 bits |
| 36 | Measurement | Past L2 latency 400 the WCB fell into one-word bursts and stayed there, 12x per sweep | A queued entry takes stores until it is sent |
| 37 | Measurement | Hit, miss, and L2 read counters counted several banks in one cycle as one | They sum over banks |

### 17.3 Instruction coverage

Each kernel's inner work, traced by hand to operations in Sections 5.4 and 6.4.

| Kernel | Needs | Provided by | Runs on ISS and RTL? |
|---|---|---|---|
| BSW | Add, sub, max, score, lanes, ring | ADD, SUB, MAX, MATCH, I16x2, loop FIFO | Yes |
| PairHMM | Log-domain sum, quality tables | MAX, SUB, ABS, ADD, LOGSUM, MATCH | Yes |
| POA | Indirect SPM reads, variable loops, pointer output | MV via ARF, branches, SQ | Yes |
| Chain | Multiply, log, compare, broadcast | MUL, LOG2, CMPGT, AC MV with HEAD and TAIL | Yes |
| Nussinov | Add-max stream, lane reduce, pack | ADD, MAX, ACC, HMAX, PACK, SIN, SP0, SP1, SW0, SW1 | Yes |
| Policy Evaluation | Gather, MAC, abs, max reduce | SGW, SGV, MUL, ACC, ABS, MAX, SQ | Yes |

`sw/coverage.py` measures which operations the programs use. CARRY, BORROW, LSH16, RSH16, ACC1, PEID,
`MV LUT`, `MV LOOP`, PE `MV SQ`, and `half` writes appear in no reference program. `sw/test_random.py`
covers them instead.

Compute programs fit: Nussinov needs 18 of 32 bundles per context, PairHMM 24, Chain 16, POA 14, and
Policy Evaluation 6.

### 17.4 Not validated

- **Closure was not attempted.** There is no library or sign-off setup. Yosys maps to generic gates, so
  Section 13.5's critical-path claims are still inference, and no clock frequency exists.
- **Area figures are estimates** scaled from GenDP. Yosys cell counts give relative size only.
- **L2 latency is an assumption.** No target chip exists. The stated limits are in Sections 12.1, 12.5.
- **The PairHMM, Chain, and POA mappings are this project's**, written from the paper's descriptions.
  Their golden models are independent of the mappings, but no GenDP program text was available to
  compare with, and their cycle counts have no model to compare with.
- **Two references were not read in full:** [4] (abstract only) and [6] (record and summaries only).

### 17.5 Readings of the request

| In `spec/promt.md` | Read as | Note |
|---|---|---|
| "gen-dp", "GEN-db" | GenDP (ISCA 2023) | Spelling differs within the request |
| Steps numbered 1, 3, 4 | Three steps | If a step 2 was intended, it is missing |
| "one PE array" | One unified chain, no separate FP array | Size left as a parameter (D2) |
| "Sram L1 memory" | Scratchpad in v0.1; hardware cache since v0.2 | See D1 |
| "able to access L2 of chip" | AXI4 master port | See D3 |
| "sized inputs" | Element formats throughout, with no wider accumulator | Measured in Section 4.6 |

---

## 18. References

1. Y. Gu et al., "GenDP: A Framework of Dynamic Programming Acceleration for Genome Sequencing
   Analysis," ISCA 2023. https://doi.org/10.1145/3579371.3589060
2. GenDP simulator repository. https://github.com/Yufeng98/GenDP
3. R. Nussinov and A. B. Jacobson, PNAS 77(11), 1980. https://doi.org/10.1073/pnas.77.11.6309
4. A. Jacob, J. Buhler, R. D. Chamberlain, "Accelerating Nussinov RNA secondary structure prediction
   with systolic arrays on FPGAs," ASAP 2008. https://doi.org/10.1109/ASAP.2008.4580177
   Abstract read; full text was not accessible.
5. R. S. Sutton and A. G. Barto, Reinforcement Learning: An Introduction, 2nd edition draft
   (2014-2015), Chapter 4.
6. R. Gabor, S. Weiss, A. Mendelson, "Fairness enforcement in switch on event multithreading," ACM
   TACO 4(3), 2007. https://doi.org/10.1145/1275937.1275939
   Bibliographic record verified; claims in Section 2.4 come from search summaries of this line of
   work, not from reading the full paper.
