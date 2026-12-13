# Spec audit

Every normative section of `spec/spec.md`, where the RTL meets it, and what checks it. Written from a
line-by-line read of the spec and all of `rtl/`, then proved by running the checks listed.

**Result:** everything in the spec exists and is tested, except physical closure (M9), which needs a
library and sign-off flow that do not exist here. The audit found 10 RTL bugs and 11 missing pieces, all
now fixed, and 9 places where spec and code disagreed, now reconciled in spec v0.3.

## RTL bugs found and fixed

| # | Module | Bug | Found by | Regression |
|---|---|---|---|---|
| 1 | `gmt_csr` | SOFT_RESET left ENABLE, the task queue, and all CSRs alone | Reading spec 10.2 | `test_host.py` |
| 2 | `gmt_pe` | PACK16 stores near the window top raised a false WINDOW, because WR_LEN counts values | Reading spec 5.9 | `test_host.py` |
| 3 | `gmt_l1_bank` | One bad beat in a fill installed the line with stale data, silently for a prefetch | Reading spec 8.7 | `test_host.py` |
| 4 | `gmt_ctrl_core` | `mv aN, link, fwd` ignored link credits, so a long forward overflowed the FIFO | First 32-PE build | `test_host.py` |
| 5 | `gmt_sched` | A task could reach DONE with demand reads in flight | Random programs | `test_random.py` |
| 6 | `gmt_sched` | A task halting with a TS unfinished hung in DRAIN, with no watchdog | Reading the fix for 5 | `test_host.py` |
| 7 | `gmt_comp_ctrl` | A skipped LOOP bundle at the last address wrapped instead of faulting | Reading spec 5.2 | By inspection |
| 8 | `gmt_l1_bank` | One store per 3 cycles per bank capped Nussinov at 65.5%. Not a wrong result, but the README's unexplained open issue | Per-column timing | `test_perf.py`, `eval.py` |
| 9 | `gmt_l1_wcb` | Past L2 latency 400 the buffer fell into one-word bursts and stayed there: 12x per Policy sweep, and multithreading ran slower than serial | N_CTX evaluation | `test_perf.py`, proved by reverting the fix |
| 10 | `gmt_l1` | PERF_L1_HIT, PERF_L1_MISS, PERF_L2_RD undercounted: hits in two banks in one cycle counted once | Evaluation numbers looked low | `eval.py` |

Smaller changes: CFG could not hold `N_BANK = 16`, `PERF_BUNDLES` lost the last bundles before a switch
(now exact against the ISS), unaligned descriptor or status addresses could cross 4 KB, `T_TAIL` was
missing from `gmt_pkg`, CSR ready outputs and the read decode were not registered, and `rst_ni` fed many
flops instead of one (spec 13.5).

## Missing pieces, now added

| Spec | Was | Now |
|---|---|---|
| 13.4, M7 | PairHMM, POA, Chain: no golden model, no program | `sw/kernels/`, `sw/golden.py`, bit-exact on ISS and RTL |
| 13.4 | BSW had no I32 image | Added |
| 14.1 | RTL vs ISS not done | `test_trace.py`, plus `test_random.py` |
| 14.1 | Leaf tests covered FP16 and MUL only | ALUs per format, FIFOs, FP flags with an exact oracle |
| 14.1 | ISS missed SPM and queue races | Tracked per window, both directions, with negative controls |
| 14.3 | 6 mixes instead of all pairs | All 66 pairs, compared bit for bit with solo runs |
| 14.3 | Switch at every boundary approximated | QUANTUM sweep, one run per boundary |
| 14.3 | Thrashing competitor not tested | `test_mt.py --thrash` |
| 14.4 | Window assertion covered compute SPM only | Also control SPM, and all L1 traffic |
| 14.4 | Protocol counters printed, not enforced | The testbench fails the run |
| 14.4, M8 | Measurements not done | `sw/eval.py`, results in [evaluation.md](evaluation.md) |

## Spec and code disagreements, reconciled in v0.3

| Spec | Disagreement | Resolution |
|---|---|---|
| 3.2 | `WCB_ENTRIES` 8 in the README, 32 in spec and RTL | 32, README corrected |
| 5.5 | FWD with SOUT unspecified | Illegal, written down |
| 5.8 | Holding register described, none built | Spec describes what exists: same behavior, less state |
| 5.9 | Odd PACK16 tail with WR_LEN unmet | Program error, watchdog catches it |
| 6.4 | HALT with stream work outstanding unspecified | HALT cancels it |
| 7.2 | HS count 0 "does nothing", but 11.5 needs the header | Header still goes out |
| 10.3 | Bad descriptor, SPM_SIZE 0, IMG_ADDR alignment unspecified | Written down |
| 11.5 | ARG4 and the I32 row store missing | Written down |
| 13.2 | "Every register has a reset value" | **Your call, see below** |

## One decision for you

Spec 13.2 said every register has a reset value. The RTL resets control state but not data registers or
flop arrays used as memories, which is the normal practice: a synchronous reset on a data bit costs a
gate per bit for nothing. I changed the rule to match the RTL, and added a regression run that starts all
unreset state at random values, so the claim is tested, not just asserted. If you want the literal rule
back, that means adding reset to 53597 of the 72562 flops at 4 PEs, and the physical setup pays for it.

