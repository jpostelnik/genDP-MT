# gmt_loader.sv

Reads descriptors and kernel images, writes status records, and holds the per-context descriptor fields.
Talks to AXI directly, not through L1.

- **Spec:** 9.6, 10.3, 10.4, 10.6.
- **Instantiated by:** `gmt_top`.

## Ports

| Group | Signals |
|---|---|
| Bind | `bind_req_i`, `bind_ctx_i`, `bind_addr_i`, `busy_o`, `done_o`, `done_ctx_o`, `done_fault_o`, `done_nostatus_o` |
| Status write | `st_req_i`, `st_addr_i`, `st_data_i`, `st_done_o` |
| Descriptor fields | `args_o`, `mem_base_o`, `mem_size_o`, `spm_*_o`, `loop_*_o`, `waymask_o`, `status_addr_o`, `irq_on_done_o`, `kmode_o`, `desc_addr_o` |
| Clear | `inval_o` (L1 valid bits), `ctx_clear_o` (banked state of one context) |
| Image bus | `ld_*_we_o` per context, `ld_addr_o`, `ld_data_o`, shared by all PEs and the AC |
| AXI | One read client, one write client |

## State machine

| State | Work |
|---|---|
| `L_IDLE` | Status records first, then a bind |
| `L_DESC` | Read 4 beats into `dw` |
| `L_CHECK` | Check MAGIC, copy fields, clear L1 unless KEEP_L1, skip the image if resident |
| `L_HDR`, `L_HCHK` | Read the 32-byte image header into `hw`, check it with `hdr_ok` |
| `L_LOAD` | Walk the payload through the image bus |
| `L_DRAIN` | Wait for the AR generator, record the image as resident, set KMODE |
| `L_FIN` | Pulse `ctx_clear`, report done |
| `L_FAIL` | Wait for reads in flight, report the fault |
| `L_ST_AW`, `L_ST_W`, `L_ST_B` | Write the 32-byte status record, wait for B |

## Details

**AR generator.** Bursts of up to 16 beats, cut at 4 KB boundaries by `to4k`. It runs alongside the state
machine: a state loads `g_addr` and `g_left` and consumes beats as they arrive.

**Payload walker.** `sec` steps through AC code, control code, compute code, LUT. Items per beat differ
by section (`per_beat`: 2, 2, 1, 8), and `beat_i` indexes within the beat. `r_ready_o` holds off the next
beat until the current one is used up.

**Header check.** `hdr_ok` needs the magic, each section within its memory, and sizes that add up to
IMG_BYTES. It also needs a 16-byte aligned IMG_ADDR.

**Residency.** `img_v`, `img_kid`, `img_addr` remember each context's image. A reload clears `img_v`
first, so a failed load cannot look resident later.

**Defaults.** A descriptor `SPM_SIZE` or `LOOP_SIZE` of 0 selects an equal share per context. The
share is by the context within its slice, since each slice has its own PEs and loop FIFO.

**Contexts.** All per-context state is indexed by the global context (`NG_CTX` entries). The image
bus write enables are per global context; `gmt_top` routes them to that slice's PEs and AC, or to
every PE when joined. `flush_i` (MODE changed) clears all of `img_v`: joined and split write different
PEs' banks for the same context number, so no residency survives a switch.

## Watch out for

- A bad descriptor sets `nostatus`, since STATUS_ADDR is untrusted. A bad image still writes a record.
- `ctx_clear` also runs on the resident path. A skipped load still gets clean banked state.
- A bind and a status request can arrive together. Status wins in `L_IDLE`.
- Low address bits are dropped on descriptor and status bursts, so a bad address cannot cross 4 KB.

**Tested by:** `sw/test_host.py` (AXI errors on descriptor and image, residency, FORCE_RELOAD),
`sw/test_rtl.py` (bad magic in image and descriptor), `sw/test_batched.py --mode` (residency across
MODE switches; it fails with the flush removed).
