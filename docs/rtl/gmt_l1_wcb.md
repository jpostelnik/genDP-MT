# gmt_l1_wcb.sv

The write-combining buffer. Every store lands here, entries combine by line, and they flush to AXI. It
also answers "is a write pending on this line?" for rule O1.

- **Spec:** 8.5, 8.7, 8.8.
- **Instantiated by:** `gmt_l1`.

## Storage

| Table | Holds |
|---|---|
| Entries, `WCB_ENTRIES` | State, line, context, 64 bytes of data, 64 strobes, idle counter |
| Send ring `sq` | Entries queued to send, in order |
| Outstanding table `bt_*`, 8 deep | Lines sent with no B response yet |

Entry states are `E_FREE`, `E_OPEN`, and `E_QUEUED`.

## Flow

1. A store matching an entry of its context merges into it, unless that entry is being sent right now.
   Otherwise it takes a free entry.
2. An entry queues when all 64 strobes are set, when idle for 64 cycles, when its context is draining,
   when a read miss asks for the line, or when an insert has nowhere to go (`open_i` is evicted).
3. The sender takes the ring head: one AW, then 4 W beats with strobes.
4. At the last beat the entry frees, and its line moves to the outstanding table.
5. The B response retires the oldest outstanding line. They retire in order, since writes use one AXI ID.

## Pending lookup

`look_pend_o[b]` is high if the line is in any non-free entry or in the outstanding table. A line stays
pending from the store until its B response, which is exactly the O1 window.

## Depth

Every search over the entries (match, free, open, which to flush) is a flag per entry and a `gmt_ffs`
tree, lowest entry first, and every OR over entries is a reduction tree. A store writes through a one-hot
select, so each entry decodes its own write enable, and its byte strobes are decoded from the address
rather than shifted. The queue and free writes (`est`, `sq`) are per-entry decodes too: Yosys lowers an
indexed write into a packed array to a shifter whose overflow test is a linear chain, and those chains
were most of the WCB's 2704 ps at 16 PEs. A Yosys sequential proof shows this version equal to the loop
version (`spec/e1-split-results.md`, Section 5.10).

## Watch out for

- A queued entry must stay mergeable until the sender takes it. Without that, a store behind a backed-up
  AXI port takes a new entry and leaves as a one-word burst, which backs AXI up further, and the buffer
  never recovers. That cost 12x per Policy Evaluation sweep past L2 latency 400. `sw/test_perf.py` guards it.
- `WCB_ENTRIES` must cover the lines stored to at once. At `N_PE = 16`, 16 PEs store to 16 lines, and 8
  entries cost Policy Evaluation 6x. See [the evaluation](../evaluation.md).
- One context per entry: a line stored by two contexts takes two entries. Their order is undefined,
  which spec 8.8 allows by forbidding shared writable memory.
- `busy_o[c]` covers entries and outstanding lines. It is what DRAIN waits for.
- `err_ctx_o` is `bt_ctx[bt_h]`, valid because B responses arrive in order.

**Tested by:** `tb/l1/`, `sw/test_host.py` (write error faults the owning context).
