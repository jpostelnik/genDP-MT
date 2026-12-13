# gmt_rr_pick.sv

Round-robin pick: the first set bit at or after a pointer, wrapping past N-1 to 0. It replaces the loop
`for (i = N-1; i >= 0; i--) if (v[(rr + i) % N]) sel = (rr + i) % N;`, which needs a divider when N
is not a power of 2 (`N_REQ` is `N_BANK + 2 * N_SLICE`), ahead of an N-long priority chain.

- **Instantiated by:** `gmt_l1`: the store arbiter, two per bank (demand, prefetch), one per requester for
  responses.
- **Instantiates:** `gmt_ffs` (x 2).

## Ports and parameters

| Name | Meaning |
|---|---|
| `N`, `W` | Requesters; pointer and select width |
| `v_i`, `rr_i` | Requests; the pointer, the first requester to consider |
| `mask_i` | The pointer's mask, the bits at or after `rr_i`, from a register the caller keeps |
| `any_o` | Some request is set |
| `sel_o` | The winner; `rr_i` when there is none, as the loop gives |
| `oh_o` | `sel_o` one-hot, 0 if `sel_o >= N`, for AND-OR muxes that need no decode |
| `cur_o` | The mask of `rr_i` |
| `nxt_o` | The mask of the pointer an advance loads: `sel_o == N-1 ? 0 : sel_o + 1`, in W bits |

## How it works

One find-first-set tree runs over the requests under `mask_i`, one over all requests. The first wins if
it found one; otherwise the second, which is then the first request after wrapping.

The mask arrives registered because computing it from the binary pointer, a subtract and N compares,
took 460 ps at the head of the L1's worst path at 64 PEs. The caller keeps it beside the pointer, resets
it to all ones (pointer 0), and loads it every cycle:

```systemverilog
mask <= advance ? nxt_o : cur_o;
```

Loading it every cycle, not only on an advance, makes `mask_i` equal `cur_o` one cycle after any state,
reachable or not. A sequential equivalence proof by induction then closes without a reachability
argument; with the mask held between advances, the L1 proof fails.

A pointer at or past N (no arbiter reaches it, but W bits can hold it) behaves as `rr - N`, as the
modulo does, so the result matches the loop for every value of `rr_i`, for the same reason.

**Checked by:** a Yosys SAT proof against the loop at N = 1, 2, 3, 4, 6, 16, 18, 64, 128, over all
pointer values, with `mask_i` from the loop's definition and `cur_o` and `nxt_o` checked against it
(`spec/e1-split-results.md`, Section 5.10).
