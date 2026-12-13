# gmt_sram_1rw.sv

The single-port SRAM wrapper, and the only memory primitive. With `GMT_MACROS` defined, as the Genus
scripts define it, each geometry of the default config is an ARM CLN22ULL macro; otherwise, and for
any other geometry, it is flops. Verilator and Yosys see only the flops. `syn/asap7/` has its own copy
for ASAP7.

- **Spec:** 13.5.
- **Parameters:** `WORDS`, `WIDTH`, `MASK_W` (write-enable groups).

## Behavior

| Inputs | Effect |
|---|---|
| `en_i = 1`, `we_i = 0` | Read. `rdata_o` is valid next cycle |
| `en_i = 1`, `we_i = 1` | Write groups selected by `wmask_i`. `rdata_o` keeps its value |
| `en_i = 0` | Nothing. `rdata_o` keeps its value |

`rdata_o` holds until the next read. Some callers depend on that: fetch reads the same address across
stalls by simply not asking.

## Macros

`flow/gen_macros.sh` compiles them into `flow/sram/<name>/` (liberty, LEF, Verilog, GDS2; ARM IP, not
in git). Instances and areas at the default config, 64 PEs and 2 contexts:

| Use | Words x bits | Mask groups | Macro | Instances | Area each | Module |
|---|---|---|---|---|---|---|
| L1 data, one way | 256 x 128 | 16 | `gmt_rf256x128wm` | 64 | 12490 um2 | `gmt_l1_bank` |
| L1 tags | 64 x 64 | 4 | `gmt_rf64x64wm` | 16 | 3916 um2 | `gmt_l1_bank` |
| SPM bank | 512 x 32 | 2 | `gmt_rf512x32wm` | 128 | 6732 um2 | `gmt_spm` |
| PE control code | 256 x 64 | 1 | `gmt_rf256x64` | 128 | 6654 um2 | `gmt_ctrl_core` |
| Compute code | 32 x 128 | 1 | `gmt_rf32x128` | 128 | 5532 um2 | `gmt_comp_ctrl` |
| LUT | 256 x 16 | 1 | `gmt_rf256x16` | 256 | 2715 um2 | `gmt_lut` |
| AC control code | 512 x 64 | 1 | `gmt_rf512x64` | 2 | 10795 um2 | `gmt_ctrl_core` |
| Loop FIFO bank | 3072 x 32 | 1 | `gmt_sp3072x32` | 2 | 26870 um2 | `gmt_loop_fifo` |

724 macros, 8.19 Mbit, 4.05 mm2 (flops would be about 19.7 mm2 at 2.40 um2 per bit). `rf` is the
`rf_sp_hde_svt_mvt` register-file compiler, which takes 16 to 512 words at mux 2; the L1's 256-word ways
are too small for the SRAM compilers (512 words or more). `sp` is `sram_sp_hde_svt_mvt`, for the one
array past the register file's 2048-word limit.

How the wrapper drives them:
- `cen = !(en_i && (!we_i || |wmask_i))`, `gwen` (or `wen` on one-group macros) `= !we_i`. A write with
  every group masked off disables the macro, so it does not turn into a read.
- The macros only have a bit-write mask: group `k` drives bits `k*G` to `k*G+G-1`, active low.
- The macros' `q` changes only on a read, which is the wrapper's contract.
- Margin and assist pins at the compilers' 0.8 V defaults: `EMA` 100, `EMAW` 01, `EMAS` 0, `WABL` 1,
  `WABLM` 01 (register files) or 00 (SRAM), `RAWL` 0, `RAWLM` 00, `RET1N` 1, `STOV` 0.

Another config (for example 16 PEs, whose L1 ways are 1024 words) falls back to flops for the shapes
that have no macro. Add a line to `gen_macros.sh` and a branch here for each new shape.

**Tested by:** every system test (flops). Contents start unknown: run with random initial state in
`run_all.sh`. The macro mapping: `tb/sram/run.sh` (VCS) runs each macro's ARM model against the flops
under random reads, writes, partial and empty masks, and idle cycles, about 8000 compared reads per
macro, and catches a flipped mask polarity and a missing `cen` guard. The flops branch: Yosys
sequential equivalence (`equiv_simple -seq 2`, `equiv_induct`) against the wrapper as it was before
the macros, with its memory in a block named `g_flops` so the two memories pair up, proven at 8 x 24
with 3 groups, 16 x 32 with 2, 16 x 128 with 16, and 32 x 16 with 1.
