# Evaluation

Spec 14.4 measurements on the RTL (milestone M8), from `sw/eval.py`. Cycle counts come from simulation
of the final RTL. Every run stayed golden-exact or finished with a good status. L2 latency is a fixed
testbench delay, and no real chip's memory system is modelled.

- **Nussinov matches the model:** 74.2% at n = 510 against 74.1%.
- **Policy Evaluation runs 1.24x to 1.54x the model's sweep time.**
- **Multithreading gains 1.00x to 1.06x on these mixes.** Prefetch hides most misses already, as spec
  12.3 predicted. It is never slower than running the tasks in turn.
- **`T_TAIL` is 12.5 and 14.0 at 8 and 16 PEs,** inside the 16-cycle budget.
- **`LINK_DEPTH` 20 is safe and may be oversized:** Nussinov keeps 74% down to 12 words.
- **`WCB_ENTRIES` 32 is needed:** 8 and 4 entries run Policy Evaluation 6x slower. Nussinov does not care.
- **Logic is 1.28 million generic cells at 4 PEs,** with the register file and WCB the largest pieces.

Reproduce with:

```bash
/opt/homebrew/bin/python3.11 sw/eval.py all
```

Set `GMT_EVAL_PE` to measure another array size.

## Per kernel

Per kernel at N_PE = 16, L2 latency 200. Hit rate counts demand reads.
| Kernel | Cycles | Array idle | Bundles | L1 hit rate | L2 read B/cycle | L2 write B/cycle |
|---|---|---|---|---|---|---|
| nussinov | 82532 | 2.9% | 848000 | 86.7% | 0.77 | 0.80 |
| policy F16 | 22813 | 9.8% | 90240 | 93.1% | 1.71 | 0.72 |
| policy I32 | 14331 | 13.1% | 32896 | 92.4% | 1.00 | 1.14 |
| bsw | 15684 | 5.9% | 131088 | 80.5% | 0.21 | 0.00 |
| pairhmm | 29372 | 4.0% | 296016 | 71.2% | 0.16 | 0.00 |
| chain | 305994 | 18.4% | 976000 | 91.5% | 0.06 | 0.01 |
| poa | 107256 | 1.2% | 268800 | 99.4% | 0.06 | 0.72 |

## Policy Evaluation sweep time

Policy Evaluation, cycles per sweep in steady state at N_PE = 16: the difference between 8 and 4 sweeps, so the cold first sweep drops out. Results stay golden-exact.

| Format | States | D | Cycles per sweep | Spec model | Ratio | Nonzeros per cycle |
|---|---|---|---|---|---|---|
| F16 | 256 | 4 | 437 | 352 | 1.24x | 2.3 |
| F16 | 1024 | 4 | 1583 | 1168 | 1.36x | 2.6 |
| F16 | 1024 | 8 | 1850 | 1424 | 1.30x | 4.4 |
| I32 | 512 | 4 | 1401 | 912 | 1.54x | 1.5 |

## Measured T_TAIL

Per-column cost of Nussinov, n = 510, L2 latency 1. `T_TAIL` measured = cycles left per column once the streamed words, `N_PE + 2`, and the 256 cycles per strip are taken out.

| N_PE | Cycles | Utilization | Columns | T_TAIL measured |
|---|---|---|---|---|
| 4 | 1816045 | 76.1% | 16512 | 20.8 |
| 8 | 859813 | 80.4% | 8384 | 12.5 |
| 16 | 458011 | 75.4% | 4320 | 14.0 |

## Prefetch lookahead

Nussinov n = 510, L2 latency 200, across `HS_PF_LINES`. Spec 12.1 models 74.1% from 16 lines up.

| HS_PF_LINES | Cycles | Utilization |
|---|---|---|
| 4 | 731442 | 47.2% |
| 8 | 522808 | 66.1% |
| 16 | 465588 | 74.2% |
| 32 | 465562 | 74.2% |
| 64 | 465562 | 74.2% |

## L2 latency and HS_QUEUE

Nussinov n = 510 across L2 latency, default parameters. Spec 12.1 models 74.1% to 400, then 58.4% at 800.

| L2 latency | Cycles | Utilization | L1 hit rate | L2 read B/cycle | L2 write B/cycle |
|---|---|---|---|---|---|
| 1 | 458011 | 75.4% | 97.5% | 0.57 | 0.57 |
| 100 | 458795 | 75.3% | 96.8% | 0.57 | 0.57 |
| 200 | 465562 | 74.2% | 96.2% | 0.56 | 0.56 |
| 400 | 492405 | 70.2% | 95.0% | 0.53 | 0.53 |
| 800 | 749755 | 46.1% | 89.6% | 0.35 | 0.35 |

Nussinov n = 510, L2 latency 200, across `HS_QUEUE`.

| HS_QUEUE | Cycles | Utilization |
|---|---|---|
| 4 | 505951 | 68.3% |
| 8 | 465562 | 74.2% |
| 16 | 459995 | 75.1% |

