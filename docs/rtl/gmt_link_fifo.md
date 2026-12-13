# gmt_link_fifo.sv

An elastic link FIFO, banked per context. Used for each PE's link-in, and for the tail.

- **Spec:** 7.1, 9.2, 12.1.
- **Instantiated by:** `gmt_pe`, `gmt_pe_array`.

## Ports

`credit_o`, `rsv_i`, `push_i`, `data_i` producer side. `valid_o`, `head_o`, `pop_i` consumer side.
`cur_ctx_i` selects the bank, and `ctx_clear_i` empties one. `nxt_ctx_i` is `cur_ctx_i` one cycle
ahead (the first stage of the array's `cur_ctx` tree), for the credit flop.

## Credits

A compute bundle needs room at issue, but its word arrives at WB, 3 cycles later. So the producer reserves
at issue (`rsv_i`) and pushes later (`push_i`).

| Counter | Meaning |
|---|---|
| `free` | Slots not reserved. `credit_o` is `free != 0`, from a flop |
| `cnt` | Words actually present. `valid_o` is `cnt != 0` |

A control engine push reserves and pushes in one cycle.

`credit_o` goes to the previous PE, which uses it to issue. Computed from `free[cur_ctx_i]`, it put that
PE's issue after this PE's context-select fan-out in one cycle: the chip's worst path, through two PEs
(`spec/n22-results.md`). So a flop holds `free != 0` for the context `nxt_ctx_i` names, after this
cycle's reserve, pop, and clear: the same value, one flop earlier.

## Why `LINK_DEPTH` is 20

When a PE pauses for `T_TAIL` cycles between Nussinov columns, its input must absorb the stream, or the
stall reaches upstream and pauses add up along the chain. Spec 12.1 gives the sizing rule.

## Assertions

Under `GMT_ASSERT`: no underflow, no overflow, no reservation with no credit, and the credit flop equals
`free[cur_ctx_i] != 0` every cycle (it fails if `nxt_ctx_i` is not the next cycle's `cur_ctx_i`).

**Tested by:** `tb/leaf/tb_fifo.cpp` with random reservation delays, `sw/test_host.py` (a control-engine
forward must wait for a credit).
