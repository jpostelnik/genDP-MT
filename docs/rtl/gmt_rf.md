# gmt_rf.sv

The banked register file: 32 words per context, 13 read and 3 write ports.

- **Spec:** 5.1, 9.2.
- **Instantiated by:** `gmt_pe`.

## Ports

| Port | Use |
|---|---|
| `raddr_i`, `rdata_o` | 12 reads for the CUs |
| `we_i`, `waddr_i`, `wdata_i` | 2 writes for the CUs |
| `c_raddr_i`, `c_rdata_o`, `c_we_i`, `c_waddr_i`, `c_wdata_i` | 1 read and 1 write for the control engine |

## How it works

Flops, not SRAM, since no SRAM has that many ports. Reads select the active context first, then the
register, as spec 13.5 recommends: banking behind the read ports would double the multiplexers. Writes
go to `cur_ctx_i` only. A write in the same cycle from CU1 wins over CU0, which wins over control. The
spec makes those programs illegal.

`ctx_clear_i` zeroes one context's bank.

Writes are decoded per register. As three indexed writes they became shifters chained in program
order, with the control engine's write, late from its commit, at the head: the PE's slowest path once
the SQ's was fixed. Each register now picks control (if its hit is not masked by a CU hit), else CU1,
else CU0, so the late control hit drives only the last select. A Yosys equivalence check proves it
equal at 1, 2, and 4 contexts.

**Tested by:** all programs.
