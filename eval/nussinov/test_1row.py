#!/usr/bin/env python3
"""
Correctness of the 1-row-per-PE Nussinov variant on the RTL: full table vs the design's reference
(golden.nussinov via gmt_cases.nussinov_check), across n (including n not a multiple of N_PE) and N_PE.
Also runs the design's own I32 2-row kernel on the same RNA for a cycle comparison.
usage: python3 test_1row.py   (env GMT_PES="4 16", GMT_NS="1 2 5 8 17 40 64 100 128", GMT_LAT=1)
Input fix (Dec 1): sequences are drawn from ONE random generator (an earlier version made a new generator per base,
giving a single repeated letter).
"""
import os, sys, random, struct
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import nussinov_1row as V
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw'); os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E, gmt_cases as C, rtl_run

PES = [int(x) for x in os.environ.get('GMT_PES', '4 16').split()]
NS = [int(x) for x in os.environ.get('GMT_NS', '1 2 5 8 17 40 64 100 128').split()]
LAT = int(os.environ.get('GMT_LAT', '1'))
img1 = V.image_1row()
img2 = C.image_nussinov('I32')


def run(seq, pe, one_row):
    mem = bytearray(E.MEMSZ)
    img = img1 if one_row else img2
    mem[0x1000:0x1000 + len(img)] = img
    mk = V.task_1row if one_row else (lambda *a: C.nussinov_task(*a, fmt='I32'))
    t = mk(mem, 0x10000, 0x700000, seq, 3, pe, 0x1000, len(img))
    sc = [f'lat {LAT} {LAT} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000'] + E.perf_reads()
    rc, out, res = rtl_run.run(mem, pe, sc, [(t['status'], 32), (0, E.MEMSZ)], timeout=3000)
    st = struct.unpack('<8I', res[t['status']])
    if rc != 0 or st[0] != 0:
        return None, f'FAILED rc={rc} status={st[0]}'
    bad, _ = C.nussinov_check(bytearray(res[0]), t)
    return st[4], ('exact' if not bad else f'MISMATCH {len(bad)} cells, first {bad[:3]}')


fails = 0
print(f'L2 latency {LAT}. Full table checked for every run.\n')
print('| N_PE | n | 1-row cycles | 1-row result | I32 2-row cycles | 2-row result |')
print('|---|---|---|---|---|---|')
for pe in PES:
    for n in NS:
        seq = (lambda _r: ''.join(_r.choice('ACGU') for _ in range(n)))(random.Random(n))
        c1, r1 = run(seq, pe, True)
        c2, r2 = run(seq, pe, False)
        fails += (r1 != 'exact') + (r2 != 'exact')
        print(f'| {pe} | {n} | {c1} | {r1} | {c2} | {r2} |', flush=True)
print(f'\nnon-exact runs: {fails}')
sys.exit(1 if fails else 0)
