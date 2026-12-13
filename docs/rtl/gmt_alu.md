# gmt_alu.sv

One ALU of the compute unit, for all formats. Combinational.

- **Spec:** 4.3, 4.4, 5.4.
- **Instantiated by:** `gmt_cu`, three times. **Instantiates:** `gmt_f16_add`, one per lane.
- **Parameter:** `POS`, 0 ALU A, 1 ALU B, 2 ALU C.

## Ports

`op_i`, `fmt_i`, `sat_i`, operands `a_i`, `b_i`, `c_i`, `d_i`, result `r_o`, flags `fl_o` as `{UF, OF, NV}`.

## Operations

| Operations | Notes |
|---|---|
| ADD, SUB | Wrap or saturate by `sat_i` for integers. FP16 through `gmt_f16_add` |
| CARRY, BORROW | Unsigned, per lane in I16x2 and I8x4 |
| MAX, MIN | Signed for integers. FP16 by the table in spec 4.4, in `f_mm` |
| LSH16, RSH16, COPY | Whole word, any format |
| ABS | FP16 clears sign bits. I16x2 of -32768 and I8x4 of -128 saturate or wrap by `sat_i` |
| CMPGT, CMPEQ | Per lane, ALU A only. Selects from `c_i`, `d_i` |
| HMAX, PACK | ALU C only. HMAX reads `b_i`, the `y` input; in I8x4 it takes the largest of four lanes. PACK is `{b[15:0], a[15:0]}` in every format |

MUL and the LUT operations are in `gmt_cu`. The ALU returns 0 for them.

I8x4 lanes are `ba`..`bd` and `r8`, packed `[3:0][7:0]` views of the operands and result; lane `k` is
bits `[8k+7:8k]`.

## FP16 details

- `f_gt` treats +0 and -0 as equal.
- MAX with one NaN returns the other operand, and with two returns `0x7E00` and sets NV.
- MAX(+0, -0) is +0, and MIN is -0.
- Comparison with a NaN is false and sets NV.

## Watch out for

`is_sub` is a plain signal rather than an expression in the `gmt_f16_add` port map. Icarus cannot evaluate
a package constant in a port expression inside a generate, and returns X.

**Tested by:** `tb/icarus/tb_alu.sv`, 4-state, against the ISS and exact rational arithmetic for flags.
The ISS's I8x4 lanes are checked against NumPy int8 by `sw/check_i8.py`.
