# gmt_ffs.sv

Find first set: the lowest set bit of a vector, as a tree. It replaces priority loops written as
`for (i = N-1; i >= 0; i--) if (v[i]) idx = i;`, which synthesize to an N-long chain of muxes.

- **Instantiated by:** `gmt_rr_pick` (x 2), `gmt_l1_wcb` (x 4), `gmt_l1_bank` (x 3).

## Ports and parameters

| Name | Meaning |
|---|---|
| `N`, `W` | Vector width; index width, default `$clog2(N)` |
| `v_i` | The vector |
| `any_o` | Some bit is set |
| `oh_o` | The lowest set bit, one-hot; 0 when no bit is set |
| `idx_o` | Its index; 0 when no bit is set, as the loop gives |

## How it works

1. A parallel-prefix OR, log2(N) levels, marks each bit that has a set bit below it.
2. `oh_o` is `v_i` with those bits cleared.
3. Each index bit is an OR tree over the one-hot bits whose index has that bit set.

The prefix is computed in place, high bits first, so each level reads the previous level's value.

**Checked by:** a Yosys SAT proof against the loop at N = 1, 2, 3, 4, 6, 16, 18, 64, 128
(`spec/e1-split-results.md`, Section 5.10).
