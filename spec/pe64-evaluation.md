# GenDP-MT at 64 PEs: RTL Evaluation

Status: measured on RTL, 2026-11-15 | Companion to `optimization.md` Section 6

**Defaults changed 2026-11-18.** The Section 6 configuration is now the RTL default at 64 PEs
(`L1_BANK_BYTES` 16384, `WCB_ENTRIES` 128). "Default" in Sections 2 to 5 means the old defaults; to
rebuild them, add `-DGMT_L1_BANK_BYTES=65536 -DGMT_WCB_ENTRIES=32`. The Section 9 command now
reproduces the "proposed" column of Section 6.

**Summary.** At `N_PE = 64` the default write-combining buffer (WCB) is too small: POA runs 4x
slower than at 16 PEs on the same input, and 128 WCB entries make it 3.7x faster instead. The L1 can
shrink from 1 MB to 256 KB with no measured loss on any kernel. With both changes, Nussinov, BSW,
PairHMM, and POA gain 2.9x to 3.8x in throughput for 4x the PEs; Policy Evaluation gains 1.1x to 1.2x,
and Chain does 4x more work per anchor because its mapping widens with `N_PE`.

Tags follow `spec.md`: [Certain] means measured or read, [Likely] means strong inference, [Guessing]
means an estimate. Every number in a table is an RTL cycle count. [Certain] "Spec N.N" means a
section of `spec.md`.

---

## 1. Setup

| Item | Value |
|---|---|
| RTL | Working tree of 2026-11-15, including the `win_ok` fix |
| Simulator | Verilator 5.052, assertions on |
| Configuration | `N_PE = 64`, `N_CTX = 2`, other parameters default unless a table says otherwise |
| L2 latency | 200 cycles, except the `T_TAIL` and `LINK_DEPTH` runs at 1 |
| Workloads | `sw/eval.py` task builders; 16-PE numbers are from `docs/evaluation.md` |
| Correctness | Every run finished with a good status; Nussinov and Policy results stayed golden-exact |

Problem sizes in the per-kernel runs. Fixed means the same input at 16 and 64 PEs.

| Kernel | Size | At 64 PEs |
|---|---|---|
| Nussinov | n = 256 | Fixed |
| Policy F16, I32 | 1024 states D = 8; 512 states D = 4; 8 sweeps | Fixed |
| BSW, PairHMM | Reference length `4 * N_PE`, query 256 | 4x the work |
| Chain | 1000 anchors, lookback `N = 4 * N_PE` | 4x the work: lookback 256 instead of 64 |
| POA | 300 nodes, sequence length `4 * N_PE` | 4x the work |

## 2. Per kernel

Default parameters at 64 PEs (1 MB L1, 32 WCB entries), against 16 PEs. Throughput is work per cycle
relative to 16 PEs, using compute bundles as work.

| Kernel | Cycles, 16 PEs | Cycles, 64 PEs | Array idle, 64 | Bundles per PE per cycle, 16 to 64 | Throughput gain |
|---|---|---|---|---|---|
| Nussinov | 82532 | 40963 | 2.3% | 0.642 to 0.463 | 2.88x |
| Policy F16 | 22813 | 18526 | 13.5% | 0.247 to 0.076 | 1.24x |
| Policy I32 | 14331 | 13153 | 15.3% | 0.143 to 0.040 | 1.10x |
| BSW | 15684 | 18590 | 5.4% | 0.522 to 0.441 | 3.37x |
| PairHMM | 29372 | 33279 | 3.7% | 0.630 to 0.554 | 3.52x |
| Chain | 305994 | 497910 | 8.8% | 0.199 to 0.123 | 2.46x, but see Section 5 |
| POA | 107256 | 1715322 | 51.0% | 0.157 to 0.010 | 0.25x |

- Nussinov at n = 256 issues 1.43x the bundles at 64 PEs. A strip is `2 * N_PE` rows and works its
  full height on every column, so the part below the diagonal grows with strip height. [Likely]
  Same-input speedup is 2.01x.
- POA's collapse is the WCB, not the array (Section 5).
- L1 hit rates fall at 64 PEs (Nussinov 86.7% to 44.5%) because fewer, taller strips reuse each
  line fewer times. The misses are compulsory, so capacity does not help (Section 4).

