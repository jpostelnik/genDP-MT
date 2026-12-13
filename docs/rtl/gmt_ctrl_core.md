# gmt_ctrl_core.sv

The control engine: two-slot bundles, one PC, the ARF, and per-context instruction banks. The same module
runs on every PE and on the AC. Everything specific to one environment comes through the MV interface.

- **Spec:** 6.1 to 6.5.
- **Instantiated by:** `gmt_ac` (`IS_AC = 1`), `gmt_pe` (`IS_AC = 0`).
  **Instantiates:** `gmt_sram_1rw`, one instruction bank per context.

## Interface to the environment

| Signals | Meaning |
|---|---|
| `mv0_o`, `mv1_o` | The two slots as MV views: source, destination, memory address, `rreg`, `half`, `fwd` |
| `src_data_i`, `src_rdy_i` | Non-memory source data and readiness, per slot |
| `dst_rdy_i` | Destination can take a word, per slot |
| `mrd_*` | Memory source read: request, locator, address, ack, data |
| `sp_op_o`, `sp_imm_o`, `sp_rdy_i` | Slot 0 operation for the environment, and whether it can go |
| `env_illegal_i`, `env_window_i`, `env_comp_i` | Environment fault requests |
| `commit_o` | The whole bundle retires this cycle |
| `go_o` | Commit without its slow parts: the legality and environment checks, and an SPM destination's readiness (`dst_go_i` in place of `dst_rdy_i`). `gmt_pe` uses it to stop compute SPM reads; yielding in a cycle that faults, or whose SPM write waits on a compute write, costs nothing |
| `dst_go_i` | `dst_rdy_i` with an SPM destination counted as ready, so `go_o` never waits on the MV address and its bank |
| `mrd_want_o` | `mrd_req_o` without the legality check, for the LUT grant and the compute SPM yield |

## How a bundle runs

Issue is atomic. `commit_o` needs every source and destination ready, and any blocking slot 0 operation
ready. Only then does anything change. Memory-source reads are collected first into `hold_d`, because
SPM, LUT, and MEM take cycles. They are not architectural, so a freeze throws them away and the bundle
re-reads them later.

Both slots read ARF values from before the bundle. If both write one register, the slot 1 write lands
last, and MV writes last of all. The writes are decoded per register, in that order, rather than written
through dynamic indices, which Yosys builds as a shifter over the whole bank per write; a Yosys
equivalence check proves the two forms equal.

## Legality

`op_ok`, `src_ok_loc`, `dst_ok_loc`, and `slot0_only` encode the spec's tables by `IS_AC`. `illegal`
adds the per-bundle limits of spec 6.1: one RF read, one RF write, one SPM access, one pop per queue, and
one push per link. An illegal bundle never commits: `fault_o` stays high until `gmt_sched` stops it.

## PC and fetch

`fetch_a` runs a cycle ahead of the PC, and the instruction SRAM read gives `ir` next cycle. A taken
branch or a PESTART drops `fet_ok` for one cycle, the 1 extra cycle of spec 6.1. `rep_left`, `rep_act`
implement REP by holding the PC for the next bundle.

A count of 0 skips the next bundle (`rep_skip`).

## Watch out for

- An MV with an ARF destination is normally always ready. An MV that also forwards a link word is not:
  it must wait for a link-out credit. `d_ok` handles that case.
- `pend1` picks which slot's memory read goes first. Slot 0 goes first if it needs one.
- `halted` resets to 1 for PEs, which wait for PESTART. After `ctx_clear` the AC runs from PC 0.

**Tested by:** all reference programs, `sw/test_trace.py` (CSET snapshots against the ISS), `sw/test_random.py`.
