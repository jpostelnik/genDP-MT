# gmt_axi_m.sv

The AXI4 master. It arbitrates the read clients (banks, loader) and write clients (WCB, loader), assigns
IDs, and routes responses back. Runs from `rst_b`, and quiesces during SOFT_RESET.

- **Spec:** 8.7, 13.5.
- **Instantiated by:** `gmt_top`. **Instantiates:** `gmt_skid` on all five channels.

## Read path

- **AR:** round robin over `N_RDC` clients. The client number is the AXI ID.
- **R:** demultiplexed by ID. All clients see `r_data_o`, and only the addressed one sees `r_valid_o`.

## Write path

- **AW:** round robin over 2 clients. Winning locks the W channel to that client (`w_lock`, `w_own`), so
  W data follows its AW in order and bursts never interleave.
- **B:** `b_id[0]` picks the client. `b_valid_o` is one bit per client.

## Quiesce

`quiesce_i` is high while the core is in reset, and `quiet_o` says when it can leave:

- New AR and AW stop.
- R and B responses are swallowed.
- A W burst cut short by the reset is finished with empty strobes, using `fill_left`, because AXI
  cannot abandon a burst.
- `rd_out`, `wr_out` count transactions in flight. `quiet_o` is true when both are 0 and W is unlocked.

## Watch out for

- This block resets from `rst_b`, not `rst_core`. That is what lets it track traffic through a soft reset.
- `b_err_o` and `r_err_o` test `resp[1]`, which covers SLVERR and DECERR.
- The skid slices add a cycle each way. All AXI outputs are registered, per spec 13.5.

**Tested by:** every system test. `tb/tb_top.cpp` fails a run on any 4 KB crossing. `sw/test_misc.py`
runs SOFT_RESET mid-task under random AXI latency.
