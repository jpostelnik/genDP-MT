# gmt_pe.sv

One processing element: mostly wiring between the compute engine, the control engine, and their shared
state. The logic here is the control engine's environment and the status signals.

- **Spec:** 5, 6.5, 7.4.
- **Instantiated by:** `gmt_pe_array`. **Instantiates:** `gmt_link_fifo`, `gmt_sq`, `gmt_rf`, `gmt_spm`,
  `gmt_lut`, `gmt_cu` (x 2), `gmt_comp_ctrl`, `gmt_ctrl_core`, `gmt_spm_map` (x 3).

## Ports

| Group | Signals |
|---|---|
| Global | `split_i`, `pe_id_i`, `cur_ctx_nx_i`, `freeze_i`, `ctx_clear_i`, `ctx_cancel_i`, `kmode_i`, windows |
| Image load | `ld_ctrl_we_i`, `ld_comp_we_i`, `ld_lut_we_i`, `ld_addr_i`, `ld_data_i` |
| PESTART | `start_i`, `start_ctx_i`, `start_pc_i` |
| Links | `li_*` producer side of this PE's input, `lo_*` toward the next PE |
| L1 | `req_*`, `rsp_*`, through the group port |
| Status | `issued_o`, `bundle_o`, `pipe_empty_o`, `ctrl_halted_o`, `idle_o`, `fault_*_o`, `fp_o` |

`cur_ctx_nx_i` is the running context one cycle ahead, the first stage of the array's tree. The PE
registers it as `cur_ctx`, the second stage, which drives every context select inside it, so the
fan-out starts at a flop here and the block run times it as a register-to-register path.

## What lives here

**MV environment.** For the control core: sources (RF, LINK, SQ, PECSR), destinations (RF, ARF, LUT, SPM,
LINK, SQ, SQCFG), and the memory read path for SPM and LUT, which take one cycle and are acknowledged
through `k_rd_q`. PECSR 0 is `pe_id_i`; the others read the chain length, `SL_PE` with `split_i` set
and `N_PE` otherwise, so a kernel sizes itself to its slice.

**Sharing.** Both engines use the same link, SQ, RF, SPM, and LUT.

- Link-in and SQ pops are the OR of the two engines. Spec 6.6 makes concurrent use a program bug.
- SPM: compute writes (WB) win, then the control engine, then compute reads. `k_spm_use` stops
  compute reads in a cycle the control engine wants to read SPM (`mrd_want`) or is ready to write it
  (`k_go`), and only a compute write holds the control engine (`dst_rdy`, `k_spm_gnt`). `dst_go` is
  `dst_rdy` with SPM counted as ready, so `k_go` does not wait on the MV address and its bank.
- LUT: a control access stalls compute lookups that cycle (`lut_gnt`, from `mrd_want`, which skips the
  legality check).

**Link-out.** Pushes from compute (at WB) and from control share `lo_push_o`, and each reserves a credit.

**CSET and CWAIT.** CSET commits only with the block idle (`active_cur`). CWAIT also waits for the
pipeline to empty. `snap` passes `a8` to `a15` to the compute engine.

**Window checks.** MV addresses go through `gmt_spm_map`, LUT addresses are bounded, and SQ lengths are
checked when RD_LEN or WR_LEN is written. WR_LEN counts values, so with PACK16 the check uses half.

**FP flags.** Sticky, banked, OR of both CUs.

**Idle.** `idle_o[c]` is the spec 7.4 condition: halted, block idle, write queue empty, and for the
running context, an empty pipeline.

## Assertions and trace

`GMT_ASSERT`: a committed control SPM access is inside the window. `GMT_TRACE`: prints CSET snapshots.

**Tested by:** every system test.
