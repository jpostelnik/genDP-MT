# GenDP-MT at 64 PEs: Four Contexts

Status: measured on RTL, 2026-11-18 | Companion to `pe64-ctx2-evaluation.md`

**Summary.** `N_CTX = 4` works at 64 PEs. Eleven groups of four program types, covering every pair
of the 11 types, match their solo runs bit for bit, under random L2 latency with AXI stalls and
under a fixed L2 latency of 200. At fixed 200 these small quads finish 1.10x sooner (median) on four
contexts than on one. The price is SPM: each context's window shrinks to a quarter of the SPM, which
halves the largest Nussinov (n = 510 to 254 for I16 and F16, 254 to 126 for I32) and the largest
Policy value vector (512 to 256 words). Three of the seven full-size tasks no longer fit. On a mix
sized to fit, four contexts are 0.4% faster than one and 1.4% faster than two, for about 3.7 Mbit
more code and LUT memory.

Tags follow `spec.md`: [Certain] means measured or read, [Likely] means strong inference, [Guessing]
means an estimate. Every cycle count is from RTL simulation. [Certain]

---

## 1. Setup

| Item | Value |
|---|---|
| RTL | Commit `b0bb690` (branch `rtl/pe64-defaults-clock-gating`); the RTL is unchanged since |
| Simulator | Verilator 5.052, assertions on |
| Configuration | `N_PE = 64`, `N_CTX = 4`; other parameters default (L1 256 KB, `WCB_ENTRIES` 128, `CTRL_WORDS` 256) |
| Legality | Spec 3.2 allows `N_CTX` of 1, 2, or 4; `sw/test_params.py` already builds 4 at 4 PEs |
| SPM window | Equal shares (spec 10.3): `SPM_SIZE` 128 words per bank, 256 words per context |

## 2. Correctness: four program types at once

`sw/test_mt.py --pe 64 --quads --seed 4` (new mode). The 11 program types are Nussinov I16, F16,
and I32; Policy F16, I16, and I32; BSW I16 and I32; PairHMM; Chain; and POA.

- Quad `i` is types `{i, i+1, i+3, i+7} mod 11`, so every type is in 4 quads and every pair of types
  shares at least one quad.
- Each type first runs alone, then the four run together under random `QUANTUM`, `SW_THRESH`, L2
  latency, and AXI stalls.
- A quad passes if all four memory windows match the solo runs bit for bit (status timing words
  masked), all four pass their golden check, and no assertion fires.
- Task sizes are small, as in the 2-context pairs test, so this tests switching and isolation, not
  capacity.

| Quad | `QUANTUM` | `SW_THRESH` | L2 latency, AXI stalls | Cycles | Switches |
|---|---|---|---|---|---|
| nusI16, nusF16, polF16, bswI32 | 33 | 30 | 20, 40% | 53867 | 363 |
| nusF16, nusI32, polI16, ph | 33 | 8 | 1, 0% | 56457 | 582 |
| nusI32, polF16, polI32, chain | 7 | 8 | 1 to 301, 40% | 188407 | 8100 |
| polF16, polI16, bswI16, poa | 1 | 8 | 1 to 51, 0% | 169927 | 10345 |
| polI16, polI32, bswI32, nusI16 | 7 | 8 | 1, 10% | 123097 | 5155 |
| polI32, bswI16, ph, nusF16 | 33 | 2 | 100 to 150, 40% | 53097 | 282 |
| bswI16, bswI32, chain, nusI32 | 1 | 8 | 1 to 51, 10% | 41477 | 1538 |
| bswI32, ph, poa, polF16 | 7 | 2 | 20 to 320, 40% | 62687 | 1207 |
| ph, chain, nusI16, polI16 | 33 | 30 | 20 to 320, 10% | 60587 | 697 |
| chain, poa, nusF16, polI32 | 1 | 1 | 1 to 51, 10% | 164817 | 9406 |
| poa, nusI16, nusI32, bswI16 | 200 | 30 | 20 to 320, 10% | 20757 | 76 |

**Result: 11 of 11 pass**, 37,751 switches in all. [Certain] The same test at 4 PEs also passes 11
of 11.

- The longest switch, trigger to first new bundle, was 13 or 14 cycles in every run whose log shows
  it (10 of 11), within `SWITCH_LAT = 16`. [Certain]

### 2.1 Fixed L2 latency 200: four contexts against one