## Traceability

| Section | Topic | RTL | Checked by |
|---|---|---|---|
| 3.2 | Parameters | `gmt_pkg` | `test_params.py`: every limit in the Legal column, N_PE 4 to 64, N_CTX 1 to 4 |
| 4.1, 4.2 | Formats, KMODE | `gmt_alu`, `gmt_mul`, `gmt_cu` | `tb_alu.sv`, `test_random.py` |
| 4.3 | Integer rules | `gmt_alu`, `gmt_mul` | `tb_alu.sv` across SAT and QSHIFT |
| 4.4 | FP16 rules | `gmt_f16_add`, `gmt_f16_mul`, `gmt_alu` | `tb/f16` 1e8 pairs, NumPy, `tb_alu.sv` for flags |
| 5.1, 5.2 | Datapath, bundles | `gmt_pe`, `gmt_comp_ctrl` | `test_trace.py`, `test_random.py` |
| 5.3, 5.4 | CU, operations | `gmt_cu`, `gmt_alu`, `gmt_slot_dec` | `test_random.py`: all operations, positions, formats |
| 5.5 | Operands | `gmt_comp_ctrl`, `gmt_slot_dec` | `test_random.py`, garbage in unused fields |
| 5.6 | LUT | `gmt_lut`, `gmt_cu` | All kernels, `test_random.py` |
| 5.7 | Pipeline, hazards | `gmt_comp_ctrl` | `test_random.py`, `test_trace.py` |
| 5.8 | Gather | `gmt_gather`, `gmt_comp_ctrl` | Policy, `test_random.py` |
| 5.9 | SQ port | `gmt_sq` | Policy, POA, `test_host.py`, `test_random.py` |
| 6.1 to 6.5 | Control ISA | `gmt_ctrl_core`, `gmt_pe`, `gmt_ac` | All kernels, `test_random.py`, fault tests |
| 6.6 | Engine synchronization | ISS | Race tracking, negative controls in `test_iss.py` |
| 7.1 to 7.4 | Array, streams, barrier | `gmt_pe_array`, `gmt_hs_ts`, `gmt_top` | All kernels |
| 7.5 | Deadlock | `gmt_sched` watchdog | `test_rtl.py` WATCHDOG |
| 7.6 | Parameters to PEs | Programs | All kernels |
| 8.2 | SPM windows | `gmt_spm_map`, `gmt_spm` | Faults, N_CTX 1, 2, 4, exclusive mode in `test_misc.py` |
| 8.3 to 8.5 | L1 | `gmt_l1`, `gmt_l1_bank`, `gmt_l1_wcb` | `tb/l1` with negative controls, system assertions |
| 8.6 | Prefetch | `gmt_hs_ts`, `gmt_sq` | `test_perf.py`, `eval.py lookahead` |
| 8.7 | AXI | `gmt_axi_m` | Random latency and stalls, 4 KB check, `test_host.py` errors |
| 8.8 | Ordering | L1, `gmt_ac`, `gmt_sched` | `tb/l1`, kernels, `test_host.py` KEEP_L1 |
| 9.2 to 9.5 | Contexts, switching | `gmt_sched`, banked state everywhere | `test_mt.py`, assertions |
| 9.6 | Program switching | `gmt_loader` | `test_host.py` residency, `test_mt.py` |
| 9.8 | Faults, watchdog | `gmt_sched` | `test_rtl.py` (8 cases), `test_host.py` (AXI errors) |
| 10.1, 10.2 | Ports, CSRs | `gmt_top`, `gmt_csr` | `test_host.py`, `test_misc.py` |
| 10.3 to 10.6 | Descriptor, image, status | `gmt_loader`, `gmt_sched` | All system tests, `test_host.py` |
| 11.2 to 11.6 | Kernels | `sw/kernels/` | Golden, ISS, RTL at 4 and 16 PEs |
| 13.1, 13.2 | Hierarchy, coding rules | All | Read against the spec, grep |
| 13.3 | Tools | `Makefile`, `tb/synth.ys` | `run_all.sh` |
| 13.5 | Closure rules | All | Rules met as written. Closure itself not attempted |
| 14.2 | Conformance vectors | Programs | `test_iss.py`, `test_rtl.py` |
| 14.3 | Multithreading | `gmt_sched` | `test_mt.py` |
| 14.4 | Assertions | Under `GMT_ASSERT` | On in every system simulation |

## Not done

- **M9, physical closure.** No library, constraints, or clock target. Yosys reaches generic gates.
- **Spec 12.2.** Policy Evaluation runs 1.24x to 1.54x the model's sweep time. Results are exact. See
  [evaluation.md](evaluation.md).
- **Spec 12.3.** Multithreading gains 1.00x to 1.06x on the measured mixes. It works, and never hurts, but
  the spec's example of 2x needs a workload whose misses prefetch cannot hide.
- **Arbiters have no leaf test.** They are inline in `gmt_l1`, `gmt_pe_array`, and `gmt_axi_m`. The L1
  bench's `hung=0` and the system tests cover them.
