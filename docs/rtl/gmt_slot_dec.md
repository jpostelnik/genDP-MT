# gmt_slot_dec.sv

Combinational decode of one compute slot: which operands it reads, and whether it is legal.

- **Spec:** 5.2, 5.4, 5.5.
- **Instantiated by:** `gmt_comp_ctrl`, once per slot.

## Ports

| Port | Meaning |
|---|---|
| `slot_i` | The 59-bit slot |
| `rm_o` | Read mask: bit `a` set if the slot really reads operand address `a` |
| `bad_o` | Illegal operation for its position and format, illegal operand or destination |

## How it works

`uses_a`, `uses_b` say which of `in0` to `in5` an operation reads. Spec 5.4 lets an unused field name any
address, so only the used ones count, and `rm_o` is what interlocks and pops look at. An inactive slot
(`op2 = NOP`) reads nothing and is never illegal.

It sits at the head of the compute issue path, so it is flat: `uses_a` and `uses_b` are one `case` per
code, and `rm_o` is six one-hot decoders and an OR tree. A Yosys miter proves this version equal to the
earlier chain of compares and shift-and-OR steps.

`op_legal` is the table of spec 5.4 by position and format. `wr_legal` is the write column of 5.5. A read
of an address from 43 upward is illegal: that covers SW0, SW1, and the reserved range.

## Watch out for

- The functions are local, not in `gmt_pkg`, because Yosys mis-sizes the result of a package function.
- Bundle-level rules such as two writes to one destination are in `gmt_comp_ctrl`, not here.

**Tested by:** `sw/test_random.py` puts random garbage in unused fields. `sw/test_rtl.py` checks that
LOG2 in I8x4 faults. Format `11` was reserved and faulted until I8x4 took it; the Yosys miter above
predates that change.
