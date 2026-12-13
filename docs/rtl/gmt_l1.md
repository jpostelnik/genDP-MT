# gmt_l1.sv

The L1 cache shell: the crossbar in front of the banks, the store arbiter, and per-context status.

- **Spec:** 8.3 to 8.5.
- **Instantiated by:** `gmt_top`. **Instantiates:** `gmt_l1_bank` (x `N_BANK`), `gmt_l1_wcb`, `gmt_rr_pick`,
  `gmt_popcnt`.

## Ports

| Group | Signals |
|---|---|
| Requesters | `req_valid_i`, `req_i`, `req_ready_o`, `rsp_valid_o`, `rsp_o`, one each per requester |
| Control | `waymask_i` per context, `inval_i`, `drain_i` per context |
| Status | `dm_any_o`, `rd_busy_o`, `wcb_busy_o`, `err_o`, `hit_o`, `miss_o`, `fill_o`, `wr_bytes_*` |
| AXI | One read client per bank, one write client for the WCB |

## Arbitration

- **Reads:** each bank has its own round robin over requesters addressing it, with demand before
  prefetch: one `gmt_rr_pick` over demand reads, one over prefetches, demand winning.
- **Stores:** one arbiter for the whole cache, so stores from different requesters enter the WCB one at
  a time. `st_here` passes the winner to its bank when the WCB has room (`ins_ready`).
- **Responses:** per requester, round robin over banks with a response waiting for it.

A store is accepted when its bank grants it. `st_acc` then fires both the bank and the WCB insert, so the
two stay in step.

Every arbiter is a `gmt_rr_pick`, with its pointer's mask in a register beside the pointer (`st_m`,
`m` per bank, `p_m` per requester). The winner's request or response goes through an AND-OR mux on its
one-hot select (`req_mux`, `rsp_mux`), so no select is encoded and decoded again. Each mux masks its
inputs and ORs them in a word-wide tree; written per bit, the same tree made Yosys's parse of this file
grow from 17 s at 16 PEs to over 13 hours at 64, since the module has no parameters and is elaborated
as it is read. The counts and ORs over banks are trees (`gmt_popcnt`, reductions).

The loops these replaced took `(rr + i) % N_REQ`, a divider, since `N_REQ` (then `N_BANK + 2`) is not a power
of 2, ahead of `N_REQ`-long priority chains. The store arbiter's path into the WCB was the L1's worst,
3860 ps at 16 PEs on ASAP7 without ABC, longer than any PE path (`spec/e1-split-results.md`,
Section 5.10).

## Status signals

| Signal | Meaning |
|---|---|
| `dm_any_o[c]` | Some MSHR holds a demand waiter of `c`. Drives Stall and Wake-up |
| `rd_busy_o[c]` | A read of `c` sits in a bank's S1 or retry queue, where no MSHR counts it yet |
| `wcb_busy_o[c]` | `c` has an open or queued entry, or a write with no B response |

**Tested by:** `tb/l1/`, randomized loads, stores, prefetches, invalidates, and AXI delays against a
shadow memory, with negative controls for O1 to O3. System tests cover the crossbar at all N_PE.
