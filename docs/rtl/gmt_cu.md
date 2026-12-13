# gmt_cu.sv

One compute unit: the multiplier product arrays in E1a; ALU A, ALU B, the multiplier round, and the LUT
in E1b; ALU C in E2; and ACCR. There are two per PE.

- **Spec:** 5.3, 5.4, 5.6. E1 is split at the multiplier output: `spec/optimization.md`, PD6.
- **Instantiated by:** `gmt_pe`. **Instantiates:** `gmt_alu` (x 3), `gmt_mul_pp`, `gmt_mul_rnd`,
  `gmt_f16_mul_pp` (x 2), `gmt_f16_mul_rnd` (x 2).

## Dataflow

```
x = (op0 == MUL) ? in0 * in1 : ALU_A(op0, in0..in3)
y = (op1 == ACC) ? ACCR      : ALU_B(op1, in4, in5)
z = ALU_C(op2, x, y)
```

| Stage | Here | Operands |
|---|---|---|
| E1a | Integer and FP16 product arrays | `opnd_i`: in0, in1 from operand select |
| E1b | ALU A, ALU B; integer round, shift, saturate; FP16 normalize, round; `x` select; LUT index and read | `opnd_b_i`: all six, registered and bypassed by `gmt_comp_ctrl` |
| E2 | ALU C, ACCR | |

The E1a to E1b register here holds only the raw products (`e1b_mp`, `e1b_fp0`, `e1b_fp1`). The E1b slot
and operands come from `gmt_comp_ctrl`, which applies a second WB bypass to them, so only a multiplier
input has to be ready in E1a. `x` and `y` register at the end of E1b, unless `y` is ACCR, which is read
in E2. That keeps the accumulate loop one cycle: ALU C reads last cycle's result directly, so a MAC
issues every cycle.

## LUT operations

MATCH, LOG2, and LOGSUM form an index and read `gmt_lut` in E1b, and get data in E2 as `x`.

- I16x2 MATCH needs two lookups and I8x4 MATCH four, one per lane. `ph` is the lane being looked up,
  up to `lastph`, and `hold_o` keeps the bundle in E1b until the last lane is read. Each earlier lane
  is captured the cycle after its read (`cap`, `capl`) into `lut_l0`, `lut_l1`, `lut_l2`; the last
  lane's data arrives in E2. I8x4 lanes take bits `[7:0]` of their entries.
- I8x4 MATCH costs 4 cycles per bundle, so it looks up one lane per cycle, as I16x2 and I32 do.
- `lut_gnt_i` low means the control engine has the LUT, so the bundle holds.
- A bundle kept in E1b by something else (`e1b_adv_i` low) repeats its lookup, with the same address.

## Flags

`fl_o` is `{UF, OF, NV}`, the OR of E1b and E2 flags, valid with `e2_act_o`. An inactive slot sets none.

## Watch out for

- Only E1b holds, and only through `e1b_adv_i`, which `gmt_comp_ctrl` drives for both CUs. `e1_act_i`
  is low when E1a's bundle is not moving on, so E1b takes a bubble. E2 never stalls.
- ACCR is banked, but the `e1b_*` and `e2_*` registers are not, so they must be empty at a flip. The
  switch protocol drains them first.
- `op0 = NOP` gives `x = 0`, and `op1 = NOP` gives `y = 0`. The ALU's own result is ignored.
- QSHIFT, SAT, and LSHIFT are read from KMODE in E1b. They are per context and fixed while it runs.

**Tested by:** `sw/test_random.py` (`--directed` for operand timing), `sw/test_trace.py`. PairHMM, POA,
and Chain use LOGSUM, MATCH, LOG2.
