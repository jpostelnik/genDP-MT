#!/usr/bin/env python3
"""Combine the Nussinov ablation runs into one table (reads raw outputs; no simulation).
A baseline I16 2-row 2ctx, B lanes off (I32 2-row), C + 2nd compute unit/SPM bank off (I32 1-row) [gendpmt_ablation*.md],
MT off = I16 2-row on a 1-context build with matching SPM_SIZE [gendpmt_ablation_mtfix.md; RUN 0058's MT-off rows were invalid].
D = plain GenDP estimate (2 cycles/value measured on GenDP's simulator), add-max/cycle/PE, from gendp_estimate.txt (P=4,16 only)."""
import re
rows = {}
def load(f, keep=None):
    for line in open(f):
        c = [x.strip() for x in line.split('|')]
        if len(c) > 7 and c[1].isdigit():
            pe, lat, n, cfg, cyc = int(c[1]), int(c[2]), int(c[3]), c[4], c[5]
            if keep and not keep(cfg): continue
            rows[(pe, lat, n, cfg.split(' (')[0])] = (int(cyc), c[-2])
load('gendpmt_ablation.md', keep=lambda s: not s.startswith('MT off'))
load('gendpmt_ablation_1row.md')
load('gendpmt_ablation_mtfix.md', keep=lambda s: s.startswith('MT off'))
est = {}
for line in open('gendp_estimate.txt'):
    if line[0] != '#':
        f = line.split(); est[(int(f[1]), int(f[0]))] = float(f[4])
macs = lambda n: n * (n * n - 1) // 6
print('add-max operations per cycle per PE (higher is better); in brackets: ratio to the step above\n')
print('| N_PE | L2 lat | n | A default (I16, 2 rows) | B lanes off (I32, 2 rows) | C + 1 row/PE (I32) | D GenDP estimate | MT off (vs A) |')
print('|---|---|---|---|---|---|---|---|')
for (pe, lat, n) in sorted({k[:3] for k in rows}):
    g = lambda k: rows.get((pe, lat, n, k))
    a, b, c, m = g('baseline'), g('lanes off'), g('1 row/PE'), g('MT off')
    v = lambda r: macs(n) / r[0] / pe if r else None
    va, vb, vc, vm = v(a), v(b), v(c), v(m)
    vd = est.get((pe, n if n != 254 else 256)) if pe in (4, 16) and lat == 1 else None
    f = lambda x, prev: '-' if x is None else (f'{x:.2f}' + (f' [{x / prev:.2f}x]' if prev else ''))
    print(f'| {pe} | {lat} | {n} | {f(va, None)} | {f(vb, va)} | {f(vc, vb)} | {f(vd, vc)} | {f(vm, va)} |')
print('\nD: GenDP estimate at n = 256 shown for n = 254. Checks vs reference: see source files (exact for n <= 128).')
