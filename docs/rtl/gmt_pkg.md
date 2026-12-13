# gmt_pkg.sv

The package every other file imports: configuration parameters, encodings, and shared types.

- **Spec:** 3.2 parameters, 4.1 formats, 4.2 KMODE, 5.2 slots, 5.4 operations, 5.5 operands, 6.4
  operations, 6.5 locators, 9.8 faults, 10.2 context states.

## Contents

| Group | Items |
|---|---|
| Configuration | `N_PE`, `N_CTX`, `N_SLICE`, `L1_*`, `MSHR_PER_BANK`, `WCB_ENTRIES`, `HS_*`, `SQ_*`, `SPM_BANK_WORDS`, `LINK_DEPTH`, `LOOP_WORDS`, and the rest of the spec 3.2 table |
| Slices | `SL_PE = N_PE / N_SLICE`, `SL_BANK`, `NG_CTX = N_SLICE * N_CTX` contexts in all, `GCTX_W` (spec/batched.md) |
| Derived widths | `CTX_W`, `PE_W`, `BANK_B`, `BANK_W`, `SET_W`, `L1_TAG_W`, `WAY_W`, `LINE_W`, and FIFO pointer widths |
| L1 requesters | `N_REQ = N_BANK + 2 * N_SLICE`. Group ports come first, then slice `s`'s HS (and AC) at `N_BANK + 2s` and its TS at `N_BANK + 2s + 1` |
| AXI | `AXI_ID_W`, `N_RDC` read clients. Read IDs: bank number, then the loader. Write IDs: 0 WCB, 1 loader |
| Encodings | `FMT_*`, `OP_*` compute operations, `A_*` operand addresses, `C_*` control operations, `L_*` locators, `F_*` fault codes, `CS_*` context states |
| Types | `kmode_t`, `slot_t`, `mv_t`, `l1_req_t`, `l1_rsp_t`, `ctx_t` (a context within a slice), `gctx_t` (a global context, `s * N_CTX + c`), and the FSM enums `sw_e`, `ld_e` |

## Overriding parameters

Each configuration parameter has a macro: `-DGMT_N_PE=4`, `-DGMT_L1_WAYS=8`, and so on. The macro sets
the default at the top of the file, and the `parameter` reads it. Package parameters cannot be set from
a module instance, so this is the only way to change them without editing the file.

```bash
make sim PE=4 VAR=w8 DEFS=-DGMT_L1_WAYS=8
```

## Watch out for

- `N_SLICE` defaults to `min(4, 8 / N_CTX)` from 16 PEs up, else 1: `NG_CTX` may not pass 8, the
  width of IRQ_STATUS's DONE and FAULT fields. `-DGMT_N_SLICE=1` builds the unsliced array.
- L1 requests, responses, CSRs, and status carry `gctx_t`. Each module converts with its own `gctx`
  and `lctx` functions: Yosys cannot call package functions.

- `BANK_B` and `BANK_W` differ on purpose. At `N_BANK = 1` the address has 0 bank bits, but a signal
  still needs width 1.
- `L1_REQ_W`, `L1_RSP_W`, and `SLOT_W` must match their structs. Ports carry them as plain vectors,
  because Yosys does not accept arrays of structs.
- Some parameters are not read anywhere (`T_TAIL`, `AXI_DATA_W`, `ADDR_W`, `L1_LINE_BYTES`). They are
  here because spec 3.2 requires them, and `gmt_lint.vlt` waives the warning.

**Tested by:** everything. `sw/test_params.py` builds the legal values of each parameter.
