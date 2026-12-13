#!/usr/bin/env python3
"""Sensitivity of the GenDP Nussinov estimate (gendp_estimate.py) to its two ASSUMED constants and to 8-bit SIMD packing.
Same equation (model_equations.eq_cycles); n = 254, P = 4 (the ablation point) and n = 128, P = 4.
  T_TAIL (cycles per column after the last value; assumed 16) and STRIP_GAP (cycles between strips; assumed 256)
  c = cycles per add-max per PE: 2 measured (one RF-write move + one compute per value, gendp_microbench);
  c = 0.5 is an UPPER BOUND for GenDP using its 4 x 8-bit SIMD mode (one 32-bit move carries 4 packed 8-bit values;
  Nussinov scores are <= n/2 <= 255 for n <= 510, so 8 bits suffice). Not simulated: no 8-bit Nussinov kernel exists for GenDP.
GenDP-MT reference: A column of ablation_table.md (RTL, 4 PEs, ideal memory).
Output: gendp_estimate_sensitivity.txt
"""
import re
import model_equations as M

mt = {}
for line in open('ablation_table.md'):
    c = [x.strip() for x in line.split('|')]
    if len(c) > 4 and c[1] == '4' and c[2] == '1': mt[int(c[3])] = float(re.match(r'[\d.]+', c[4]).group())
out = ['# n  P  T_TAIL  STRIP_GAP  c  | GenDP add-max/cycle/PE | GenDP-MT (RTL) | GenDP-MT / GenDP']
for n in (128, 254):
    for tt, gap, c in ((16, 256, 2), (0, 0, 2), (0, 256, 2), (16, 0, 2), (32, 512, 2), (16, 256, 0.5), (0, 0, 0.5)):
        M.T_TAIL, M.STRIP_GAP = tt, gap
        cyc = M.eq_cycles(n, 4, c)
        g = n * (n * n - 1) / 6 / cyc / 4
        out.append(f'{n} 4 {tt} {gap} {c} | {g:.3f} | {mt[n]:.2f} | {mt[n] / g:.2f}x')
open('gendp_estimate_sensitivity.txt', 'w').write('\n'.join(out) + '\n')
print('\n'.join(out))
