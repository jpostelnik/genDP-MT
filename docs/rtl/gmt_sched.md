# gmt_sched.sv

The context scheduler: state machines for all contexts, switch triggers, the switch protocol, task
dispatch, the status record contents, and performance counters.

- **Spec:** 9.1 to 9.5, 9.8, 10.2, 10.5, 10.6.
- **Instantiated by:** `gmt_top`.

## Slices

Contexts are global: context `c` of slice `s` is `g = s * N_CTX + c` (spec/batched.md), and every
per-context array, CSR block, and IRQ bit is indexed by `g`. Each slice has its own switch engine
(`sw[s]`, `cur[s]`, `freeze_o[s]`, triggers, counters) over its own `N_CTX` contexts, fed by that
slice's array status and AC events. With `split_i` clear only slice 0's contexts take tasks, and the
other engines stay in `S_IDLE` with `freeze` high; the array follows slice 0 (`gmt_pe_array`).

## Context states

`st[c]` holds one of `CS_FREE`, `CS_LOADING`, `CS_READY`, `CS_RUNNING`, `CS_BLOCKED`, `CS_DRAIN`,
`CS_DONE`, `CS_FAULT`, the same values CTX_STATE reports. Figure 6 of the spec is the state diagram.

## Switch engine

`sw[s]` is one engine per slice, not per context.

| State | Meaning |
|---|---|
| `S_IDLE` | No context owns the array. The first READY context is selected |
| `S_FLIP` | `cur` has changed. Hold `freeze` two more cycles, so fetch settles, then release it |
| `S_RUN` | A context runs. Count cycles, watch triggers |
| `S_WAIT` | `freeze` is out. Wait at least `wcnt = 6` cycles, then for `pipe_empty` |

The 6-cycle wait covers `freeze` going out through 2 register stages and `pipe_empty` coming back through
2. Without it a stale `pipe_empty` from before the freeze would release the switch early.

## Triggers

| Signal | Condition |
|---|---|
| `trig_fault` | `pend[cur]`: a fault is waiting |
| `trig_end` | AC HALT, or `halt_pend` |
| `trig_stall` | `dm_any[cur]`, `idle_cnt >= SW_THRESH`, and another context is READY |
| `trig_yield` | AC YIELD and another context is READY |
| `trig_q` | `qcnt >= QUANTUM`, the first issue has happened, and another context is READY |

`halt_pend` exists because an AC HALT can commit while `freeze` is still on its way to the AC. It is
remembered, and that context goes to DRAIN at the flip.

## Ending a task

Entering DRAIN pulses `ctx_cancel`, so HS, TS, and SQ stop. Those need the array or would keep
fetching. DRAIN then waits `dr_age` cycles for the cancel to land, and for `wcb_busy`, `dm_any`, and
`rd_busy` to clear, which is the write path and every read still in L1. `st_v` then picks a DONE or
FAULT context and asks `gmt_loader` to write the status record. The status record waits for the same
conditions, so a late response cannot reach the next task.

## Faults

`pend[c]` and `pend_code[c]` latch the first fault of a context. A running context faults through the
normal switch, so its pipelines drain first. READY, BLOCKED, and DRAIN contexts move to FAULT directly.
A fault found before the descriptor could be trusted sets `nostatus`, and the context returns to FREE
with no status record.

## Dispatch

`bind_req_o` needs ENABLE, a queued task, a FREE context, an idle loader, and no status record waiting.
Context 0 of every slice comes before context 1 of any, lowest slice first, so independent tasks
spread across slices before they share one. Joined, only slice 0's contexts are eligible. Status
records go first, because they free contexts.

## Watch out for

- `old_next` is chosen at the trigger, but a fault or a late HALT can override it at the flip.
- `perf_bundles` counts in `S_RUN` and `S_WAIT`, because the count lags through the status tree.
- `sw_lat` measures trigger to unfreeze for direct switches. The assertion adds 3 for tree and fetch.

## Assertions

Under `GMT_ASSERT`: at most one context RUNNING per slice, a switch within `SWITCH_LAT` per slice, a
joined slice's engine never leaving `S_IDLE` (other than slice 0), and DM zero at DONE.

**Tested by:** `sw/test_mt.py` (all modes), `sw/test_rtl.py` (faults), `sw/test_host.py`,
`sw/test_batched.py` (split mode, dispatch order through the per-context run counters).
