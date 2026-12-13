# gmt_loop_fifo.sv

The loop FIFO that closes the ring. One shared memory, with a window per context, moving one word in and
one word out per cycle.

- **Spec:** 7.1, 7.3.
- **Instantiated by:** `gmt_top`. **Instantiates:** `gmt_sram_1rw`, two parity banks.

## How it works

The memory is two single-port banks split by address parity, so a read and a write usually hit different
banks. `in_ready_o` drops for a cycle when they would collide, and the read goes first.

Reads run ahead into a small output stage `om`, up to 3 words per context. That hides the SRAM's one-cycle
read and gives `out_valid_o`, `out_data_o` straight from flops.

| Counter | Counts |
|---|---|
| `stored` | Words in the SRAM |
| `total` | Words in the SRAM and the output stage. Compared with the window size |

## Windows

`base_i`, `size_i` come from the descriptor. Pointers run 0 to `size - 1` and add `base`. A push into a
full window stalls and never overwrites, as spec 7.5 requires.

## Watch out for

- `rd_pend` is one flag for the whole module. `rd_ctx_q` remembers which context a read belongs to, so
  it lands in that context's output stage even across a flip.
- The FIFO moves words whether or not `freeze` is high. Only `gmt_top` gates the automatic routes.

**Tested by:** `tb/leaf/tb_fifo.cpp` (two windows of odd sizes, context changes, `ctx_clear`), BSW,
PairHMM, and POA between passes, `sw/test_random.py` (AC MV LOOP).