## 3. Nussinov, `T_TAIL`, and `LINK_DEPTH`

Nussinov n = 510:

| N_PE | L2 latency | Cycles | Utilization | Model (spec 12.1) | L1 hit rate | L2 read B/cycle |
|---|---|---|---|---|---|---|
| 16 | 200 | 465562 | 74.2% | 74.1% | 96.2% | 0.56 |
| 64 | 200 | 171008 | 50.5% | 52.2% | 67.7% | 0.99 |

Same-input speedup is 2.72x. The model holds within 2 points.

Per-column tail, solved from the spec 12.1 floor `A_j + N_PE + T_TAIL + 2`, at L2 latency 1:

| N_PE | 4 | 8 | 16 | 32 | 64 |
|---|---|---|---|---|---|
| `T_TAIL` measured | 20.8 | 12.5 | 14.0 | 14.9 | 19.6 |
| Utilization | 76.1% | 80.4% | 75.4% | 67.4% | 51.8% |

The 4-PE value includes L1 thrashing, as `docs/evaluation.md` notes. At 64 PEs `T_TAIL` exceeds the
16-cycle budget, and the spec 12.1 knee rule predicts `LINK_DEPTH` 20 is short by 2. It is not:

| `LINK_DEPTH` at 64 PEs | 20 | 24 | 28 |
|---|---|---|---|
| Cycles | 166871 | 166839 | 166822 |
| Utilization | 51.8% | 51.8% | 51.8% |

`LINK_DEPTH = 20` stays. [Certain] for this workload.

## 4. L1 capacity

`N_BANK = N_PE / 4` keeps one 64 KB bank per PE group, so L1 is 1 MB at 64 PEs. The bank size was
swept with `GMT_L1_BANK_BYTES`, keeping all 16 banks.

| L1 total | Bank | All seven kernels | Nussinov n = 510, cycles |
|---|---|---|---|
| 1 MB | 64 KB | Baseline | 171008 |
| 512 KB | 32 KB | Identical cycle counts | 171008 |
| 256 KB | 16 KB | Identical cycle counts | 171029 |

- Every kernel table entry, including hit rates and L2 traffic, matched to the cycle. [Certain] The
  16 KB build was checked to carry `-DGMT_L1_BANK_BYTES=16384`.
- These working sets fit in 256 KB, and the misses that remain are compulsory.
- 256 KB saves 6.29 Mbit of SRAM against 1 MB.
- **Not covered:** Nussinov above n = 510, which needs the exclusive SPM window, and could need more
  capacity. Two contexts sharing the L1 were checked later: no loss at 256 KB
  (`pe64-ctx2-evaluation.md`).

## 5. POA and the write-combining buffer

POA at the same input on both array sizes. Bundles are equal, so the work is equal.

| N_PE | Sequence length | Cycles | Array idle |
|---|---|---|---|
| 16 | 64 | 107256 | 1.2% |
| 64 | 64 | 430883 | 56.4% |
| 16 | 256 | 426495 | 0.9% |
| 64 | 256 | 1715322 | 51.0% |

POA at 64 PEs, sequence length 64, across WCB size:

| `WCB_ENTRIES` | Cycles | Array idle | Against 16 PEs |
|---|---|---|---|
| 32, default | 430883 | 56.4% | 4.0x slower |
| 64 | 107818 | 19.7% | Equal |
| 128 | 29068 | 1.7% | 3.7x faster |

- Spec 8.5 requires the WCB to cover every line being stored to at once; otherwise entries flush one
  word at a time. Each POA PE writes its own table row, so 64 PEs need far more than 32 entries.
  [Likely] 128 rather than 64 suggests about 2 lines per PE in flight, at line boundaries.
- At 16 PEs, 32 entries were enough (1.2% idle).
- **Cost.** The 32-entry WCB is 57558 um2 of cells in the 16-PE synthesis. [Certain] 128 entries is
  about 4 times that. [Likely] Every store is matched against every entry, so a 128-way compare is a
  timing risk. One slice of 8 entries per L1 bank would give 128 at 64 PEs and scale with `N_BANK`.
  [Guessing] that it closes timing more easily.

