# gmt_hs_ts.sv

The head and tail stream engines. HS reads memory and feeds PE0, TS drains the last PE and stores. Both
keep a descriptor queue per context. HS also runs stream prefetch and carries the AC's L1 traffic.

- **Spec:** 7.2, 8.6.
- **Instantiated by:** `gmt_top`.

## HS

Three cursors walk one descriptor ring per context, each at its own pace:

| Cursor | State | Runs | Does |
|---|---|---|---|
| Pop | `o_*`, `q_hd` | Running context only | Pushes words into PE0 |
| Fetch | `f_*`, `q_fi` | All contexts | Demand-reads beats into 4 slots |
| Prefetch | `p_*`, `q_pi` | All contexts | Touches lines ahead of the fetch cursor |

Beat slots hold 16-byte reads with their first and last useful word, so streams need not be aligned.
Responses carry the slot number and can land out of order, but words leave in order.

`ahead` counts lines prefetched minus lines demanded. Prefetch stops at `HS_PF_LINES`. It is
two's complement, and `$signed` is required on the compare: demand can lead prefetch, and an element of
a packed array is unsigned. Getting that wrong disabled prefetch for a long time, and only cycle counts
showed it. `sw/test_perf.py` guards against that.

A descriptor with HDR pushes `a5` before its words. With count 0 it pushes the header alone.

## TS

One descriptor active per context, in `a_*`. It discards `skip` words, then stores `cnt` words through a
one-entry store buffer `sb`, 4 bytes at a time. Only the running context moves words.

## Priorities on the shared requester

AC first, then demand fetch, then prefetch, round robin over contexts within demand and prefetch.

## Cancel

`ctx_cancel` empties the queues and marks the context `dead`, which stops requests until the next
`ctx_clear`. Slots waiting for a response go to `S_STALE`, so a late response is dropped and frees the
slot instead of reaching a later task.

## Watch out for

- `h_valid_o`, `t_pop_o` are gated by `freeze`: the engines stop at a word boundary.
- `moved_o` tells the watchdog words are flowing.
- `q_np` is 16 bits and counts descriptors not yet prefetched. It is reset with the rest.

**Tested by:** Nussinov (HDR, prefetch across descriptors), `sw/test_perf.py`, `sw/test_host.py`
(a task halting with HS and TS unfinished), `sw/test_mt.py`.
