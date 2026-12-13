#!/usr/bin/env python3
"""Area of GenDP-MT with SRAM instead of flops (estimate), vs GenDP; and BSW work per cycle per mm2 on GenDP's data.
Arithmetic only; every input cited. No synthesis was run by us.

Inputs:
  GenDP paper Table 7 (TSMC 28 nm): total 5.391 mm2; memory 2.845 mm2 for 820 KB SRAM -> 0.424 um2/bit.
  Ideal scaling 28 -> 22 nm: (22/28)^2 = 0.617 (real designs shrink less).
  design_docs_main_fc76142/optimization.md (TSMC N22, Genus, 16 PEs, Nov 10):
    line 40: 11.46 mm2 cells; line 53: memories 4.39 Mbit, ~10.5 mm2 of the cells as flops (2.40 um2/bit)
    line 249: remaining logic ~0.92 mm2 at 16 PEs, ~4x at 64 PEs [design doc's guess]
    lines 218-220, 241-242: 64 PEs = 16.74 Mbit; S2 removes 2.10, S3 removes 6.29 (both applied in RTL now)
    line 258: design doc's estimate at 64 PEs with SRAM (+S1, S2, S3): 5.6-6.7 mm2 of cells [Guessing]
  BSW on GenDP's data: ../baseline_on_mt/bsw_gendp_kernel.md (RUN 0139; GenDP-MT running a kernel that computes GenDP's BSW).
"""
import re
s = (22 / 28) ** 2
d28 = 2.845e6 / (820 * 1024 * 8); d22 = d28 * s
logic16 = 11.46 - 4.39 * 2.40          # cells minus flop memories, 16 PEs
bits64 = 16.74 - 2.10 - 6.29            # after S2, S3
our16 = logic16 + 4.39 * d22
our64 = 4 * logic16 + bits64 * d22
gendp22 = 5.391 * s
print(f'SRAM density: GenDP 28 nm {d28:.3f} um2/bit -> {d22:.3f} at 22 nm (design doc guessed 0.2-0.3)')
print(f'GenDP-MT logic at 16 PEs (cells - flop memories): 11.46 - 4.39 Mbit x 2.40 = {logic16:.2f} mm2 (doc line 249: ~0.92)\n')
print('| design | PEs | process | area (mm2) | how | per PE (mm2) |')
print('|---|---|---|---|---|---|')
print(f'| GenDP | 64 int + 4 FP | 28 nm | 5.39 | paper Table 7 | {5.391 / 68:.3f} |')
print(f'| GenDP | 64 int + 4 FP | 22 nm (ideal scaling) | {gendp22:.2f} | 5.39 x 0.617 | {gendp22 / 68:.3f} |')
print(f'| GenDP-MT | 16 | 22 nm | 15.39 (11.46 cells) | synthesized, memories as flops | {11.46 / 16:.3f} (cells) |')
print(f'| GenDP-MT | 16 | 22 nm | {our16:.2f} | estimate: logic {logic16:.2f} + 4.39 Mbit x {d22:.3f} | {our16 / 16:.3f} |')
print(f'| GenDP-MT | 64 | 22 nm | {our64:.2f} | estimate: 4 x logic + {bits64:.2f} Mbit (S2, S3) x {d22:.3f} | {our64 / 64:.3f} |')
print(f'| GenDP-MT | 64 | 22 nm | 5.6-6.7 | design doc line 258 (also S1, the doc densities) | {5.6 / 64:.3f}-{6.7 / 64:.3f} |')
print(f'\nArea ratio at 64 PEs, 22 nm: GenDP-MT / GenDP = {our64 / gendp22:.2f}x (ours), {5.6 / gendp22:.2f}-{6.7 / gendp22:.2f}x (doc range).')
print('Caveats: cells only (no wiring, no clock tree); GenDP-MT logic at 64 PEs is 4x the 16-PE logic (a guess); ideal scaling.\n')
# sensitivity to the 28 -> 22 nm area factor (ideal (22/28)^2 = 0.617 is optimistic for TSMC's 22 nm, a 28 nm derivative)
for f in (0.617, 0.81, 0.9):
    g = 5.391 * f; d = d28 * f; m = 4 * logic16 + bits64 * d
    print(f'scale factor {f:.3f}: GenDP {g:.2f} mm2, GenDP-MT 64 PEs {m:.2f} mm2, ratio {m / g:.2f}x')
# multithreading memory cost after the control memory was halved (S2): the doc's 45 Kbit per PE per extra context includes
# 512 control words x 64 bits; with 256 words that part halves
mt_bits = (45e3 - 512 * 64 / 2) * 64 / 1e6
print(f'second-context state after S2: {mt_bits:.2f} Mbit at 64 PEs -> {mt_bits * d22:.2f} mm2 = {100 * mt_bits * d22 / our64:.0f}% of the 64-PE estimate (doc: 2.88 Mbit, before S2)')


t = open('../baseline_on_mt/bsw_gendp_kernel.md').read()
K = int(re.search(r'First (\d+) pairs', t).group(1))
gchip = float(re.search(r'in parallel -> ~(\d+) cycles', t).group(1))
mt64 = int([l.split('|') for l in t.splitlines() if l.startswith('| GenDP-MT') and l.split('|')[2].strip() == '64'][0][5])
print(f'BSW on GenDP\'s data ({K} pairs), per cycle per mm2 (EQUAL CLOCKS ASSUMED; clocks unknown):')
print('| design | cycles for all pairs | area (mm2, 22 nm) | pairs per 1000 cycles per mm2 |')
print('|---|---|---|---|')
print(f'| GenDP, 64 PEs (16 arrays) | {gchip:.0f} | {gendp22:.2f} | {1000 * K / gchip / gendp22:.2f} |')
print(f'| GenDP-MT, 64 PEs (one array) | {mt64} | {our64:.2f} | {1000 * K / mt64 / our64:.3f} |')
print(f'GenDP-MT / GenDP, per cycle per mm2: {(K / mt64 / our64) / (K / gchip / gendp22):.3f}x')
