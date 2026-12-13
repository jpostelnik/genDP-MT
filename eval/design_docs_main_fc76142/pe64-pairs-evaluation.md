# GenDP-MT at 64 PEs: Every Pair of Programs on Two Contexts

Status: measured on RTL, 2026-11-18 | Companion to `pe64-ctx2-evaluation.md`

**Summary.** All 66 pairs of the 11 program types, each type with itself and with every other, ran
at full size on one context and on two. All 132 runs finished with every task matching its golden
model. Two contexts finish a pair 0.998x to 1.198x as fast as one context, median 1.04x. Pairs with
Policy gain most, up to 1.20x beside BSW. Pairs with Chain gain least, because Chain runs far
longer than any partner. Chain + POA is the one pair that is slower, by 0.2%. Nussinov I32 at
n = 256 does not fit a 2-context SPM window, so it runs here at n = 254.

Tags follow `spec.md`: [Certain] means measured or read, [Likely] means strong inference, [Guessing]
means an estimate. Every cycle count is from RTL simulation. [Certain]

---

## 1. Setup

| Item | Value |
|---|---|
| RTL | Commit `b0bb690` (branch `rtl/pe64-defaults-clock-gating`); the RTL is unchanged since |
| Simulator | Verilator 5.052, assertions on |
| Configuration | `N_PE = 64`; `N_CTX` 1 or 2; other parameters default (L1 256 KB, `WCB_ENTRIES` 128) |
| L2 latency | 200 cycles, fixed |
| Driver | `sw/eval_mix.py ... pairs` |

Each pair runs twice on the same inputs: once on the 1-context build, where the second task waits
for the first, and once on the 2-context build, where both are resident and the array switches on a
miss. Gain is cycles on one context divided by cycles on two.

Task sizes, as in `pe64-evaluation.md` Section 1, each in its own 1.5 MB window:

| Type | Size |
|---|---|
| Nussinov I16, F16 | n = 256 |
| Nussinov I32 | n = 254 (section 4) |
| Policy F16, I16 | 1024 states, D = 8, 8 sweeps |
| Policy I32 | 512 states, D = 4, 8 sweeps |
| BSW I16, I32 | Reference length 256, query 256 |
| PairHMM | Two sequences of length 256 |
| Chain | 1000 anchors |
| POA | 300 nodes, sequence length 256 |

A type paired with itself runs two tasks with different random inputs.

## 2. Results

**Correctness.** All 132 runs ended cleanly with assertions on, and every task matched its golden
model. [Certain] Policy reports NOT_CONVERGED by design, since it runs a fixed 8 sweeps.

**Gain from two contexts**, cycles on one context divided by cycles on two:

| | Nus I16 | Nus F16 | Nus I32 | Pol F16 | Pol I16 | Pol I32 | BSW I16 | BSW I32 | PairHMM | Chain | POA |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Nus I16** | 1.038 | 1.038 | 1.029 | 1.066 | 1.066 | 1.069 | 1.041 | 1.042 | 1.032 | 1.005 | 1.017 |
| **Nus F16** |  | 1.038 | 1.029 | 1.066 | 1.066 | 1.069 | 1.041 | 1.042 | 1.032 | 1.005 | 1.017 |
| **Nus I32** |  |  | 1.023 | 1.043 | 1.043 | 1.049 | 1.026 | 1.027 | 1.022 | 1.005 | 1.011 |
| **Pol F16** |  |  |  | 1.085 | 1.085 | 1.157 | 1.193 | 1.198 | 1.112 | 1.006 | 1.061 |
| **Pol I16** |  |  |  |  | 1.085 | 1.157 | 1.193 | 1.198 | 1.112 | 1.006 | 1.061 |
| **Pol I32** |  |  |  |  |  | 1.133 | 1.111 | 1.115 | 1.032 | 1.003 | 1.046 |
| **BSW I16** |  |  |  |  |  |  | 1.050 | 1.052 | 1.039 | 1.004 | 1.011 |
| **BSW I32** |  |  |  |  |  |  |  | 1.054 | 1.040 | 1.004 | 1.012 |
| **PairHMM** |  |  |  |  |  |  |  |  | 1.022 | 1.002 | 1.024 |
| **Chain** |  |  |  |  |  |  |  |  |  | 1.063 | 0.998 |
| **POA** |  |  |  |  |  |  |  |  |  |  | 1.018 |

