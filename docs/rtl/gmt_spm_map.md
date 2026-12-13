# gmt_spm_map.sv

Turns a flat, window-relative SPM address into bank and offset, and flags addresses outside the window.
Combinational.

- **Spec:** 6.5, 8.2.
- **Instantiated by:** `gmt_comp_ctrl` (AGU0, AGU1, gather, WPTR0, WPTR1), `gmt_pe` (MV addresses).

## Mapping

```
offset = base + (a mod size)
bank   = a >= size
bad    = a >= 2 * size
```

`r_o` is `{bad, bank, offset}`. `size` is a power of 2 (spec 8.2), so the modulo is a mask.

A context's window is the same offsets in both banks, so flat addresses run 0 to `2 * size - 1`, with
bank 1 starting at `size`.

**Tested by:** `sw/test_rtl.py` (WINDOW faults), all programs at N_CTX 1, 2, and 4.
