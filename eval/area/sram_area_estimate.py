#!/usr/bin/env python3
"""Area estimate for GenDP-MT if its memories were SRAM macros instead of flops. Arithmetic only, inputs cited.

Inputs:
  GenDP paper Table 7 (TSMC 28 nm): memory 2.845 mm2 for 200+208+136+276 = 820 KB of SRAM, total chip 5.391 mm2.
  GenDP-MT optimization.md (TSMC 22 nm, Genus, Nov 10, 16 PEs): 15.39 mm2 total = 11.46 cells + 3.94 nets;
    memories 4.39 Mbit as flops at 2.40 um2/bit; its own SRAM estimates 2.7-3.1 mm2 (16 PEs) and 5.6-6.7 mm2
    (64 PEs, with S1/S2/S3), both cells only, marked [Guessing], assuming 0.2-0.3 um2/bit.
Process scaling 28 -> 22 nm by (22/28)^2 is the textbook ideal; real SRAM/logic shrink less. Rough.
"""
s = (22 / 28) ** 2
gendp_bits = 820 * 1024 * 8
d28 = 2.845e6 / gendp_bits                    # um2 per bit, incl. periphery, GenDP's SRAM
print(f"GenDP SRAM density (28 nm, from paper): {d28:.3f} um2/bit; scaled to 22 nm: {d28 * s:.3f} um2/bit "
      f"(GenDP-MT doc assumed 0.2-0.3)")
mt_bits16 = 4.39e6
for name, d in (("GenDP-derived", d28 * s), ("doc low", 0.2), ("doc high", 0.3)):
    print(f"16 PEs, memories as SRAM at {d:.3f} um2/bit ({name}): {mt_bits16 * d / 1e6:.2f} mm2 of memory "
          f"(vs {mt_bits16 * 2.40 / 1e6:.1f} mm2 as flops)")
print(f"GenDP total 5.391 mm2 at 28 nm ~ {5.391 * s:.2f} mm2 at 22 nm (ideal scaling)")
print("GenDP-MT, its own estimates with SRAM (cells only, no nets): 16 PEs 2.7-3.1 mm2; 64 PEs 5.6-6.7 mm2")
print(f"Ratio GenDP-MT / GenDP (22 nm, cells vs total): 16 PEs {2.7 / (5.391 * s):.2f}-{3.1 / (5.391 * s):.2f}x, "
      f"64 PEs {5.6 / (5.391 * s):.2f}-{6.7 / (5.391 * s):.2f}x")
