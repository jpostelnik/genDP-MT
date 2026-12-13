# GenDP-MT RTL documentation

One page per file in `rtl/`. Start with the module map below, then the four flows, then the page for
whatever you are changing. `spec/spec.md` is the contract; these pages explain how the RTL meets it.

[spec-audit.md](spec-audit.md) traces each spec section to the RTL and its tests, and lists what was
missing. [evaluation.md](evaluation.md) has the spec 14.4 measurements.

## Module map

```
gmt_top                      top level: wiring, reset tree, head and tail routing
  gmt_csr                    AXI4-Lite CSRs, task queue, interrupts
  gmt_sched                  context states, switch triggers and protocol, dispatch, counters
  gmt_loader                 descriptor fetch, image load, status write
  gmt_axi_m                  AXI4 master: arbitration, IDs, SOFT_RESET quiesce
    gmt_skid                 registered elastic slice, one per AXI channel
  gmt_l1_inq                 a register slice per L1 requester, and what the slices hold
    gmt_skid (x N_REQ)       registered elastic slice
  gmt_l1                     L1 crossbar, store arbiter, per-context status
    gmt_rr_pick              round-robin pick as two find-first-set trees, one per arbiter
      gmt_ffs (x 2)          lowest set bit, as a tree
    gmt_popcnt               set-bit count as an adder tree, for the per-context counts
    gmt_l1_bank (x N_BANK)   tags, data, pseudo-LRU, MSHRs, retry queue, response FIFO
      gmt_ffs (x 3)          MSHR searches: match, free MSHR, free waiter
    gmt_l1_wcb               write-combining buffer, pending-write lookup
      gmt_ffs (x 4)          entry searches: match, free, open, flush
      gmt_popcnt             bytes in the line being sent
  gmt_ac                     array controller: the task's top-level program
    gmt_ctrl_core            control engine, shared with the PEs
  gmt_hs_ts                  head and tail stream engines, HS prefetch
  gmt_loop_fifo              windowed loop FIFO
  gmt_pe_array               chain, group ports, status trees
    gmt_link_fifo            tail FIFO after the last PE
    gmt_pe (x N_PE)          one processing element
      gmt_link_fifo          link-in FIFO
      gmt_sq                 side-port read and write queues, SQ prefetch
      gmt_rf                 banked register file
      gmt_spm                two SPM banks
      gmt_spm_map (x 3)      flat SPM address to bank and offset
      gmt_lut                lookup table, two copies per context
      gmt_comp_ctrl          compute engine: fetch, interlocks, IS, E1a, E1b, E2, WB
        gmt_slot_dec (x 2)   slot decode and legality
        gmt_gather           gather address and lane select
        gmt_spm_map (x 5)
      gmt_cu (x 2)           compute unit
        gmt_alu (x 3)        ALU A, B, C
          gmt_f16_add (x 2)  binary16 add, one per lane
        gmt_mul_pp, _rnd     integer multiplier, product (E1a) and round (E1b)
        gmt_f16_mul_pp, _rnd binary16 multiply, one pair per lane
      gmt_ctrl_core          control engine
gmt_pkg                      parameters, encodings, shared types
gmt_sram_1rw                 single-port SRAM wrapper, the only memory primitive
```

## Files

