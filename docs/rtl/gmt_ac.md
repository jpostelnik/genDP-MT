# gmt_ac.sv

The array controller: one instance that runs each task's top-level program. A `gmt_ctrl_core` plus the
AC's environment: head and tail, loop FIFO, stream engines, memory, and the ACSR registers.

- **Spec:** 3.1, 6.4 to 6.6, 7.2 to 7.6.
- **Instantiated by:** `gmt_top`. **Instantiates:** `gmt_ctrl_core` with `IS_AC = 1`.

## What it adds to the control core

| Concern | How |
|---|---|
| MV sources | TAIL, LOOP, ACSR through `src_data`, `src_rdy`. MEM through the core's memory read path |
| MV destinations | HEAD, LOOP, MEM, ACSR through `dst_rdy` and the push signals |
| Blocking operations | `sp_rdy` for SYNC, PESTART, PEWAIT, HS, TS |
| Illegal and window checks | `env_illegal`, `env_window`, which the core turns into faults |
| Banked state | LINKCFG, RESULT0, RESULT1, RESULT_CODE, read state |

## Rules it enforces

- `MV HEAD` waits for all HS descriptors to finish, and for a head credit (spec 7.2).
- `MV ... TAIL` waits until all TS descriptors finish.
- HS or `MV HEAD` with `HEAD_LOOP` set is ILLEGAL_CTRL, and likewise TS or `MV TAIL` with `TAIL_LOOP`.
- A write to an ACSR other than 8 to 11 is ILLEGAL_CTRL.
- MEM, HS, and TS addresses are checked against the memory window. WINDOW is raised at issue or enqueue.

## Memory port

MEM goes to L1 through the HS requester (`m_valid_o`, `m_req_o`), with tag bit 4 marking it as AC traffic.

- **Stores** use one buffer, `st_v`. A later store waits, and SYNC waits for it to empty. `half` becomes
  byte enables.
- **No read for a faulting access.** A MEM read whose address fails the window check is not offered,
  since the fault comes from the same cycle's check and a ready requester slice would take it.
- **SYNC and PEWAIT** also wait for `l1_inq_st_i[ctx]` to clear: a store in an L1 request slice
  (`gmt_l1_inq`) has left its requester but is not yet accepted by L1 (spec 8.8).
- **Reads** fetch a 16-byte beat. `rp_pend`, `rv`, `rv_d`, `rsel` are per context, so a read survives a
  switch: a response lands in its own context's slot.

## Barrier guard

`bar_wait` holds PESTART and PEWAIT for 6 cycles after a PESTART. Status from the PEs comes back through
registered trees, so without it PEWAIT could see "all idle" from before the PEs started.

## Watch out for

- ACSR 7 (`N_PE`) reads `SL_PE` with `split_i` set. Memory requests leave with the context within the slice; `gmt_top` adds the slice.

- `halt_o` and `yield_o` are commit pulses. `gmt_sched` handles the case where one races the freeze.
- The AC has no RF, SPM, or LUT locators. Those MVs fault in the core.

**Tested by:** all reference programs, `sw/test_random.py` (LOOP, `half`, REP on the AC), `sw/test_rtl.py`
(fault cases).
