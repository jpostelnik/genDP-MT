# gmt_lut.sv

The lookup table: 256 entries of 16 bits per context, in two copies, so each CU gets one read per cycle.

- **Spec:** 5.6, 6.5.
- **Instantiated by:** `gmt_pe`. **Instantiates:** `gmt_sram_1rw`, `2 * N_CTX`.

## Ports

| Group | Signals |
|---|---|
| CUs | `cu_req_i`, `cu_addr_i`, `cu_q_o`, one per copy |
| Control | `k_req_i`, `k_we_i`, `k_addr_i`, `k_wdata_i` |
| Loader | `ld_we_i` per context, `ld_addr_i`, `ld_data_i` |

## Priority

Loader, then control, then CU. The loader only writes a context that is not running. A control write
goes to both copies, and a control read uses copy 0, with its data on `cu_q_o[0]`. `gmt_pe` lowers
`lut_gnt` so CUs hold during a control access, as spec 6.5 says.

**Regions:** MATCH 0 to 63, LOG2 64 to 127, LOGSUM 128 to 255. The index logic is in `gmt_cu`.

**Tested by:** Nussinov, BSW, POA (MATCH), PairHMM (MATCH, LOGSUM), Chain (LOG2), `sw/test_random.py`
(MV LUT read and write).