| Page | File | One line |
|---|---|---|
| [gmt_pkg](rtl/gmt_pkg.md) | `gmt_pkg.sv` | Parameters, encodings, types |
| [gmt_top](rtl/gmt_top.md) | `gmt_top.sv` | Top level |
| [gmt_csr](rtl/gmt_csr.md) | `gmt_csr.sv` | Host registers and task queue |
| [gmt_sched](rtl/gmt_sched.md) | `gmt_sched.sv` | Context scheduler |
| [gmt_loader](rtl/gmt_loader.md) | `gmt_loader.sv` | Descriptors, images, status records |
| [gmt_axi_m](rtl/gmt_axi_m.md) | `gmt_axi_m.sv` | AXI4 master |
| [gmt_skid](rtl/gmt_skid.md) | `gmt_skid.sv` | Register slice |
| [gmt_ffs](rtl/gmt_ffs.md) | `gmt_ffs.sv` | Find first set, as a tree |
| [gmt_rr_pick](rtl/gmt_rr_pick.md) | `gmt_rr_pick.sv` | Round-robin pick |
| [gmt_popcnt](rtl/gmt_popcnt.md) | `gmt_popcnt.sv` | Set-bit count, as an adder tree |
| [gmt_l1_inq](rtl/gmt_l1_inq.md) | `gmt_l1_inq.sv` | L1 request slices |
| [gmt_l1](rtl/gmt_l1.md) | `gmt_l1.sv` | L1 crossbar |
| [gmt_l1_bank](rtl/gmt_l1_bank.md) | `gmt_l1_bank.sv` | One L1 bank |
| [gmt_l1_wcb](rtl/gmt_l1_wcb.md) | `gmt_l1_wcb.sv` | Write-combining buffer |
| [gmt_ac](rtl/gmt_ac.md) | `gmt_ac.sv` | Array controller |
| [gmt_ctrl_core](rtl/gmt_ctrl_core.md) | `gmt_ctrl_core.sv` | Control engine |
| [gmt_hs_ts](rtl/gmt_hs_ts.md) | `gmt_hs_ts.sv` | Head and tail streams |
| [gmt_loop_fifo](rtl/gmt_loop_fifo.md) | `gmt_loop_fifo.sv` | Loop FIFO |
| [gmt_pe_array](rtl/gmt_pe_array.md) | `gmt_pe_array.sv` | PE chain |
| [gmt_pe](rtl/gmt_pe.md) | `gmt_pe.sv` | One PE |
| [gmt_comp_ctrl](rtl/gmt_comp_ctrl.md) | `gmt_comp_ctrl.sv` | Compute engine control |
| [gmt_slot_dec](rtl/gmt_slot_dec.md) | `gmt_slot_dec.sv` | Compute slot decode |
| [gmt_cu](rtl/gmt_cu.md) | `gmt_cu.sv` | Compute unit |
| [gmt_alu](rtl/gmt_alu.md) | `gmt_alu.sv` | One ALU |
| [gmt_mul](rtl/gmt_mul.md) | `gmt_mul.sv` | Integer multiplier |
| [gmt_f16_add](rtl/gmt_f16_add.md) | `gmt_f16_add.sv` | binary16 add and subtract |
| [gmt_f16_mul](rtl/gmt_f16_mul.md) | `gmt_f16_mul.sv` | binary16 multiply |
| [gmt_gather](rtl/gmt_gather.md) | `gmt_gather.sv` | Gather address and lanes |
| [gmt_rf](rtl/gmt_rf.md) | `gmt_rf.sv` | Register file |
| [gmt_spm](rtl/gmt_spm.md) | `gmt_spm.sv` | Scratchpad banks |
| [gmt_spm_map](rtl/gmt_spm_map.md) | `gmt_spm_map.sv` | SPM address mapping |
| [gmt_lut](rtl/gmt_lut.md) | `gmt_lut.sv` | Lookup table |
| [gmt_link_fifo](rtl/gmt_link_fifo.md) | `gmt_link_fifo.sv` | Per-context link FIFO |
| [gmt_sq](rtl/gmt_sq.md) | `gmt_sq.sv` | Side-port queues |
| [gmt_sram_1rw](rtl/gmt_sram_1rw.md) | `gmt_sram_1rw.sv` | SRAM wrapper |
| [filelist](rtl/filelist.md) | `filelist.f` | Compile order |
| [gmt_lint](rtl/gmt_lint.md) | `gmt_lint.vlt` | Lint waivers |

## Four flows

**A task, start to finish.** The host pushes a descriptor address to `gmt_csr`. `gmt_sched` binds the
head of the queue to the lowest FREE context. `gmt_loader` fetches the descriptor, fetches the image
unless that context already holds it, and pulses `ctx_clear`, which zeroes the context's banked state.
The context goes READY, `gmt_sched` selects it, and `gmt_ac` runs. AC HALT moves it to DRAIN, which
waits for the write path. `gmt_sched` then hands the status record to `gmt_loader`, and the context
returns to FREE.

**A context switch.** A trigger in `gmt_sched` raises `freeze`. It reaches the array through two
register stages, the array stops at a bundle boundary, and `pipe_empty` returns through two stages.
`cur_ctx` flips, then `freeze` falls. Nothing is copied, because every banked state is indexed by
`cur_ctx`. Measured: 12.3 cycles on average, 14 at most, against a contract of 16.

**A read.** A requester asks `gmt_l1`, which arbitrates per bank. `gmt_l1_bank` reads tags and data in
the grant cycle and compares in S1. A hit goes to the response FIFO. A miss allocates or joins an MSHR,
AXI fetches the line, and the fill serves its waiters. The tag on the response routes it back to the
requester's slot, whichever context owns the array.

**A store.** Every store goes through the single store arbiter in `gmt_l1`. It enters `gmt_l1_wcb`, and
updates the line in `gmt_l1_bank` if the line hits. The WCB combines stores per line, then writes
through to AXI. The line stays pending until the B response, which is what rule O1 needs.

## Conventions

- Ports end in `_i` and `_o`. Registers and wires have no suffix, except `_q` for a pipeline copy.
- Everything banked per context is an array with the context as its first index, read with `cur_ctx`.
- Types are written `gmt_pkg::x` even though the file imports the package. That and packed arrays
  instead of arrays of structs are for Yosys, which mis-elaborates the alternatives without an error.
- Two macros add simulation-only code. `GMT_ASSERT` adds the spec 14.4 assertions, on in every system
  simulation. `GMT_TRACE` adds the result hash that `sw/test_trace.py` compares with the ISS.
- `ctx_clear` resets a context's banked state when a task is bound. `ctx_cancel` stops its stream work
  at a fault or at HALT, and leaves it dead until the next `ctx_clear`.

## Tests

`./run_all.sh` runs everything, and `./run_all.sh quick` a shorter version. Each page ends with what
tests that file. `sw/coverage.py` lists which instructions the reference programs use.
