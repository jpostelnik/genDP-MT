# gmt_spm.sv

The scratchpad: two single-port banks with lane write enables, and the arbitration between compute and
control. Windowing happens in the callers, through `gmt_spm_map`.

- **Spec:** 8.2.
- **Instantiated by:** `gmt_pe`. **Instantiates:** `gmt_sram_1rw`, two.

## Ports

| Group | Signals |
|---|---|
| Compute, per bank | `c_en_i`, `c_we_i`, `c_mask_i`, `c_addr_i`, `c_wdata_i` |
| Read data, per bank | `q_o` |
| Control | `k_req_i`, `k_we_i`, `k_bank_i`, `k_mask_i`, `k_addr_i`, `k_wdata_i`, `k_gnt_o` |

## Arbitration

Compute writes win, since WB never stalls. The control engine wins over compute reads: `gmt_pe` tells
the compute engine not to read SPM (`k_spm_i`) in a cycle the control engine uses it, so `k_gnt_o`
depends only on compute writes (`c_we_i`), never on compute issue. When compute won every access, the
grant waited on compute decode, gather address, and issue, and the control engine's commit waited on
the grant: one 3.4 ns combinational path on ASAP7 (`spec/e1-split-results.md`, Section 5.7).

`GMT_ASSERT` stops simulation if compute and control use one bank in one cycle.

`mask` is per 16-bit lane. Hardware does not clear SPM: a read of a never-written word returns unknown
data, and reference programs zero their windows or write before reading.

**Tested by:** all programs.
