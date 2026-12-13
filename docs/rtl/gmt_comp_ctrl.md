# gmt_comp_ctrl.sv

The compute engine's control: bundle fetch, block and loop counters, the issue interlock, and the
IS, E1a, E1b, E2, WB pipeline. The largest module, and the one where spec 5.7 lives. E1 is split at the
multiplier output (`spec/optimization.md`, PD6); signals named `e1_*` belong to E1a.

- **Spec:** 5.2, 5.5, 5.7, 5.8.
- **Instantiated by:** `gmt_pe`. **Instantiates:** `gmt_slot_dec` (x 2), `gmt_gather`, `gmt_spm_map`
  (x 5), `gmt_sram_1rw` (one bank per context).

## Pipeline

| Stage | Work here |
|---|---|
| IS | Decide `can` and `issue`. Pop streams, start SPM reads, advance AGUs and counters |
| E1a | Read registers, select operands. `gmt_cu` runs the product arrays on in0, in1 (`opnd_o`) |
| E1b | Operands registered from E1a and bypassed from WB (`opnd_b_o`). `gmt_cu` runs ALU A, ALU B, the multiplier round, and the LUT. The only stage that holds |
| E2 | `gmt_cu` runs ALU C and updates ACCR |
| WB | Write RF, SPM, SOUT, SQ, SLAST |

Streams pop at IS, so a stalled bundle has popped nothing: that makes issue atomic, which makes a context
switch safe at any cycle. Everything past IS is committed, and `freeze` only stops issue.

## Issue conditions

`can` combines the rules of spec 5.7:

| Rule | Signal |
|---|---|
| RF or ACC hazard, multiplier inputs | `haz`, the write masks of the bundles in E1a and E1b against in0, in1 of MUL slots (`rmm`) |
| RF or ACC hazard, other operands | Not at issue: `e1_wait` holds the bundle in E1a instead |
| SIN, SQ data available | `sin_valid_i`, `sqr_valid_i` |
| Link and write queue credits | `lo_credit_i`, `sqw_credit_i` |
| SPM read after write | `reads_blocked`, using `spw_pend` |
| Control engine on SPM | `k_spm_i`: no issue that reads SPM, and no pre-read, this cycle |
| SLAST order | `sl_pend` |
| Freeze | `freeze_i` |
| Bank conflict | `do_pre1`, `do_pre2`, `pcap1`, `pcap2`: one more cycle per conflict |

**Bypass, twice.** A result in WB reaches E1a operand select (`g_in`) and the E1b operands (`g_inb`).
The multiplier reads in0 and in1 in E1a, so a bundle that multiplies a result issues 3 cycles after its
producer. Everything else reads in E1b, so any other dependent bundle issues 2 cycles after. ACC0 and
ACC1 are read again in E1b, since ACCR changes at the end of E2. A bypass from E2 would put ALU C in
front of the multiplier array, which is what the split took apart.

**Registered bypass select.** The E1b bypass select is computed a cycle early into `e1b_bsel`: the
bundle in E2 now is the one in WB next cycle, since E2 never stalls, and the operand field in E1b next
cycle is E1a's if E1b moves, else its own. In E1b the select is a flop output, not a compare.

**Gather address.** `gmt_gather` gives all three index forms; all are mapped (`m2b`, `m2h`, `m2w`)
beside slot decode, and the reading slot's format picks one.

**E1b operands.** `e1b_op` takes E1a's operands when E1b moves, and its own bypassed value while E1b
holds: a producer in WB this cycle has left WB by the next, and the register would otherwise keep the
stale value it read from the RF in E1a.

**Holds.** `e1b_hold` is a CU hold (LUT) or a one-cycle gap behind a bundle in E2 that has two SPM
writes to one bank. `e1b_adv_o` tells both CUs. E1a waits behind a held E1b, and also when its bundle
reads a result of the bundle in E1b (`e1_wait`, from `e1_rm` against `e1b_wm`): moving on would put the
producer in E2, past the WB bypass. Issue cannot check this alone, because an E1b hold lets the next
bundle into an empty E1a and closes the gap after both have issued. IS waits behind a waiting E1a.

## SPM

Reads start at issue, data arrives in E1a as `rd0_raw` to `rd2_raw`. If two reads share a bank, the
pre-read path takes an extra cycle and keeps the value in `pre1_val` or `pre2_val`. Reads that wait in
E1a behind a held E1b are caught in `e1_h*`, since SRAM output changes on the next read.

A bundle with two SPM writes to one bank retires the second a cycle later through `wb2_*`. The bundle
behind it waits one cycle in E1b while it is in E2, so the two never reach WB together and WB never
stalls. The gap used to be an issue bubble (`block_next`), which a LUT hold in E1 could swallow: the
next bundle then reached WB in the WB2 cycle and could overwrite the second write.
`sw/test_random.py --directed` covers it.

## Loops and blocks

`repcnt`, `lrem` run LOOP bundles. `lrem` 0 means "start the count", which is how every pass of a block
gets the full `REPCNT`. `blk_left` repeats the block. AGUs are not reset between passes.

A LOOP bundle with `REPCNT = 0` is skipped without issuing: `step_skip`. Skipping or running past the last
address without END is ILLEGAL_COMP.

## Watch out for

- `e1_first` marks the first E1a cycle of a bundle. Later cycles of a waiting bundle use the `e1_h*`
  copies.
- `e1_act_o` is low while `e1_wait` holds, so the CUs load a bubble into E1b.
- `active` falls when the last bundle issues, not when it retires. CWAIT also needs `pipe_empty_o`.
- `fault_o` is `can && illegal` rather than just `illegal`: a bad bundle waiting on a stream has not
  faulted yet, in the same way that it has not issued.

## Assertions and trace

`GMT_ASSERT`: no issue under freeze, no issue outside the window. `GMT_TRACE`: a rolling hash of results,
printed at each block end. `sw/test_trace.py` compares it with the ISS.

**Tested by:** all reference programs, `sw/test_random.py` (random bundles, formats, and hazards;
`--directed` for fixed pipeline shapes).
