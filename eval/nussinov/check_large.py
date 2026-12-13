#!/usr/bin/env python3
"""Correctness of GenDP-MT's Nussinov for tables LONGER than 128 (the design's eval reads back only n <= 128).
Same task builder and sequences as the design's eval.nussinov_run (random ACGU seeded by n, I16 kernel, L = 3) for
n = 254 and 510, plus the real 350-base RNaseP RNA; full table read back and compared cell by cell with the reference
(gmt_cases.nussinov_check -> golden.nussinov). 4 PEs, L2 latency 1 (the RUN 0034 / 0035 settings). Also prints cycles,
which should equal the earlier runs' cycle counts.
"""
import os, sys, random, struct
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw'); os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E, gmt_cases as C, rtl_run
cases = [(f'random n={n}', (lambda _r: ''.join(_r.choice('ACGU') for _ in range(n)))(random.Random(n))) for n in (254, 510)]
cases.insert(1, ('rfam_RNaseP_bact_a_350', open('/mnt/r/code/570/eval/nussinov/seqs/rfam_RNaseP_bact_a_350.txt').read().strip()))
print('| sequence | n | N_PE | cycles | cells checked | wrong cells | N(0,n-1) |')
print('|---|---|---|---|---|---|---|')
for name, seq in cases:
    n, pe = len(seq), 4
    mem = bytearray(E.MEMSZ); img = C.image_nussinov('I16'); mem[0x1000:0x1000 + len(img)] = img
    t = C.nussinov_task(mem, 0x10000, 0x700000, seq, 3, pe, 0x1000, len(img), 'I16')
    sc = ['lat 1 1 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 400000000']
    rc, out, res = rtl_run.run(mem, pe, sc, [(t['status'], 32), (0, E.MEMSZ)], timeout=3000)
    st = struct.unpack('<8I', res[t['status']]); assert rc == 0 and st[0] == 0, out[-300:]
    bad, top = C.nussinov_check(bytearray(res[0]), t)
    print(f'| {name} | {n} | {pe} | {st[4]} | {n * (n + 1) // 2} | {len(bad)} | {top} |', flush=True)
