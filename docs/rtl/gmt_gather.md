# gmt_gather.sv

The gather unit's combinational part: the SPM address from an entry, and the weight and value lanes.

- **Spec:** 5.8.
- **Instantiated by:** `gmt_comp_ctrl`.

## Ports

| Port | Meaning |
|---|---|
| `entry_i` | Word at the head of the SQ read queue: `{w, col}` |
| `fmt_i`, `gbase_i` | Format of the reading slot, gather base |
| `addr_b_o`, `addr_h_o`, `addr_w_o` | Flat SPM address in all three index forms: `GBASE + col / 4` (I8x4), `GBASE + col / 2` (16-bit formats), and `GBASE + col` (I32) |
| `sgw_o` | Weight value |
| `word_i`, `e1_fmt_i`, `e1_lane_i` | The SPM word read, one cycle later, and how to slice it. `e1_lane_i` is `col[1:0]` in I8x4, `col[0]` in 16-bit formats |
| `sgv_o` | Value |

## Formats

| Format | Index | SGW | SGV |
|---|---|---|---|
| I16x2, F16x2 | `col >> 1` | `w` in lane 0 | Lane `col[0]` of the word, in lane 0 |
| I32 | `col` | `w`, sign extended | Whole word |
| I8x4 | `col >> 2` | `w[7:0]` in lane 0 | Lane `col[1:0]` of the word, in lane 0 |

All three addresses are output so `gmt_comp_ctrl` can map them to a bank and window while the bundle is
still being decoded, and pick one with the reading slot's format: the add and the window compare stay
off the issue path.

The SPM read happens when the bundle naming SGW or SGV issues, so no entry is held here, and one entry
per cycle flows. `gmt_comp_ctrl` does the pop and the read.

**Tested by:** Policy Evaluation in I32, I16x2, F16x2. I8x4 only by `sw/test_random.py`, thinly: a mutant
that used `col[0]` alone failed 2 of 200 random programs.