Every L2 read takes exactly 200 cycles, with no AXI stalls (`--lat 200 --vs1`). Each quad runs on
the 4-context build with the default `QUANTUM` (65536) and `SW_THRESH` (8), so contexts switch on
misses as in normal use. The same four tasks then run queued on the 1-context build, rebuilt with
the 1-context SPM window as a 1-context system would run them. Same inputs, same latency.

| Quad | 1 context | 4 contexts | Gain | Switches, 4 contexts |
|---|---|---|---|---|
| nusI16, nusF16, polF16, bswI32 | 58590 | 52570 | 1.115 | 9 |
| nusF16, nusI32, polI16, ph | 59430 | 53900 | 1.103 | 10 |
| nusI32, polF16, polI32, chain | 132370 | 126770 | 1.044 | 213 |
| polF16, polI16, bswI16, poa | 89180 | 86450 | 1.032 | 196 |
| polI16, polI32, bswI32, nusI16 | 89320 | 87010 | 1.027 | 192 |
| polI32, bswI16, ph, nusF16 | 57050 | 53270 | 1.071 | 13 |
| bswI16, bswI32, chain, nusI32 | 35350 | 30870 | 1.145 | 9 |
| bswI32, ph, poa, polF16 | 58170 | 52780 | 1.102 | 10 |
| ph, chain, nusI16, polI16 | 59570 | 53270 | 1.118 | 16 |
| chain, poa, nusF16, polI32 | 95760 | 90230 | 1.061 | 124 |
| poa, nusI16, nusI32, bswI16 | 26600 | 20510 | 1.297 | 10 |

**Result:** all 22 runs match their golden models. Four contexts finish 1.03x to 1.30x sooner,
median 1.10x, and 1.08x over all 11 quads together. [Certain]

- These tasks are small, 20,000 to 130,000 cycles for four. Fetching each task's descriptor and
  image costs a few hundred cycles per L2 round trip at latency 200, a large share of a short task,
  and other contexts run during it. [Likely] On full-size tasks the gain falls to 1.004x (section
  4).
- The same quads also pass at fixed latency 200 under the test's adversarial `QUANTUM` and
  `SW_THRESH`: 11 of 11 match their solo runs, 37,897 switches, longest switch 13 or 14 cycles.
  [Certain]
- **Testbench race, fixed.** The first 1-context run of the second quad reported PairHMM as wrong:
  likelihood 0, status OK. The task had never run. The testbench's done check read STATUS.BUSY,
  then the queue count. Between the two reads the context finished Policy and the scheduler popped
  PairHMM, so the check saw BUSY = 0 from before and a count of 0 from after. `tb/tb_top.cpp` now
  reads the count first: the scheduler sets BUSY on the same edge that pops the queue, so a zero
  count with BUSY = 0 means nothing is left. [Certain] Runs that did not hit the race give
  identical cycle counts with the fix, and the race can only cut a run short, which the golden
  check catches, so earlier results stand. A host polling for completion must read in the same
  order; spec 10.2 does not say so.

## 3. What a quarter of the SPM costs

With 4 contexts the default window is 128 words per bank, so a context addresses 256 words instead
of 512. Spec 8.2 describes only the 2-context default; its "512 words per context, the same
capacity GenDP gives POA" does not hold at 4.

The full-size mix from `pe64-ctx2-evaluation.md`, on 4 contexts:

| Task | Result code | Reason |
|---|---|---|
| Nussinov I16, n = 256 | 3, BAD_ARGS | Row stores need n <= 254 in a 128-word window; the AC program checks and refuses |
| Policy F16, 1024 states | 16 + 3, WINDOW fault | Every PE keeps a full copy of V: 512 words packed, over the 256-word window |
| Policy I32, 512 states | 16 + 3, WINDOW fault | V is 512 words |
| BSW, PairHMM, Chain, POA | 0, golden match | Fit |

[Certain] for the codes. The Policy sizes come from `sw/kernels/policy.py`: the sweep loads V into
SPM with `rep` over `S` words for I32 and `S / 2` for 16-bit formats.

Largest sizes per context:

| Kernel | 2 contexts | 4 contexts | Basis |
|---|---|---|---|
| Nussinov I16, F16 | n = 510 | n = 254 | The AC program refuses `n > 2 * SPM_SIZE - 2` [Certain]; n = 256 refused and n = 254 ran |
| Nussinov I32 | n = 254 | n = 126 | One value per word, so it refuses `n > SPM_SIZE - 2` [Certain]; see `pe64-pairs-evaluation.md` |
| Policy F16, I16 | 1024 states | 512 states | V is `S / 2` words, at most 256 [Certain] |
| Policy I32 | 512 states | 256 states | V is `S` words [Certain] |

