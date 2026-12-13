# gmt_f16_add.sv

IEEE 754 binary16 add and subtract, round to nearest even, with subnormals. Combinational, and written
for depth as a two-path adder: ALU A and B (E1b) and ALU C (E2) all run it, and it set the clock.

- **Spec:** 4.4.
- **Instantiated by:** `gmt_alu`, one per lane.

## Ports

`a_i`, `b_i`, `sub_i`, `r_o`, and flags `nv_o`, `of_o`, `uf_o`.

## How it works

Only an effective subtraction whose exponents differ by at most 1 can cancel more than one leading bit,
so normalization splits into two paths, computed side by side.

1. Unpack, with a subnormal's exponent read as 1 and its hidden bit as 0. Both exponent differences
   (`d_ab`, `d_ba`) are computed at once.
2. **Far path** (an effective add, or exponents 2 or more apart). The smaller operand is aligned for both
   orders (`align`, with 3 extra bits and a sticky bit), beside the magnitude compare, which then only
   selects. Add or subtract, then shift by at most one bit: right on a carry, left after a subtraction
   that lost the top bit, never below exponent 1.
3. **Near path** (effective subtraction, exponents within 1). The smaller operand moves by 0 or 1 bit and
   loses nothing, so four subtractions come straight from the mantissas. A 4-level leading-zero tree
   (`clz16`) and the normalize shift follow. The shift stops at exponent 1, which yields subnormals: a one
   at bit 14 - hi_e of the count's input (`clamp`) caps the count at hi_e - 1.
4. Select the path, then round to nearest even. The carry out (`m_ovf`) is an AND tree, and the exponent
   plus one and both overflow tests are ready before it.
5. Handle zero, NaN, and infinity last, overriding the result.

## Results worth knowing

- An exact zero from unlike signs is +0. Both operands negative gives -0.
- NaN output is always `0x7E00`. NV is set for a signaling NaN input, and for infinity minus infinity.
- UF means tiny and inexact, with tininess before rounding.

## Depth

On ASAP7 without ABC (`MAPPER=yosys`, Kogge-Stone adders, RVT TT), the first tree version took
`gmt_cu`'s worst path from 4329 ps and 188 logic levels to 2307 ps and 88; the two-path version brought
the E1b path through ALU A and B to 1897 ps and E2 through ALU C to 1877 ps in `gmt_pe`. A Yosys miter
proves this version equal, on all 2^33 inputs, to the original priority-loop adder
(`spec/e1-split-results.md`, Section 6).

**Tested by:** `tb/f16/` against native binary16 and NumPy, 1e8 pairs in the full run, plus all special
pairs. Flags in `tb/icarus/tb_alu.sv` against exact rationals.
