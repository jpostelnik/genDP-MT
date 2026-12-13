# gmt_csr.sv

The host's view of the device: an AXI4-Lite slave, the CSR map, the 8-entry task queue, and interrupts.

- **Spec:** 10.2, 10.5.
- **Instantiated by:** `gmt_top`. Runs from `rst_b`, not `rst_core`, so it stays responsive during
  SOFT_RESET.

## Ports

| Group | Signals |
|---|---|
| AXI4-Lite | `s_aw*`, `s_w*`, `s_b*`, `s_ar*`, `s_r*`. All ready and valid outputs are registers |
| To the core | `enable_o`, `soft_reset_o`, `split_o`, `mode_chg_o`, `quantum_o`, `sw_thresh_o`, `watchdog_o`, `abort_o` |
| Task queue | `task_valid_o`, `task_addr_o`, `task_pop_i` |
| From the core | `state_i`, `pc_i`, `desc_i`, `fault_i`, `perf_*_i`, `busy_i`, `irq_done_i`, `irq_fault_i` |

## How it works

**Writes.** AW and W are captured independently into `aw_a`, `w_d`. When both are held, `wr_do` acts on
them for one cycle and raises B. Ready outputs come from next-state logic (`aw_got_n`, `bvalid_n`), so
they are real flops, per spec 13.5.

**Reads.** A read takes three steps: capture the address in `ra`, decode with `ar_pend` high, answer.
Registering the address first keeps the decode off the input path.

**Task queue.** A ring `tq` with `tq_h`, `tq_t`, `tq_n`. A push while full is dropped and sets
`q_overflow`, which any CTRL write clears.

**Interrupts.** `irq_status` bits are set by pulses from `gmt_sched` and cleared by W1C. `irq_o` is the
registered AND with `irq_enable`.

**SOFT_RESET.** `soft_now` puts the CSRs and the queue back to reset values in the same cycle, and
`soft_reset_o` starts the core's reset in `gmt_top`. The AXI4-Lite handshake keeps running through it.

**MODE (0x02C).** Bit 0 SPLIT: 1 runs one task per slice, 0 joins the slices into one array. A
write takes effect only with more than one slice, `busy_i` low, and the queue empty, else it is
ignored. A change pulses `mode_chg_o` for a cycle, which drops the loader's image residency. SPLIT
resets to 0 and SOFT_RESET clears it. CFG reports `N_SLICE` in `[20:17]`.

**Abort.** A write of 1 to CTX_ABORT pulses `abort_o[c]`. The context index comes from the address:
`aw_a[11:6] - 4`.

## Watch out for

- CTX_FAULT reads the last fault of a context, and is cleared only when a new task binds.
- Reads of write-only or unmapped offsets return 0, and writes to read-only offsets do nothing.
- `tq_n` is updated with `push` as a blocking local, so a push and a pop in one cycle net to zero.

**Tested by:** `sw/test_host.py` (SOFT_RESET, ID, CFG, unmapped reads, ENABLE, IRQ, MODE with one
slice), `sw/test_misc.py` (queue overflow, IRQ_ON_DONE), `sw/test_batched.py --mode` (MODE writes
while busy, switches both ways).