- **Policy faults where it should refuse.** Nussinov's AC program checks its window and returns
  BAD_ARGS. Policy's does not, so an oversized task runs until its first SPM write outside the
  window. The hardware check contains it: in the same run, BSW, PairHMM, Chain, and POA finished
  correctly. [Certain] An argument check in the Policy program, `S` against `2 * SPM_SIZE`, would
  turn the fault into BAD_ARGS.

## 4. Performance

`sw/eval_mix.py ... all7fit4`: all seven kernels at the largest sizes that fit 4 contexts. They are
Nussinov n = 254, Policy F16 at 512 states (D = 8), Policy I32 at 256 states (D = 4), and BSW,
PairHMM, Chain, and POA at full size. L2 latency 200; all tasks queued at once.

| Contexts | Cycles | Against 1 context | L1 hit rate | Switches |
|---|---|---|---|---|
| 1 | 733600 | 1.00x | 95.2% | 1 |
| 2 | 741440 | 0.99x | 92.3% | 17 |
| 4 | 731010 | 1.004x | 93.5% | 83 |

Every task matched its golden model in all three runs, at the size limits of section 3. [Certain]

- **Four contexts barely help.** Coarse-grained multithreading runs one context on the array at a
  time, so it can only fill stall cycles. At 64 PEs the array idles 1% to 15% per kernel with one
  context (`pe64-evaluation.md` Section 2), which bounds the gain. [Likely]
- **Two contexts again lose 1%**, as on the full-size mix in `pe64-ctx2-evaluation.md`. Four
  contexts recover it and gain 1.4% over two. [Certain] Why is not measured.

## 5. Cost

Each extra context adds, per PE, 256 x 64 control code, 32 x 128 compute code, and two 256 x 16
LUT copies: 28,672 bits. It also adds 32,768 bits of AC code.

- Going from 2 to 4 contexts at 64 PEs adds 3.74 Mbit (about 456 KB). [Certain] by arithmetic.
- As flops, which the kit forces (`optimization.md` PD1), that is about 9 mm2 at 2.40 um2 per bit.
  Register-file banks, link FIFOs, and SQ queues come on top. [Guessing]
- Against roughly 26 mm2 of cells for the 2-context design (`optimization.md` Section 6), that is
  about a third more area for a 1.4% gain over two contexts. [Guessing]

## 6. What this settles

| Question | Answer |
|---|---|
| Does `N_CTX = 4` work at 64 PEs? | Yes: 11 of 11 quads correct, switch latency within budget |
| Does it pay in throughput? | No: 1.004x over one context, 1.014x over two, on a mix that fits |
| What does it cost? | Half the SPM per context, and about 3.7 Mbit more code and LUT memory |

Four contexts make sense only if R3 needs more than two programs resident at once. [Likely] Even
then, the halved SPM window caps Nussinov and Policy sizes unless a task runs in exclusive mode.

## 7. Not covered

- The other `test_mt.py` modes on 4 contexts at 64 PEs: random mixes, forced switches at every
  bundle boundary, and L1 thrash.
- The performance mix at L2 latencies other than 200. Gains at 16 PEs peaked at latency 400 to 800.
- Exclusive SPM mode with 4 contexts.
- Synthesis at `N_CTX = 4`.

## 8. Reproduce

From the repository root. Each 64-PE build takes a few minutes the first time.

```bash
/opt/homebrew/bin/python3.11 sw/test_mt.py --pe 64 --quads --seed 4
```

```bash
/opt/homebrew/bin/python3.11 sw/test_mt.py --pe 64 --quads --seed 4 --lat 200 --vs1
```

```bash
/opt/homebrew/bin/python3.11 sw/eval_mix.py _c4 "" 4 all7
```

```bash
/opt/homebrew/bin/python3.11 sw/eval_mix.py _c1s "" 1 all7fit4
```

```bash
/opt/homebrew/bin/python3.11 sw/eval_mix.py _c2s "" 2 all7fit4
```

```bash
/opt/homebrew/bin/python3.11 sw/eval_mix.py _c4 "" 4 all7fit4
```

Each quad test took 7 to 10 minutes at 64 PEs, sharing 8 cores with other runs. Each mix takes 4 to 7
minutes.
