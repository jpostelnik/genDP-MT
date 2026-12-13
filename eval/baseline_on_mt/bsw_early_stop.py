#!/usr/bin/env python3
"""How much work GenDP's BSW early stop skips on the 2,048 pairs of section 9.
GenDP's BSW program (scripts/bsw_instruction_generator.py: tmp = m == 0, exit0) stops a lane after a row whose best H is 0; a
batch of 4 lanes (GenDP's 8-bit SIMD) runs until every lane has stopped or the batch's longest reference ends. This computes,
with GenDP's recurrence (as in bsw_gendp_kernel.py), the row at which each pair would stop, and the rows a 4-pair batch runs with
and without the stop. Estimate: the H(i-1, -1) border uses h0 - (7 + i - 1) as in the kernel's row words.
usage: python3 bsw_early_stop.py
"""
import os
os.environ.setdefault('GMT_K', '2048')
import bsw_gendp_kernel as B


def exit_row(q, t, h0):
    n = len(q); Hup = B.row_m1(h0, n); Eup = [0] * n
    for i, tb in enumerate(t):
        F = 0; Hdiag = max(h0 - (7 + i - 1), 0) if i else h0
        H = [0] * n; E = [0] * n; m = 0
        for j in range(n):
            s = (1 if q[j] == tb else -4) if q[j] < 4 and tb < 4 else -1
            hd = Hdiag + s if Hdiag > 0 else 0
            h = max(hd, Eup[j], F); t_ = max(hd - 7, 0)
            E[j] = max(Eup[j] - 1, t_); F = max(F - 1, t_)
            Hdiag = Hup[j]; H[j] = h; m = max(m, h)
        if m == 0: return i + 1, len(t)
        Hup, Eup = H, E
    return len(t), len(t)


R = [exit_row(*p) for p in B.PAIRS]
full = early = 0
for b in range(0, len(R), 4):
    g = R[b:b + 4]; mt = max(x[1] for x in g)
    full += mt; early += min(mt, max(x[0] for x in g))
print(f'{len(R)} pairs; pairs that reach a row with best H = 0 before their last row: {sum(1 for e, t in R if e < t)}')
print(f'GenDP batches of 4: rows run without the stop {full}, with it {early}: {100 * (1 - early / full):.1f}% fewer rows')
