#!/usr/bin/env python3
"""
Does sequence content change GenDP-MT's Nussinov cycle count? Same flow as gendpmt_rtl_rfam.py.
For each real Rfam RNA (n <= 1022), run it and 3 random ACGU sequences of the SAME length (seeds 1-3) on the RTL,
4 and 16 PEs, L2 latency 1. Same length -> same work n(n^2-1)/6, so any cycle difference comes from content.
Output: gendpmt_rtl_real_vs_random.md
Input fix (Dec 1): sequences are drawn from ONE random generator (an earlier version made a new generator per base,
giving a single repeated letter).
"""
import os, sys, glob, struct, random
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw'); os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E, gmt_cases as C, rtl_run

def cycles(seq, pe):
    n = len(seq)
    mem = bytearray(E.MEMSZ); img = C.image_nussinov('I16'); mem[0x1000:0x1000 + len(img)] = img
    t = C.nussinov_task(mem, 0x10000, 0x700000, seq, 3, pe, 0x1000, len(img), 'I16')
    sc = ['lat 1 1 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000'] + E.perf_reads()
    chk = n <= 128
    rc, out, res = rtl_run.run(mem, pe, sc, [(t['status'], 32)] + ([(0, E.MEMSZ)] if chk else []), timeout=3000)
    st = struct.unpack('<8I', res[t['status']]); assert rc == 0 and st[0] == 0, out[-300:]
    if chk: assert not C.nussinov_check(bytearray(res[0]), t)[0], 'table mismatch'
    return st[4]

print('| real RNA | n | N_PE | real cycles | random cycles (seeds 1, 2, 3) | real / mean random |')
print('|---|---|---|---|---|---|')
for f in sorted(glob.glob('/mnt/r/code/570/eval/nussinov/seqs/rfam_*.txt')):
    seq = open(f).read().strip(); n = len(seq)
    if n > 1022: continue
    for pe in (4, 16):
        r = cycles(seq, pe)
        rnd = [cycles((lambda _r: ''.join(_r.choice('ACGU') for _ in range(n)))(random.Random(s)), pe) for s in (1, 2, 3)]
        print(f'| {os.path.basename(f)[5:-4]} | {n} | {pe} | {r} | {", ".join(map(str, rnd))} | {r / (sum(rnd) / 3):.4f} |', flush=True)
