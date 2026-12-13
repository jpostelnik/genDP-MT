#!/usr/bin/env python3
"""GenDP Nussinov whole-table estimates for every mapping measured on GenDP's simulator (RUN 0127), same equation as
gendp_estimate.py (model_equations.eq_cycles; T_TAIL = 16, STRIP_GAP = 256 assumed). Per PE, measured cost per stream word:
  1 row  / 32-bit : 2 cycles, 1 add-max   (gendp_microbench)          -> eq_cycles(n, P, 2),   work W(n)
  2 rows / 32-bit : 3 cycles, 2 add-max   (gendp_microbench_2row)     -> eq_cycles(n, 2P, 3),  work W(n);   needs 2n <= 512 (SPM)
  1 row  / 8-bit  : 2 cycles, 4 lanes     (gendp_microbench_simd)     -> eq_cycles(n, P, 2),   work 4 W(n): 4 different RNAs
  2 rows / 8-bit  : 3 cycles, 8 add-max   (gendp_microbench_2row_simd)-> eq_cycles(n, 2P, 3),  work 4 W(n)
8-bit mappings: GenDP's 8-bit lanes cannot exchange data, so the 4 lanes are 4 independent RNAs of the same (padded) length
(GenDP's BSW-style batching); scores fit a signed 8-bit lane only for n <= 255. "One RNA" = best 32-bit mapping.
P = 4 (one GenDP array; a 16-PE GenDP is four such arrays). Output: gendp_estimate_best.txt (add-max per cycle per PE).
"""
from model_equations import eq_cycles
W = lambda n: n * (n * n - 1) / 6
P = 4
rows = ['#    n | 1row32 | 2row32 | 1row8x4 | 2row8x4 | best one RNA (32-bit) | best batch of 4 RNAs (8-bit) | best overall']
for n in (64, 76, 120, 128, 254, 256, 350, 500):
    r1 = W(n) / eq_cycles(n, P, 2) / P
    r2 = W(n) / eq_cycles(n, 2 * P, 3) / P if 2 * n <= 512 else None
    s1 = 4 * W(n) / eq_cycles(n, P, 2) / P if n <= 255 else None
    s2 = 4 * W(n) / eq_cycles(n, 2 * P, 3) / P if n <= 255 and 2 * n <= 512 else None
    f = lambda v: '-' if v is None else f'{v:.3f}'
    one = max(v for v in (r1, r2) if v is not None)
    bat = max([v for v in (s1, s2) if v is not None], default=None)
    rows.append(f'{n:5d} | {f(r1)} | {f(r2)} | {f(s1)} | {f(s2)} | {f(one)} | {f(bat)} | {f(max(one, bat or 0))}')
open('gendp_estimate_best.txt', 'w').write('\n'.join(rows) + '\n')
print('\n'.join(rows))
