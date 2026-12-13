# gmt_mul.sv

The integer multiplier: I32, I16x2, and I8x4, with a rounding right shift and wrap or saturate. Combinational,
in two halves that `gmt_cu` puts in E1a and E1b.

- **Spec:** 4.3.
- **Instantiated by:** `gmt_cu` (the halves). `gmt_mul`, the halves back to back, is what the leaf
  benches test.

## Halves

| Module | Stage | Does |
|---|---|---|
| `gmt_mul_pp` | E1a | Signed products: I32 as 64 bits, I16x2 as two 32-bit lanes, I8x4 as four 16-bit lanes, each in one 64-bit word |
| `gmt_mul_rnd` | E1b | Rounding right shift by QSHIFT, then wrap or saturate |

## Behavior

The full product, then `(p + (1 << (q-1))) >>> q` when `q > 0`, then the element width by `sat_i`. `q` is
`QSHIFT` from KMODE. Rounding is required: truncation biases every product toward negative infinity, and
Policy Evaluation amplifies that by `1 / (1 - gamma)`.

## Ports

`fmt_i`, `sat_i`, `qshift_i`, `a_i`, `b_i`, `r_o`; the halves pass the product as `p_o` / `p_i`. FP16
MUL is `gmt_f16_mul`, and `gmt_cu` picks between them.

## Watch out for

Intermediates are 2 bits wider than the product, so the rounding add cannot overflow before the shift.
An 8 x 8 signed product fits 16 bits, a 16 x 16 one 32, and a 32 x 32 one 64, so the register between
the halves loses nothing. I8x4 adds four 8 x 8 multipliers beside the 16 x 16 and 32 x 32 ones; they
share nothing with them. The rule in `gmt_lint.vlt` waives the file-name lint for the extra modules.

**Tested by:** `tb/icarus/tb_alu.sv`, across QSHIFT and SAT. Policy I32 and I16, Chain.
