# gmt_f16_mul.sv

IEEE 754 binary16 multiply, round to nearest even, with subnormals. Combinational, in two halves that
`gmt_cu` puts in E1a and E1b.

- **Spec:** 4.4.
- **Instantiated by:** `gmt_cu`, the halves, one each per lane. `gmt_f16_mul`, the halves back to back,
  is what the leaf benches test.

## Halves

| Module | Stage | Does | Steps below |
|---|---|---|---|
| `gmt_f16_mul_pp` | E1a | Unpack, classify, multiply the mantissas | 1 |
| `gmt_f16_mul_rnd` | E1b | Normalize, round, special cases | 2 to 6 |

Between them, 33 bits: `{rs, nan, snan, inf, zero, es[5:0], p[21:0]}`. `es` is `ea + eb`, the two
exponents with subnormals taken as 1.

## Ports

`a_i`, `b_i`, `r_o`, and flags `nv_o`, `of_o`, `uf_o`. The halves pass `pp_o` / `pp_i`.

## How it works

1. Multiply the 11-bit mantissas into a 22-bit product `p`.
2. Normalize with `lz`, needed because subnormal inputs can leave leading zeros. `lz` is a 5-level tree.
3. Compute the result exponent `er`, signed, since it can fall well below 1.
4. A tiny result (`er < 1`) would need `p << lz`, then a right shift by `lz + 15 - es`: the two cancel to
   one shift of `p` by `es - 15`, which needs no `lz`. So the tiny result is shifted beside the count,
   with its sticky bits, and `tiny` (`lz > es - 15`) selects it.
5. Round to nearest even. The carry out is an AND tree; the exponent plus one and both overflow tests are
   ready before it.
6. Handle zero, infinity, and NaN last.

A Yosys miter proves the multiplier equal, on all 2^32 inputs, to the original priority-loop version.

`tiny` is computed before rounding, so a result that rounds up to the smallest normal still counts as
tiny, and sets UF if it was inexact.

**Tested by:** `tb/f16/`, and flags in `tb/icarus/tb_alu.sv`.
