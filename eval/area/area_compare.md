SRAM density: GenDP 28 nm 0.424 um2/bit -> 0.261 at 22 nm (design doc guessed 0.2-0.3)
GenDP-MT logic at 16 PEs (cells - flop memories): 11.46 - 4.39 Mbit x 2.40 = 0.92 mm2 (doc line 249: ~0.92)

| design | PEs | process | area (mm2) | how | per PE (mm2) |
|---|---|---|---|---|---|
| GenDP | 64 int + 4 FP | 28 nm | 5.39 | paper Table 7 | 0.079 |
| GenDP | 64 int + 4 FP | 22 nm (ideal scaling) | 3.33 | 5.39 x 0.617 | 0.049 |
| GenDP-MT | 16 | 22 nm | 15.39 (11.46 cells) | synthesized, memories as flops | 0.716 (cells) |
| GenDP-MT | 16 | 22 nm | 2.07 | estimate: logic 0.92 + 4.39 Mbit x 0.261 | 0.129 |
| GenDP-MT | 64 | 22 nm | 5.88 | estimate: 4 x logic + 8.35 Mbit (S2, S3) x 0.261 | 0.092 |
| GenDP-MT | 64 | 22 nm | 5.6-6.7 | design doc line 258 (also S1, the doc densities) | 0.087-0.105 |

Area ratio at 64 PEs, 22 nm: GenDP-MT / GenDP = 1.77x (ours), 1.68-2.01x (doc range).
Caveats: cells only (no wiring, no clock tree); GenDP-MT logic at 64 PEs is 4x the 16-PE logic (a guess); ideal scaling.

scale factor 0.617: GenDP 3.33 mm2, GenDP-MT 64 PEs 5.88 mm2, ratio 1.77x
scale factor 0.810: GenDP 4.37 mm2, GenDP-MT 64 PEs 6.56 mm2, ratio 1.50x
scale factor 0.900: GenDP 4.85 mm2, GenDP-MT 64 PEs 6.88 mm2, ratio 1.42x
second-context state after S2: 1.83 Mbit at 64 PEs -> 0.48 mm2 = 8% of the 64-PE estimate (doc: 2.88 Mbit, before S2)
BSW on GenDP's data (2048 pairs), per cycle per mm2 (EQUAL CLOCKS ASSUMED; clocks unknown):
| design | cycles for all pairs | area (mm2, 22 nm) | pairs per 1000 cycles per mm2 |
|---|---|---|---|
| GenDP, 64 PEs (16 arrays) | 183270 | 3.33 | 3.36 |
| GenDP-MT, 64 PEs (one array) | 3232007 | 5.88 | 0.108 |
GenDP-MT / GenDP, per cycle per mm2: 0.032x