Across the 66 pairs: median 1.041x, mean 1.055x. 26 pairs gain 5% or more, and 10 gain less than
1%. [Certain]

Gain by type, over its 11 pairings:

| Type | Lowest | Mean | Highest |
|---|---|---|---|
| Policy F16, I16 | 1.006 | 1.098 | 1.198 |
| Policy I32 | 1.003 | 1.086 | 1.157 |
| BSW I32 | 1.004 | 1.071 | 1.198 |
| BSW I16 | 1.004 | 1.069 | 1.193 |
| PairHMM | 1.002 | 1.043 | 1.112 |
| Nussinov I16, F16 | 1.005 | 1.040 | 1.069 |
| Nussinov I32 | 1.005 | 1.028 | 1.049 |
| POA | 0.998 | 1.025 | 1.061 |
| Chain | 0.998 | 1.009 | 1.063 |

The full table of cycles, hit rates, and switches is in the appendix.

## 3. Findings

- **Two contexts fill the other task's stalls, and nothing more.** The array runs one context at a
  time, so a pair can gain at most the stall cycles that the partner fills. [Likely]
  - Policy idles most on one context, 13% to 15% (`pe64-evaluation.md` Section 6), so its pairs gain
    most. Policy beside BSW gains 1.19x to 1.20x.
  - Chain is about 500,000 cycles against 13,000 to 113,000 for its partners. The partner can only
    fill a short part of Chain's run, so every Chain pair gains 0.6% or less. The exception is Chain
    with itself, 1.063x, where each Chain fills the other's stalls for the whole run (505 switches).
- **Chain + POA is slower on two contexts**, 616,630 cycles against 615,510 (0.2%). It is also the
  only pair whose L1 hit rate falls, from 98.7% to 98.5%. [Certain] The cause is not measured.
- **Formats that share a program behave identically.** Nussinov I16 and F16 give the same cycle
  count in every pairing, and so do Policy F16 and I16: each pair of 16-bit formats runs one program
  and one stream layout. [Certain] So the 11 types behave as 8 distinct workloads.
- **L1 hit rate rises in 56 of 66 pairs on two contexts**, and falls only in Chain + POA. [Certain]
  This differs from the seven-kernel mix in `pe64-ctx2-evaluation.md`, where the hit rate fell from
  95.0% to 91.0% and two contexts were 1% slower. [Certain] Pairs therefore do not predict longer
  mixes. [Guessing] that queue order and the tasks at the tail of a mix explain the difference.

## 4. Nussinov I32 does not fit n = 256 on two contexts

The first pass ran Nussinov I32 at n = 256 like the other formats. On two contexts all 11 of its
pairs returned BAD_ARGS for the Nussinov task; on one context they ran correctly. [Certain]

- The Nussinov AC program refuses `n > 2 * SPM_SIZE - 2` for 16-bit formats and `n > SPM_SIZE - 2`
  for I32, which stores one value per SPM word instead of two (`sw/kernels/nussinov.py`).
  [Certain]
- Largest n per format:

| Format | 1 context (`SPM_SIZE` 512) | 2 contexts (256) | 4 contexts (128) |
|---|---|---|---|
| Nussinov I16, F16 | 1022 | 510 | 254 |
| Nussinov I32 | 510 | 254 | 126 |

- The 11 I32 pairs were rerun at n = 254 on both builds; those are the numbers above. The n = 256
  results are discarded.
- Spec D6 allows Nussinov up to n = 1022. That needs exclusive mode and a 16-bit format; I32 tops
  out at n = 510 even in exclusive mode. [Certain] by the rule above.

## 5. Not covered

- L2 latencies other than 200. At 16 PEs the two-context gain was largest at latency 400 to 800.
- Why Chain + POA, and the seven-kernel mix, are slower on two contexts.
- Pairs on 4 contexts. `pe64-ctx4-evaluation.md` covers 4 contexts with groups of four small tasks.

## 6. Reproduce

From the repository root. The 1-context and 2-context 64-PE builds take a few minutes the first
time.

