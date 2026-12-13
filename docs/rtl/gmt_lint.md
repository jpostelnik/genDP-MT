# gmt_lint.vlt

Verilator lint waivers for `make lint`, which runs `verilator --lint-only -Wall` and must report zero
warnings (spec 13.3).

| Rule | Scope | Why |
|---|---|---|
| `IMPORTSTAR` | All | Yosys needs a file-scope package import, which Verilator warns about |
| `UNUSEDSIGNAL` | Messages starting "Bits of" | Instruction fields and address slices use part of a word. Wholly unused signals stay reported |
| `UNUSEDPARAM` | `gmt_pkg.sv` | Spec 3.2 lists parameters the design does not read directly |
| `DECLFILENAME` | `gmt_mul.sv`, `gmt_f16_mul.sv` | Each multiplier file keeps its two halves (E1a product, E1b round) beside the combined module |
| `PINCONNECTEMPTY` | `gmt_ac.sv`, `go_o` and `mrd_want_o` | The AC has no shared SPM or LUT port, so it leaves those control-core outputs open |
| `PINCONNECTEMPTY` | `gmt_l1_wcb.sv`, `idx_o` | Some WCB entry searches use only the one-hot output of a `gmt_ffs` tree |
| `PINCONNECTEMPTY` | `gmt_axi_m.sv`, `buf_*` | The AXI slices do not need to show their second entry |
| `PINCONNECTEMPTY` | `gmt_l1_bank.sv`, `idx_o` | The bank's free-waiter search uses only the one-hot output of its `gmt_ffs` tree |
| `PINCONNECTEMPTY` | `gmt_l1.sv`, `cur_o` | A bank's prefetch pick shares the demand pick's pointer, so it leaves the duplicate mask open |

Add a waiver only for a whole class of false positive, and say why. Fix anything else.
