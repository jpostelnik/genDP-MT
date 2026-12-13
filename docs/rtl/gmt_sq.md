# gmt_sq.sv

The SQ side port: a read queue and a write queue per context, between the PE and L1, plus SQ prefetch.

- **Spec:** 5.9, 8.6.
- **Instantiated by:** `gmt_pe`.

## Read queue

`SQ_DEPTH / 4` slots of one 16-byte beat. Each request reserves the slot at `tl`, and its tag carries the
slot number. Responses fill slots in any order, and words pop in order from `hd`, with `hw` the word
within the beat. `s_first`, `s_last` mark useful words, so a stream can start and end anywhere.

Starting a read (`RD_LEN`) discards what the queue holds. Slots still waiting for a response go to
`S_STALE`, so the response frees the slot instead of landing in the new stream.

## Prefetch

`pf_line` runs ahead of `cur_line` by up to `SQ_PF_LINES`, and stops at `end_line`. It has the lowest
priority, and L1 drops it if no MSHR is free.

## Write queue

`wq` is `SQ_DEPTH` words with a credit scheme like the link FIFOs: compute reserves at issue and pushes
at WB. `wr_left` counts what remains. With `PACK16`, `pk_lo` holds the first of two values, then the
second completes a word. An odd last value is written with byte enables on lane 0 only.

A value past `WR_LEN` is absorbed and dropped.

## Selection

One L1 request per cycle: stores first, then demand, then prefetch, round robin over contexts within each.
All of this runs whatever context owns the array, except pushes and pops.

## Cancel and clear

`ctx_cancel` stops everything and sets `dead`, and `ctx_clear` also resets the bases and `pack16`.

## Watch out for

- `wr_idle_o` needs the queue empty and no half-packed value. A last value with no partner, and
  `WR_LEN` not reached, therefore blocks PEWAIT. Spec 5.9 makes that a program error.
- The pop is applied last in the clocked block, because `rd_pop_i` comes from compute issue, late in
  the cycle: it only drives the final select. Each pop update is guarded by "nothing above writes this
  too", which keeps the precedence it had when it came first and everything below overrode it. A Yosys
  equivalence check proves the two orders equal.
- Slot states (`st`) get their next value per slot, in `st_n`, not through indexed writes in the
  clocked block. Yosys chained those writes per bit in program order, and an SQCFG write, late from the
  control engine's commit, entered at the head of the chain: it was the PE's slowest path. `st_n`
  keeps the precedence (fill, demand, restart, pop), and a Yosys equivalence check proves it equal at
  1, 2, and 4 contexts.
- `hw` must load `first_w` when a slot becomes head, even if the old head pops in that same cycle. The
  demand branch handles the empty queue, and the pop block the case where the pop empties the old head.
- Stores report `acc` here, but "accepted by L1" for PEWAIT purposes means the queue is empty and the
  L1's request slice no longer holds the store (`gmt_l1_inq`, checked by `gmt_ac`).

**Tested by:** Policy Evaluation (gather, PACK16), POA (read and write queues both active), BSW,
`sw/test_random.py`, `sw/test_host.py` (PACK16 window edge, prefetch errors).
