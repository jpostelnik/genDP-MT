# GenDP-MT at 64 PEs: Two Contexts

Status: measured on RTL, 2026-11-18 | Companion to `pe64-evaluation.md` and `optimization.md` S3

**Summary.** On two contexts at 64 PEs, every program type runs correctly beside every other: all 66
pairs match their solo runs bit for bit and the golden models. 256 KB of L1 is enough with two
contexts: a full-size mix of all seven kernels runs to the identical cycle with 1 MB, and Nussinov
n = 510 beside Policy loses 0.6%. Two contexts gain 1.04x on Nussinov plus Policy but lose 1% on the
seven-kernel mix, against spec 12.5, which found them never slower at 16 PEs.

Tags follow `spec.md`: [Certain] means measured or read, [Likely] means strong inference, [Guessing]
means an estimate. Every cycle count is from RTL simulation. [Certain]

---

## 1. Setup

| Item | Value |
|---|---|
| RTL | Branch `rtl/pe64-defaults-clock-gating`, commit `b0bb690` |
| Simulator | Verilator 5.052, assertions on |
| Configuration | `N_PE = 64`, `N_CTX = 2`, new defaults: L1 256 KB (16 KB banks), `WCB_ENTRIES` 128, `CTRL_WORDS` 256 |
| One-context baseline | Same, with `N_CTX = 1` |
| 1 MB comparison | Same, with `-DGMT_L1_BANK_BYTES=65536` |

## 2. Correctness: every pair of program types

`sw/test_mt.py --pe 64 --pairs` (spec 14.3). It covers the 11 program types: Nussinov I16, F16, and
I32; Policy F16, I16, and I32; BSW I16 and I32; PairHMM; Chain; and POA. That gives 66 unordered
pairs, each type also paired with itself.

For each pair:

1. Run each task alone, with `QUANTUM` 65536, and save its memory window.
2. Run both together on two contexts under random scheduling and memory conditions.
3. Pass if both windows match the solo runs bit for bit (timing words in the status record are
   masked), both tasks pass their golden check, and the run ends with no assertion failure.

Conditions drawn across the 66 pairs:

| Knob | Values, with pair counts |
|---|---|
| `QUANTUM` | 1 (14), 2 (10), 7 (13), 33 (6), 200 (14), 5000 (9) |
| `SW_THRESH` | 1 (19), 2 (17), 8 (16), 30 (14) |
| L2 latency | 1 to 400 cycles, random per read |
| AXI handshake stalls | 0%, 10%, or 40% of cycles |

**Result: 66 of 66 pass.** [Certain]

- With `QUANTUM` 1 a context gives way after every bundle whenever the other is ready (spec 9.4), so
  14 pairs ran under near-continuous switching.
- Task sizes are small (Nussinov n = 17 to 48, Policy on a 16-state grid world, up to 300 sweeps).
  This test stresses switching and state isolation, not L1 capacity. Section 3 covers capacity.

## 3. Full-size mixes: L1 capacity and context gain

`sw/eval_mix.py`, L2 latency 200. Tasks are sized as in `pe64-evaluation.md` Section 1, each in its
own 1.5 MB window, all queued at once.

- **All seven:** Nussinov n = 256, Policy F16 (1024 states, D = 8), Policy I32 (512 states, D = 4),
  BSW, PairHMM, Chain, and POA.
- **Nussinov n = 510 + Policy F16:** its 261 KB table is larger than the 256 KB L1, so this is the
  case most likely to need capacity.

| Mix | Measure | 1 context | 2 contexts, 256 KB L1 | 2 contexts, 1 MB L1 |
|---|---|---|---|---|
| All seven | Cycles | 748020 | 755930 | 755930 |
| All seven | L1 hit rate | 95.0% | 91.0% | 91.0% |
| All seven | Context switches | 1 | 29 | 29 |
| Nussinov 510 + Policy F16 | Cycles | 192990 | 185570 | 184450 |
| Nussinov 510 + Policy F16 | L1 hit rate | 81.2% | 81.8% | 82.5% |
| Nussinov 510 + Policy F16 | Context switches | 1 | 14 | 14 |

Every task in every run finished with a good status and matched its golden model. Policy reports
NOT_CONVERGED by design: it runs a fixed 8 sweeps. [Certain]

- **256 KB of L1 is enough with two contexts.** The seven-kernel mix runs to the identical cycle at
  256 KB and 1 MB. Nussinov n = 510 beside Policy is 0.6% slower at 256 KB (185570 against 184450).
  [Certain] The 1 MB build was checked to carry its define.
- **Two contexts can be slower than one.** The seven-kernel mix takes 1.06% more cycles on two
  contexts (0.99x). [Certain] Spec 12.5 measured 1.00x to 1.06x at 16 PEs and states that two
  contexts are never slower.
  - The L1 hit rate falls from 95.0% to 91.0%, identically at 1 MB, so the loss is not capacity.
    [Certain]
  - Cause not measured. [Guessing] Switching away on a miss interrupts a kernel's prefetch stream,
    so reads that prefetch would have covered arrive as demand misses. Eviction by the other
    context is unlikely to be the cause, because 4 times the sets left the hit rate unchanged.
- **Nussinov plus Policy gains 1.04x** (192990 against 185570), close to the 1.05x measured at 16
  PEs and L2 latency 200 (`docs/evaluation.md`). [Certain]

## 4. What this settles

| Question | Before | Now |
|---|---|---|
| Is 256 KB of L1 enough with two contexts at 64 PEs (`optimization.md` S3)? | Untested | Yes on these mixes; at most 0.6% slower |
| Are outputs independent of scheduling at 64 PEs (spec 14.3)? | Tested at 4 and 16 PEs | All 66 pairs pass at 64 |
| Do two contexts pay for themselves at 64 PEs (`optimization.md` S7)? | 1.00x to 1.06x at 16 PEs | 0.99x to 1.04x at 64 |

The last row supports `optimization.md` S7: the second context is there for R3, fast program
switching, not for throughput. [Likely]

## 5. Not covered

- Nussinov above n = 510, which needs the exclusive SPM window.
- The other `test_mt.py` modes at 64 PEs: random mixes (`--n`), forced switches at every bundle
  boundary (`--boundary`), and a competitor that thrashes the L1 (`--thrash`).
- The mixes across L2 latency. At 16 PEs the gain peaked at latency 400 to 800.
- Why the seven-kernel mix is slower on two contexts. Per-context miss and prefetch counters around
  each switch would show it.

## 6. Reproduce

From the repository root. Each 64-PE build takes 1 to 2 minutes.

```bash
/opt/homebrew/bin/python3.11 sw/test_mt.py --pe 64 --pairs
```

```bash
/opt/homebrew/bin/python3.11 sw/eval_mix.py _c1s "" 1
```

```bash
/opt/homebrew/bin/python3.11 sw/eval_mix.py _c2s "" 2
```

```bash
/opt/homebrew/bin/python3.11 sw/eval_mix.py _c2b "-DGMT_L1_BANK_BYTES=65536" 2
```

The pairs test took 23 minutes on 8 cores, sharing them with the other runs. `eval_mix.py` prints
one `RESULT` line per mix, after about 6 to 7 minutes for the seven-kernel mix.