## 6. Proposed configuration

`WCB_ENTRIES = 128` and `L1_BANK_BYTES = 16384` (256 KB), at 64 PEs:

| Kernel | Cycles, default 64 PEs | Cycles, proposed | Bundles per PE per cycle | Throughput gain over 16 PEs |
|---|---|---|---|---|
| Nussinov | 40963 | 40963 | 0.463 | 2.88x |
| Policy F16 | 18526 | 18493 | 0.077 | 1.24x |
| Policy I32 | 13153 | 13063 | 0.040 | 1.11x |
| BSW | 18590 | 18590 | 0.441 | 3.37x |
| PairHMM | 33279 | 33279 | 0.554 | 3.52x |
| Chain | 497910 | 497910 | 0.123 | 2.46x |
| POA | 1715322 | 113292 | 0.148 | 3.79x |

- Nussinov n = 510 takes 171029 cycles, 50.5%, unchanged.
- Policy sweep time, cycles per sweep:

| Format | States | D | 16 PEs | 64 PEs, default | 64 PEs, proposed | Spec 12.2 model at 64 |
|---|---|---|---|---|---|---|
| F16 | 256 | 4 | 437 | 465 | 465 | 388 |
| F16 | 1024 | 4 | 1583 | 1216 | 1203 | 880 |
| F16 | 1024 | 8 | 1850 | 1241 | 1236 | 944 |
| I32 | 512 | 4 | 1401 | 1178 | 1167 | 816 |

- POA now writes 2.71 bytes per cycle to L2, against a 16 bytes per cycle port.

## 7. Findings

1. **Raise `WCB_ENTRIES` with `N_PE`.** 128 at 64 PEs, or per-bank slices of 8. Without it POA
   loses 15x. Update the spec 3.2 default and add the 64-PE measurement to spec 8.5.
2. **Use 256 KB of L1 at 64 PEs.** No measured loss, 6.29 Mbit saved. Recheck with large Nussinov
   and with two contexts before committing.
3. **Keep `LINK_DEPTH = 20`.** `T_TAIL` reaches 19.6, but deeper links buy nothing.
4. **Fix the Chain mapping before judging it.** `N = 4 * N_PE` gives a 256-anchor lookback at 64 PEs,
   4x the work of the paper's 64 on the same input. Holding `C = 64 / N_PE` anchors per PE would keep
   `N = 64`. [Likely] It needs a kernel change; the current kernel fixes `C = 4`.
5. **Policy Evaluation barely scales.** 0.94x to 1.49x per sweep. The V broadcast is one word per
   cycle, and the reduction costs `3 * N_PE`. [Likely] 64 PEs is not worth it for this kernel alone.
6. **Weigh gains against area.** With memory-dominated area, 64 PEs cost roughly 2x to 4x the area of
   16, depending on how many `optimization.md` levers are applied. [Guessing] Only Nussinov, BSW,
   PairHMM, and POA with the WCB fix come close to paying for it.

## 8. Not measured

- Nussinov above n = 510, and the exclusive SPM window at 64 PEs.
- The `sw/test_mt.py` random, boundary, and thrash suites at 64 PEs. Pairs and two-context mixes are
  in `pe64-ctx2-evaluation.md`.
- Store-arbiter occupancy: there is no counter for it.
- Synthesis at 64 PEs.

## 9. Reproduce

The per-kernel and Policy tables at default parameters:

```bash
GMT_EVAL_PE=64 /opt/homebrew/bin/python3.11 sw/eval.py kernels policy
```

The other tables used the functions in `sw/eval.py` (`nussinov_run`, `policy_run`, `kernel_task`)
from short drivers that are not in the repository. They select a parameter build by setting
`GMT_VAR` to a build name and `GMT_DEFS` to its defines, for example
`GMT_VAR=_rec GMT_DEFS='-DGMT_WCB_ENTRIES=128 -DGMT_L1_BANK_BYTES=16384'`. Each 64-PE build takes
about 1 to 2 minutes, and a full kernel table 2 to 8 minutes, most of it POA and Chain.
