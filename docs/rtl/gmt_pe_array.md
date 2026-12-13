# gmt_pe_array.sv

The chain of PEs: links, group ports into L1, the registered trees for global signals, and the tail FIFO.

- **Spec:** 7.1, 7.4, 13.5.
- **Instantiated by:** `gmt_top`. **Instantiates:** `gmt_pe` (x `N_PE`), `gmt_link_fifo` for each
  slice's tail (x `N_SLICE`).

## Slices

The chain is `N_SLICE` slices of `SL_PE` PEs (spec/batched.md). Each slice has its own head port,
tail FIFO, trees, and status outputs, indexed `[s]`.

| | `split_i` = 1 | `split_i` = 0 (joined) |
|---|---|---|
| Chain | Each slice from its own head to its own tail FIFO | Last PE of a slice feeds the first of the next |
| Head, tail | `head_*[s]`, `tail_*[s]` per slice | Slice 0's head feeds PE0; the last slice's tail FIFO is `tail_*[0]` |
| PE `freeze`, `cur_ctx`, PESTART | Slice `s`'s | Slice 0's, for every PE |
| Per-context inputs (`ctx_clear_i`, windows, loader enables) | Slice `s`'s contexts | Slice 0's, which `gmt_top` drives to every slice |
| Status | Per slice | Slice 0's covers every PE; the lowest-numbered PE's fault wins |
| PEID, `N_PE` in PECSR | `p % SL_PE`, `SL_PE` | `p`, `N_PE` |

`freeze_o[s]` and `cur_ctx_o[s]` are each slice's own tree, for its AC, stream engines, and loop
FIFO. A joined slice other than 0 never unfreezes, so those stay quiet. The PEs of slices 1 and up
take their `freeze` and `cur_ctx` from follower flops (`g_follow`) that pick slice `s` or slice 0 at
the tree's first stage, so a PE sees either with the same 2-stage latency, and joined mode is cycle
for cycle the unsliced array (`sw/test_batched.py --joined`).

## Links

`l_credit`, `l_rsv`, `l_push`, `l_data` run from index 0 (head) to `N_PE` (tail FIFO). Each PE owns its
link-in FIFO, so index `p` is PE `p`'s input. The tail FIFO after the last PE gives TS, the AC, and the
loop route something to pop from.

## Group ports

Each group of 4 PEs shares one L1 port, round robin (`rr`, `sel`). The group writes the PE number into
request tag bits `[5:4]`, and `rs_v` uses it to route the response. Bits `[2:0]` are the slot number.
The request leaves with the global context of its slice (slice 0's when joined); responses are
turned back into the context within the slice (`rs_c`) for the PE.

## Trees

| Signal | Direction | Stages |
|---|---|---|
| `freeze`, `cur_ctx` | Out | 2 |
| PESTART (`start_*`) | Out | 2 |
| `issued`, `pipe_empty`, `all_halted`, `all_idle`, FP flags, faults, bundle count | In | 2 |

`freeze_o`, `cur_ctx_o` also go to the AC and stream engines, so the whole array flips on the same cycle.
`SWITCH_LAT` budgets for these stages.

- `cur_ctx`: each PE gets the first stage (`cur_q`) and holds its own copy of the second, so its
  context-select fan-out starts at a flop inside the PE. The tail FIFO gets both stages.
- Every status tree (issued, pipe empty, halted, idle, FP flags, bundle flags, faults with code and
  PC): the first stage is per PE, before the reduction over the chain (OR, AND, count, or the fault
  select), which runs over each slice and, for slice 0 when the slices are joined, over every slice;
  the second is the output register after it. A PE's issue or fault logic does not run into the
  reduction in the same cycle, and the reduction, which spans the die once placed, has a cycle of
  its own.

Both keep every signal's timing; they only move flops. At 64 PEs these paths set the chip clock before:
in synthesis (`spec/n22-results.md`, "Whole chip"), and for `issued` in placement, where the 64-way
OR over the die failed a 3.5 ns clock by up to 4.2 ns early in optimization.

## Watch out for

- Fault code and PC are not reset: they mean nothing unless `fault_o` is high.
- In `always_comb` the PE loop runs downward, so PE 0 wins when several fault at once. The joined
  combine of the slices runs downward too, so the lowest slice wins.
- `split_i` changes only with every context FREE (`gmt_csr`), so no chain or tree is in use when
  the links are re-muxed.
- All PEs are identical, with `pe_id_i` as an input, so one PE can be closed and replicated (spec 13.5).

## Assertions

Under `GMT_ASSERT`: in each slice, the PEs' `cur_ctx` flips only with that slice's pipelines empty
and its `freeze` high.

**Tested by:** every system test, at `N_PE` 4 to 64 in `sw/test_params.py`; split mode and the
joins in `sw/test_batched.py`.
