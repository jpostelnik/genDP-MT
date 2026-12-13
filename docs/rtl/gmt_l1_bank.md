# gmt_l1_bank.sv

One L1 bank: tags, data, tree pseudo-LRU, MSHRs, a retry queue, and a response FIFO. This is where rules
O1 to O3 are enforced.

- **Spec:** 8.3 to 8.5.
- **Instantiated by:** `gmt_l1`. **Instantiates:** `gmt_sram_1rw` (tags, and one data SRAM per way),
  `gmt_ffs` (x 3: matching MSHR, free MSHR, free waiter).

## Pipeline

| Stage | Work |
|---|---|
| Grant | Pick a store, a retry, or a read. Read tag and data SRAMs |
| S1 | Compare tags, look up MSHRs and the WCB, decide |
| S2 | A hit's data goes to the response FIFO. A store hit writes the data array |

A fill only acts with S1 empty, so a lookup never straddles an install.

## Decisions in S1

| Result | Condition |
|---|---|
| `do_hit` | Demand read, tag hit |
| `do_join` | Miss, an MSHR for the line can take a waiter, no write pending |
| `do_alloc` | Miss, no MSHR for the line, one is free, no write pending |
| `do_retry` | Any other demand read: goes to the retry queue |
| `do_pfalloc` | Prefetch miss with a free MSHR and no write pending. Otherwise it is dropped |

## Ordering rules

- **O1:** `look_pend_i` from the WCB blocks `do_alloc` and `do_join`, and `flush_req_o` asks the WCB to
  flush the line. The read retries until the write is acknowledged.
- **O2:** a store with an MSHR for its line sets `m_noinst`. The fill still serves its waiters but does
  not install. Invalidating L1 sets `m_noinst` on everything in flight, for the same reason.
- **O3:** `join_ok` refuses a no-install fill.

## MSHRs and fills

Each MSHR has a line, context, per-context demand flags (`m_dm`), and up to 4 waiters with requester,
tag, and beat. `ord` keeps fills in AR order, because AXI returns each bank's reads in order on one ID.

The searches for a matching MSHR, a free MSHR, and a free waiter are `gmt_ffs` trees, lowest first.
Every MSHR field gets its next value per entry and waiter (`m_v_n`, `w_rid_n`, and so on), decoded from
the trees' one-hot outputs. As indexed writes (`w_rid[mm_i][wf_i] <= ...`) they became shifters whose
overflow tests are linear chains, behind the search, and that was the L1's slowest path. Each write is
gated by the search that found its entry, so the one-hot is never empty when used. The precedence is
the old program order: a store marks its MSHR no-install, a join adds a waiter, an allocation resets
the entry (and adds a demand read's waiter), a fill marks its entry started, the last beat frees it,
and invalidate marks every entry no-install. A Yosys equivalence check proves it equal at 4, 16, and
64 PEs, with 4 MSHRs, and with 4 contexts.

A fill takes one beat at a time. Phase 0 writes the beat to the victim way, and phase 1 delivers it to
each waiter on that beat, so a demand miss always gets its data whether or not the line stays. That is
the Delivery rule of spec 8.4.

The victim is chosen at beat 0, and its valid bit is cleared then. `fl_bad` remembers a bad beat, so a
burst with any AXI error writes nothing more, and installs nothing.

## Replacement

`victim` takes an invalid allowed way first, then walks the tree, turning away from any side with no
allowed way. WAYMASK of 0 means all ways. `touch` points the tree away from a way on a hit or install.

Valid bits and PLRU trees get their next value per set and way (`valid_n`, `plru_n`), decoded from the
set and way of each update. As indexed writes (`valid[fl_set][vic] <= ...`) they became shifters
whose overflow tests are linear chains, behind the victim pick, and that was the L1's slowest path.
The precedence is the old program order: the fill clears its victim, an install sets its way,
invalidate clears all, and a fill's PLRU touch wins over a hit's in the same set. A Yosys equivalence
check proves it equal at 4, 16, and 64 PEs.

## Grant rules

- Reads wait for `can_grant`: no fill beat in progress, room in the response FIFO, and no store's data
  write still ahead of them. `st_cool` counts the 2 cycles after a store, so a read after a store sees it.
- Stores read tags only, so they ignore `can_grant` and run back to back. This matters: each TS column
  stores `N_PE` words, and one store per 3 cycles capped Nussinov at 65.5% until this was changed.
- After 4 stores in a row, `st_yield` gives a waiting read a turn, so a store burst cannot starve reads.
- The retry queue always drains: new reads wait for `rq_room`, retries do not.

## Watch out for

- Valid bits and PLRU bits are flops, not SRAM, so one cycle can clear all of them.
- A hit on a line with a store in the WCB is safe: the store already updated the line.
- `dm_o` counts MSHRs only. `rd_busy_o` covers reads not yet in an MSHR.

**Tested by:** `tb/l1/`, including assertion outputs `a_o1_o` to `a_o3_o`. `tb/tb_top.cpp` fails a system
run on any of the three. `sw/test_host.py` covers partial-burst errors on fills.