```bash
/opt/homebrew/bin/python3.11 sw/eval_mix.py _c1s "" 1 pairs
```

```bash
/opt/homebrew/bin/python3.11 sw/eval_mix.py _c2s "" 2 pairs
```

Each prints one `RESULT` line per pair. `pairs:K/N` splits the list across N processes; the runs
here used three per build and took 10 to 15 minutes on 8 cores.

## Appendix: all pairs

| Pair | 1 context | 2 contexts | Gain | L1 hit, 1 | L1 hit, 2 | Switches, 2 |
|---|---|---|---|---|---|---|
| Nus I16 + Nus I16 | 85820 | 82670 | 1.038 | 44.7% | 46.3% | 8 |
| Nus I16 + Nus F16 | 85820 | 82670 | 1.038 | 44.7% | 46.3% | 8 |
| Nus I16 + Nus I32 | 115570 | 112280 | 1.029 | 55.3% | 55.8% | 8 |
| Nus I16 + Pol F16 | 62930 | 59010 | 1.066 | 88.5% | 90.5% | 8 |
| Nus I16 + Pol I16 | 62930 | 59010 | 1.066 | 88.5% | 90.5% | 8 |
| Nus I16 + Pol I32 | 57400 | 53690 | 1.069 | 82.3% | 85.9% | 8 |
| Nus I16 + BSW I16 | 62650 | 60200 | 1.041 | 49.6% | 52.1% | 8 |
| Nus I16 + BSW I32 | 61390 | 58940 | 1.042 | 49.5% | 52.1% | 8 |
| Nus I16 + PairHMM | 77490 | 75110 | 1.032 | 45.2% | 46.3% | 8 |
| Nus I16 + Chain | 542080 | 539420 | 1.005 | 82.2% | 83.0% | 8 |
| Nus I16 + POA | 159460 | 156870 | 1.017 | 97.9% | 97.9% | 8 |
| Nus F16 + Nus F16 | 85820 | 82670 | 1.038 | 44.7% | 46.3% | 8 |
| Nus F16 + Nus I32 | 115570 | 112280 | 1.029 | 55.3% | 55.8% | 8 |
| Nus F16 + Pol F16 | 62930 | 59010 | 1.066 | 88.5% | 90.5% | 8 |
| Nus F16 + Pol I16 | 62930 | 59010 | 1.066 | 88.5% | 90.5% | 8 |
| Nus F16 + Pol I32 | 57400 | 53690 | 1.069 | 82.3% | 85.9% | 8 |
| Nus F16 + BSW I16 | 62650 | 60200 | 1.041 | 49.6% | 52.1% | 8 |
| Nus F16 + BSW I32 | 61390 | 58940 | 1.042 | 49.5% | 52.1% | 8 |
| Nus F16 + PairHMM | 77490 | 75110 | 1.032 | 45.2% | 46.3% | 8 |
| Nus F16 + Chain | 542080 | 539420 | 1.005 | 82.2% | 83.0% | 8 |
| Nus F16 + POA | 159460 | 156870 | 1.017 | 97.9% | 97.9% | 8 |
| Nus I32 + Nus I32 | 145250 | 142030 | 1.023 | 60.8% | 62.4% | 8 |
| Nus I32 + Pol F16 | 92680 | 88830 | 1.043 | 88.5% | 89.8% | 8 |
| Nus I32 + Pol I16 | 92680 | 88830 | 1.043 | 88.5% | 89.8% | 8 |
| Nus I32 + Pol I32 | 87220 | 83160 | 1.049 | 83.0% | 85.6% | 8 |
| Nus I32 + BSW I16 | 92400 | 90020 | 1.026 | 62.4% | 65.2% | 8 |
| Nus I32 + BSW I32 | 91140 | 88760 | 1.027 | 62.4% | 65.2% | 8 |
| Nus I32 + PairHMM | 107310 | 105000 | 1.022 | 59.0% | 60.4% | 8 |
| Nus I32 + Chain | 571830 | 569100 | 1.005 | 82.9% | 83.4% | 8 |
| Nus I32 + POA | 188580 | 186480 | 1.011 | 97.6% | 97.6% | 8 |
| Pol F16 + Pol F16 | 40110 | 36960 | 1.085 | 92.2% | 93.1% | 25 |
| Pol F16 + Pol I16 | 40110 | 36960 | 1.085 | 92.2% | 93.1% | 25 |
| Pol F16 + Pol I32 | 34510 | 29820 | 1.157 | 92.2% | 93.3% | 21 |
| Pol F16 + BSW I16 | 39830 | 33390 | 1.193 | 91.9% | 93.2% | 11 |
| Pol F16 + BSW I32 | 38570 | 32200 | 1.198 | 91.9% | 93.2% | 11 |
| Pol F16 + PairHMM | 54810 | 49280 | 1.112 | 91.2% | 93.4% | 11 |
| Pol F16 + Chain | 519260 | 516040 | 1.006 | 92.2% | 93.5% | 26 |
| Pol F16 + POA | 137130 | 129290 | 1.061 | 97.5% | 98.0% | 11 |
| Pol I16 + Pol I16 | 40110 | 36960 | 1.085 | 92.2% | 93.1% | 25 |
| Pol I16 + Pol I32 | 34510 | 29820 | 1.157 | 92.2% | 93.3% | 21 |
| Pol I16 + BSW I16 | 39830 | 33390 | 1.193 | 91.9% | 93.2% | 11 |
| Pol I16 + BSW I32 | 38570 | 32200 | 1.198 | 91.9% | 93.2% | 11 |
| Pol I16 + PairHMM | 54810 | 49280 | 1.112 | 91.2% | 93.4% | 11 |
| Pol I16 + Chain | 519260 | 516040 | 1.006 | 92.2% | 93.5% | 26 |
| Pol I16 + POA | 137130 | 129290 | 1.061 | 97.5% | 98.0% | 11 |
| Pol I32 + Pol I32 | 29260 | 25830 | 1.133 | 90.3% | 92.3% | 22 |
| Pol I32 + BSW I16 | 34440 | 31010 | 1.111 | 89.4% | 91.9% | 11 |
| Pol I32 + BSW I32 | 33180 | 29750 | 1.115 | 89.3% | 91.9% | 11 |
| Pol I32 + PairHMM | 49280 | 47740 | 1.032 | 87.7% | 91.7% | 11 |
| Pol I32 + Chain | 514010 | 512540 | 1.003 | 91.2% | 92.9% | 24 |
| Pol I32 + POA | 131250 | 125510 | 1.046 | 98.4% | 98.9% | 11 |
| BSW I16 + BSW I16 | 39480 | 37590 | 1.050 | 68.0% | 68.4% | 8 |
| BSW I16 + BSW I32 | 38220 | 36330 | 1.052 | 67.7% | 68.4% | 8 |
| BSW I16 + PairHMM | 54530 | 52500 | 1.039 | 56.6% | 57.2% | 8 |
| BSW I16 + Chain | 519050 | 517230 | 1.004 | 90.2% | 90.2% | 8 |
| BSW I16 + POA | 136080 | 134610 | 1.011 | 99.4% | 99.4% | 8 |
| BSW I32 + BSW I32 | 36960 | 35070 | 1.054 | 67.7% | 68.4% | 8 |
| BSW I32 + PairHMM | 53270 | 51240 | 1.040 | 56.6% | 57.2% | 8 |
| BSW I32 + Chain | 517790 | 515970 | 1.004 | 90.2% | 90.2% | 8 |
| BSW I32 + POA | 134820 | 133280 | 1.012 | 99.4% | 99.4% | 8 |
| PairHMM + PairHMM | 69300 | 67830 | 1.022 | 46.7% | 49.0% | 8 |
| PairHMM + Chain | 533820 | 532490 | 1.002 | 88.1% | 88.6% | 8 |
| PairHMM + POA | 151410 | 147840 | 1.024 | 99.1% | 99.1% | 8 |
| Chain + Chain | 998340 | 939260 | 1.063 | 91.7% | 94.6% | 505 |
| Chain + POA | 615510 | 616630 | 0.998 | 98.7% | 98.5% | 15 |
| POA + POA | 233240 | 229180 | 1.018 | 99.7% | 99.7% | 12 |