## Link depth

Nussinov n = 510, L2 latency 200, across `LINK_DEPTH`. Spec 12.1 models a knee at `T_TAIL + 2`.

| LINK_DEPTH | Cycles | Utilization |
|---|---|---|
| 12 | 466358 | 74.1% |
| 16 | 465726 | 74.2% |
| 20 | 465562 | 74.2% |
| 28 | 465485 | 74.2% |
| 36 | 465465 | 74.2% |

## WCB size

Policy Evaluation and Nussinov across `WCB_ENTRIES`, L2 latency 200 and 800. Policy is cycles per sweep in steady state.

| WCB_ENTRIES | F16 1024 D=8, lat 200 | Same, lat 800 | I32 512 D=4, lat 200 | Same, lat 800 | Nussinov n=510, lat 200 |
|---|---|---|---|---|---|
| 4 | 11955 | 43382 | 11901 | 43418 | 465594 (74.2%) |
| 8 | 11563 | 42966 | 11640 | 42913 | 465562 (74.2%) |
| 16 | 2007 | 4808 | 1570 | 3838 | 465562 (74.2%) |
| 32 | 1850 | 1880 | 1401 | 1401 | 465562 (74.2%) |

## N_CTX 1 versus 2

Makespan of a task list with `N_CTX` 1 and 2 across L2 latency, N_PE = 16. Gain is cycles(1) / cycles(2).

| Mix | L2 latency | N_CTX = 1 | N_CTX = 2 | Gain |
|---|---|---|---|---|
| pairhmm + poa + chain + bsw | 50 | 420140 | 418810 | 1.00x |
| pairhmm + poa + chain + bsw | 200 | 463540 | 461510 | 1.00x |
| pairhmm + poa + chain + bsw | 400 | 521290 | 515200 | 1.01x |
| pairhmm + poa + chain + bsw | 800 | 640640 | 626290 | 1.02x |
| policy F16 + chain + policy I32 + poa | 50 | 416080 | 410690 | 1.01x |
| policy F16 + chain + policy I32 + poa | 200 | 458500 | 445340 | 1.03x |
| policy F16 + chain + policy I32 + poa | 400 | 519960 | 506380 | 1.03x |
| policy F16 + chain + policy I32 + poa | 800 | 647640 | 608300 | 1.06x |
| nussinov + policy F16 | 50 | 102970 | 99330 | 1.04x |
| nussinov + policy F16 | 200 | 108990 | 103600 | 1.05x |
| nussinov + policy F16 | 400 | 125720 | 118440 | 1.06x |
| nussinov + policy F16 | 800 | 213010 | 208810 | 1.02x |

## Yosys cell counts

`yosys tb/synth.ys` at `N_PE = 4`, generic gates, SRAMs as black boxes, `check -assert` clean. This is
a relative breakdown of logic, not area: the 49 SRAM instances are not counted, and no library is
involved. It takes 73 minutes. Total: about 1.28 million cells, of which 72562 are flops.

| Block | Cells | Share |
|---|---|---|
| `gmt_pe_array` | 980194 | 76.5% |
| `gmt_l1` | 178698 | 13.9% |
| `gmt_ac` | 55429 | 4.3% |
| `gmt_hs_ts` | 37482 | 2.9% |
| `gmt_loader` | 14784 | 1.2% |
| `gmt_sched` | 5469 | 0.4% |
| `gmt_csr` | 4278 | 0.3% |
| `gmt_loop_fifo` | 2978 | 0.2% |
| `gmt_axi_m` | 1836 | 0.1% |

Inside one PE, 241015 cells:

| Block in one PE | Cells | Share of a PE |
|---|---|---|
| `gmt_rf` | 85205 | 35.4% |
| `gmt_ctrl_core` | 50465 | 20.9% |
| `gmt_cu` x 2 | 49376 | 20.5% |
| `gmt_sq` | 19207 | 8.0% |
| `gmt_comp_ctrl` | 17652 | 7.3% |
| `gmt_link_fifo` | 15605 | 6.5% |
| `gmt_pe` itself | 2566 | 1.1% |
| `gmt_spm_map` x 3 | 660 | 0.3% |
| `gmt_lut` | 184 | 0.1% |
| `gmt_spm` | 95 | 0.0% |

Inside L1:

| Block in L1 | Cells |
|---|---|
| `gmt_l1_bank` | 39566 |
| `gmt_l1_wcb` | 138357 |

- **Flop-based state dominates.** The register file, WCB, and control engine ARF take the most cells,
  largely in read multiplexers. All three are banked per context or per line, so `N_CTX` and
  `WCB_ENTRIES` are the area levers.
- **Arithmetic is not the cost:** the two integer multipliers are 9% of a PE, the register file 35%.
- **53597 of the 72562 flops have no reset** (spec 13.2), and the regression runs them from random state.
