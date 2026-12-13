# 64 PEs: clock and run time

Status: branch `rtl/split-e1`, not committed | Measured 2026-12-01 | Detail: `e1-split-results.md`,
Sections 5.10 to 5.14

**Summary.** At 64 PEs, the target device, the chip clocks at 483 MHz with RVT (2068.5 ps) and 545 MHz
with SLVT (1833.4 ps). The L1 sets both, through its store path; the PE is at 1959.0 and 1645.1 ps.
`main` runs at 215 and 244 MHz. The branch takes 3.9% more cycles, so run time is 0.46 of `main`
(2.17x RVT, 2.16x SLVT), geomean over seven kernels. These are block timings on ASAP7 TT with Yosys
and no ABC.

Tags follow `spec.md`: [Certain] read from a report or a run, [Likely] strong inference, [Guessing] an
estimate. All [Certain] unless tagged.

## Clock by block

`-noshare`, Kogge-Stone adders, liberty timing, each block with zero input and output delay. The
figure is the worst path ending at a register.

| Block | RVT | SLVT | Slowest path |
|---|---|---|---|
| `gmt_l1` behind its request slices | 2068.5 ps, 483 MHz | 1833.4 ps, 545 MHz | Store pick, WCB match, bank accept, ready back to the slice |
| `gmt_pe` | 1959.0 ps, 510 MHz | 1645.1 ps, 608 MHz | From `cur_ctx_i`, through the SQ's head data, into compute issue |
| `gmt_pe`, register to register | 1896.8 ps, 527 MHz | 1629.7 ps, 614 MHz | E1b: WB bypass into an FP16 add |
| `gmt_ac` | 1510.3 ps | not timed | |
| `gmt_l1_wcb`, inside the L1 | 1408.9 ps | not timed | |
| `gmt_sched` | 833.4 ps | not timed | |
| `main`, `gmt_pe` | 4655.8 ps, 215 MHz | 4106.1 ps, 244 MHz | |

- `cur_ctx_i` comes from a flop in `gmt_pe_array` and flips only with every pipeline empty and frozen,
  which an assertion checks. [Likely] A real flow could treat that path as multicycle, which would put
  the PE at its register-to-register figure.

## How it got here

RVT, 64 PEs, worst path into a register in ps. Section numbers are in `e1-split-results.md`.

| Step | `gmt_pe` | `gmt_l1` | Section |
|---|---|---|---|
| `main` | 4655.8 | not timed | |
| E1 split, FP16 adder trees, SPM priority, E1b and issue fixes | 2298.5 | not timed (3860.3 at 16 PEs) | 5.6 to 5.9 |
| L1 write path as trees | 2298.5 | 2293.0 | 5.10 |
| Round-robin pointer masks registered | 2298.5 | 2148.7 | 5.10 |
| Register slices on the L1 request ports | 2298.5 | 2133.4 | 5.11 |
| SQ slot state written per slot | 2125.6 | 2133.4 | 5.12 |
| RF writes decoded per register | 1959.0 | 2133.4 | 5.12 |
| L1 bank valid and PLRU writes decoded | 1959.0 | 2077.3 | 5.13 |
| L1 bank MSHR searches and writes decoded | 1959.0 | 2068.5 | 5.14 |

- The PE times the same at 16 and 64 PEs: `N_PE` only sets the width of `pe_id`.
- The request slices also removed the one known path across blocks: a request and its ready formed one
  combinational loop from the SQ through `gmt_pe_array` and the L1 and back, 1768.6 ps inside the L1
  alone. Behind the slices, the L1 has no input-to-output path.
- Every step but the slices is proved equal to what it replaced, so it changes no cycle count.

## Cycles and run time

`sw/eval.py kernels` at `N_PE = 64`, L2 latency 200. Run time is cycles times the clock, in
microseconds: 2068.5 ps (RVT) and 1833.4 ps (SLVT) for the branch, `main`'s PE clock for `main`.

