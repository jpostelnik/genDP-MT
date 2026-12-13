# gmt_l1_inq.sv

Register slices on the L1's request ports: one `gmt_skid` per requester, between the requesters and
`gmt_l1`. Without them, a request and its ready form one combinational loop across three blocks: the
SQ's pick, `gmt_pe_array`'s group pick, the L1's store pick, request mux, WCB match, and bank accept,
then back through `gmt_pe_array` to the SQ's accept. That loop has 1769 ps inside the L1 alone at 64
PEs (`spec/e1-split-results.md`, Section 5.10).

- **Instantiated by:** `gmt_top`. **Instantiates:** `gmt_skid` (x `N_REQ`).

## Ports

| Name | Meaning |
|---|---|
| `s_valid_i`, `s_req_i`, `s_ready_o` | Requester side, one per requester; `s_ready_o` is a flop |
| `m_valid_o`, `m_req_o`, `m_ready_i` | L1 side; `m_valid_o` and `m_req_o` are flops |
| `rd_o[c]` | Some slice holds a read or prefetch of context `c` |
| `st_o[c]` | Some slice holds a store of context `c` |

## How it works

Each request takes one more cycle to reach the L1; throughput stays one request per requester per
cycle. Each slice is FIFO, so requests from one requester stay in order (spec 8.8).

A request in a slice has left its requester but no L1 status counts it yet. `gmt_top` ORs `rd_o` into
`rd_busy` and `st_o` into `wcb_busy`, so the scheduler does not finish or free a context with
requests still in a slice. `gmt_ac` holds SYNC and PEWAIT while `st_o` is set for its context: a
store counts as accepted by L1 (spec 7.4, 8.8) only once it leaves its slice. Without that, a read
from another requester after SYNC could pass a store still waiting in a slice behind the store
arbiter, which takes one store per cycle for the whole cache.

`dm_any` does not count reads in a slice, as it does not count reads in a bank's S1 or retry queue. A
context can then wake from BLOCKED a little early, which costs time, not correctness.

## Watch out for

- The slices are outside `gmt_l1` on purpose. `tb/l1/` checks that a read sees every store accepted
  before it, from any requester, which is stronger than spec 8.8 and true of the bare L1. With the
  slices inside, a read from one requester could legally pass a store in another's slice, and the
  bench would report it as stale.

**Tested by:** the system tests (`run_all.sh`), which run every kernel golden-exact and random
programs against the ISS through `gmt_top`. `gmt_skid` itself is tested by `tb/leaf/`.
