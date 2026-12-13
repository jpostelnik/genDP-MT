# gmt_popcnt.sv

Set-bit count, modulo 2^W, as a balanced adder tree. It replaces `c = c + v[i]` loops, which synthesize
to an N-long chain of adders.

- **Instantiated by:** `gmt_l1` (hit, miss, and fill counts per context), `gmt_l1_wcb` (bytes in the line
  being sent).

## Ports and parameters

| Name | Meaning |
|---|---|
| `N`, `W` | Vector width; count width |
| `v_i` | The vector |
| `cnt_o` | Its set bits, modulo 2^W |

## How it works

The leaves, padded to a power of 2, sit in heap order: node i sums nodes 2i and 2i+1, so the tree is
log2(N) adders deep.

**Checked by:** a Yosys SAT proof against the loop at N = 1, 2, 3, 4, 6, 16, 18, 64, 128
(`spec/e1-split-results.md`, Section 5.10).
