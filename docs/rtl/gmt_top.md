# gmt_top.sv

The top level. It wires the blocks together and owns three small pieces of logic: the reset tree, head
and tail routing, and the requester list for L1.

- **Spec:** 3.1, 7.3, 10.1, 13.5.
- **Instantiates:** `gmt_csr`, `gmt_loader`, `gmt_sched`, `gmt_pe_array`, `gmt_loop_fifo`, `gmt_hs_ts`,
  `gmt_ac` (the last three once per slice, in `g_sl`), `gmt_l1_inq`, `gmt_l1`, `gmt_axi_m`.

## Slices

`g_sl` builds each slice's loop FIFO, head and tail routing, stream engines, and AC (spec/batched.md).
Each takes its slice's `N_CTX` contexts out of the global arrays (`x[s * N_CTX +: N_CTX]`) and its
slice's `freeze_t[s]`, `cur_t[s]`. HS and TS requests leave with the slice's global context, and
responses come back as the context within the slice (`hs_rsp_c`).

`g_pev` drives the PE array's per-slice context inputs (clear, cancel, loader write enables, KMODE,
SPM and memory windows). Split, slice `s` gets its own contexts; joined, every slice gets slice 0's,
since every PE then runs slice 0's task. A joined slice other than 0 still has its AC and stream
engines, idle and frozen.

The single-context outputs the testbench and status use (`ac_pc`, `res0`, `res1`, `resc`, `fp`,
`ts_idle`) are the per-slice arrays, flattened in global context order.

## Ports

| Port | Meaning |
|---|---|
| `clk_i`, `rst_ni` | One clock, active-low synchronous reset |
| `s_axil_*` | AXI4-Lite CSR slave |
| `m_axi_*` | AXI4 master to L2, 128-bit |
| `irq_o` | Level interrupt |
| `dbg_assert_o`, `dbg_swlat_o` | For the testbench: rule O1 to O3 violations, freeze, switch latency. Registered |

## Reset tree

| Signal | Stages after `rst_ni` | Resets |
|---|---|---|
| `rst_b` | 1 | `gmt_csr`, `gmt_axi_m`, the tree itself |
| `rst_core` | 3 | Everything else |

`rst_ni` feeds exactly one flop, as spec 13.5 asks. SOFT_RESET drops `rst_core` only, and `soft_hold`
keeps it down until `gmt_axi_m` reports AXI quiet, so a late response cannot reach new work. CSRs and
AXI stay alive through it, so the write that asked for the reset still completes.

## Head and tail routing

- Per slice. `head_loop`, `tail_loop` are LINKCFG of the slice's running context (`linkcfg[s]`, at
  module scope because Yosys cannot index a two-dimensional array declared inside a generate block).
- `auto_head` moves a word from the loop FIFO to PE0. `auto_tail` moves one from the tail to the loop FIFO.
- `head_push` is the OR of three sources. AC pushes win, then HS, and `auto_head` is exclusive with both
  because the AC faults on HEAD use in loop mode.
- AC loop FIFO pushes lose to `auto_tail`: the AC sees `lp_in_r && !auto_tail`.

## L1 requesters

Group ports first, then each slice's `hs_req` and `ts_req`, in slice order. The AC does not have its own requester. It shares HS
through `gmt_hs_ts`, and response tag bit 4 tells the two apart (`hs_is_ac`).

Requests pass through `gmt_l1_inq`, a register slice per requester, before `gmt_l1`. What the slices
hold is ORed into the status the scheduler sees: reads into `rd_busy`, stores into `wcb_busy`. Stores
also go to `gmt_ac` (`l1_inq_st_i`) for SYNC and PEWAIT. The window assertion checks requests where
they enter the slices.

## Assertions

Under `GMT_ASSERT`: the loader never writes the running context's banks, and every demand access or
store reaching L1 lies inside its context's memory window.

**Tested by:** every system test. `sw/test_host.py` covers SOFT_RESET and the reset tree.
