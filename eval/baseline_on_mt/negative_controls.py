#!/usr/bin/env python3
"""Negative controls for the GenDP-matched BSW, PairHMM and POA kernels (bsw_, phmm_, poa_gendp_kernel.py): a kernel with
one deliberate error must FAIL the same check the real runs use. Runs on the design's instruction-set simulator (sw/gmt_iss.py)
on a small cut of a real GenDP record (fast); the real kernels pass the same cases.
  PairHMM: every log-sum table entry +1 (1/65536 of a log2 unit); first record, 9 read rows x 20 haplotype bases.
  POA: gap open 11 instead of GenDP's 12; task 1 record 0, 13 sequence rows x 40 graph nodes.
  BSW: mismatch -3 instead of GenDP's -4; the first 16 pairs (8 two-lane tasks), checked against GenDP's golden file.
usage: python3 negative_controls.py
"""
import os, struct
os.environ.setdefault('GMT_K', '1'); os.environ.setdefault('GMT_TASKS', '1'); os.environ.setdefault('GMT_PES', '4'); os.environ['GMT_K'] = '16'
import bsw_gendp_kernel as B, phmm_gendp_kernel as P, phmm_gendp_model as PM, poa_gendp_kernel as Q, poa_gendp_model as QM
from gmt_iss import Sim, Mem
from gmt_asm import build


def iss(img, setup):
    m = Mem(); m.b[0x1000:0x1000 + len(img)] = img
    out = setup(m.b)
    args = list(struct.unpack_from('<7I', m.b, out[0] + 0x20))
    res = Sim(m, img, args, n_pe=4, spm_size=256).run()
    return m.b, res, out


lut_bad = P.lut()
for i in range(128, 256): lut_bad[i] = (lut_bad[i] + 1) & 0xFFFF
rl, hl, rows, hap = P.RECS[0]
rec = (9, 20, rows[:9], hap[:20]); exp = PM.gendp_phmm(9, 20, rows[:9], hap[:20], PM.init_of(20))
for name, img in (('PairHMM correct kernel', P.IMG), ('PairHMM every log-sum entry +1', build(2, P.SRC, lut_bad, sat=1, lshift=15))):
    _, res, _ = iss(img, lambda b: P.task(b, 0x100000, 0x600000, rec, 4))
    print(f'{name}: result {P.s32(res[0])}, GenDP model {exp}: {"PASS" if P.s32(res[0]) == exp else "FAIL"}')

r0 = Q.RECS[1][0]
pr = [[d for d in p if j - d >= -1] for j, p in enumerate(r0['preds'][:40])]
_, best = QM.gendp_poa(r0['y'][:13], r0['x'][:40], pr)
r = dict(y=r0['y'][:13], x=r0['x'][:40], preds=pr, best=best)
for name, img in (('POA correct kernel', Q.IMG), ('POA gap open 11', build(3, Q.SRC.replace('li a6, 12\n', 'li a6, 11\n'), Q.lut(), sat=1))):
    b, res, out = iss(img, lambda b: Q.task(b, 0x100000, 0x600000, r, 4))
    pr_ = Q.check(b, [res[2], res[0], res[1]], r, out[2])
    print(f'{name}: {"PASS" if not pr_ else "FAIL: " + "; ".join(pr_)}')

lut_b = B.lut()
for a in range(4):
    for b_ in range(4):
        if a != b_: lut_b[8 * a + b_] = -3 & 0xFFFF
for name, img in (('BSW correct kernel', B.IMG), ('BSW mismatch -3', build(1, B.SRC, lut_b, sat=1))):
    wrong = 0
    for k in range(8):
        b, res, out = iss(img, lambda m: B.task(m, 0x100000, 0x600000, B.PAIRS[2 * k], B.PAIRS[2 * k + 1], 4))
        for L in (0, 1):
            g = B.GOLD[2 * k + L]
            if (B.s16(res[0] >> 16 * L & 0xFFFF), B.s16(res[1] >> 16 * L & 0xFFFF)) != (g[0], g[4]): wrong += 1
    print(f'{name}: {wrong} of 16 pairs differ from GenDP golden: {"PASS" if not wrong else "FAIL"}')