| Kernel | `main` cycles | Branch cycles | Change | RVT: `main` -> branch | SLVT: `main` -> branch |
|---|---|---|---|---|---|
| nussinov | 40963 | 43321 | +5.8% | 190.7 -> 89.6 (0.47) | 168.2 -> 79.4 (0.47) |
| policy F16 | 18493 | 18889 | +2.1% | 86.1 -> 39.1 (0.45) | 75.9 -> 34.6 (0.46) |
| policy I32 | 13063 | 13278 | +1.6% | 60.8 -> 27.5 (0.45) | 53.6 -> 24.3 (0.45) |
| bsw | 18590 | 18909 | +1.7% | 86.6 -> 39.1 (0.45) | 76.3 -> 34.7 (0.45) |
| pairhmm | 33279 | 33608 | +1.0% | 154.9 -> 69.5 (0.45) | 136.6 -> 61.6 (0.45) |
| chain | 497910 | 575345 | +15.6% | 2318.2 -> 1190.1 (0.51) | 2044.5 -> 1054.8 (0.52) |
| poa | 113292 | 113497 | +0.2% | 527.5 -> 234.8 (0.45) | 465.2 -> 208.1 (0.45) |
| Geomean | | | +3.9% | 0.462 (2.17x) | 0.464 (2.16x) |

- Almost all the extra cycles are the E1 split's: Chain and Nussinov are latency-bound. The request
  slices add +0.04% (geomean).
- `main`'s times use its PE clock. Its L1 at 64 PEs was never timed: its WCB searches are chains as long
  as the entry count, which goes from 32 to 128. [Likely] `main` is slower than its PE clock there, so
  these ratios favor `main`.

## What limits next

- **L1, 2068.5 ps (RVT) and 1833.4 ps (SLVT): the store path.** In one cycle: the request slice's
  output, the store pick, the request mux, the WCB line match over 128 entries, `ins_ready`, the bank's
  store accept, its read grant (`sel_rt`), the L1's `req_ready_o`, and back into the slice. This is
  logic the RTL asks for, not a Yosys chain, so shortening it changes behavior: for example, register
  `ins_ready`, or let a bank decide its read grant without waiting on the store accept. [Guessing] Either
  costs a little store or read throughput.
- **PE, 1959.0 ps (RVT).** The `cur_ctx_i` path above, then E1b at 1896.8 ps.

## Caveats

- Only blocks were timed, each with zero input and output delay. Paths across blocks are unchecked
  beyond the request loop the slices broke.
- Yosys without ABC builds what the RTL says, with no restructuring, so these clocks are pessimistic.
  ABC runs for hours or crashes on this setup (`e1-split-results.md`, Section 5.5).

## Checks behind these numbers

- Every change made only for timing is proved equal to what it replaced: a Yosys SAT miter or Yosys
  sequential equivalence (`equiv_simple`, `equiv_induct`), each kind checked with a mutant that it
  caught.
- The request slices change behavior by a cycle per request. With them, and a fix to the AC they
  exposed (`e1-split-results.md` Section 4), the full regression (`run_all.sh`, `SKIP_SYNTH=1`) passes:
  the same 24 sections and 42 checks as before. It passes again after every later change, and the
  16-PE kernel cycle counts are identical before and after each of them.

## Reproduce

```sh
export ASAP7_SC=<asap7sc6t_26 checkout> ASAP7_SRAM=<asap7_sram_0p0 checkout>
MAPPER=yosys N_PE=64 SYNTH_OPTS="-noshare -extra-map +/choices/kogge-stone.v" TAG=p64 syn/asap7/run.sh gmt_pe
MAPPER=yosys N_PE=64 VT=SLVT SYNTH_OPTS="-noshare -extra-map +/choices/kogge-stone.v" TAG=p64 syn/asap7/run.sh gmt_pe
MAPPER=yosys N_PE=64 SYNTH_OPTS="-noshare -extra-map +/choices/kogge-stone.v" TAG=p64 syn/asap7/run.sh gmt_l1
GMT_EVAL_PE=64 /opt/homebrew/bin/python3.11 sw/eval.py kernels policy
```

The L1 behind its slices was timed through a scratch wrapper, not committed, that instantiates
`gmt_l1_inq` and `gmt_l1` as `gmt_top` does. Timing `gmt_l1` alone gives about the same
register-to-register figure, but shows the request loop as an input-to-output path.
