#!/usr/bin/env python3
"""
Ablation step C on GenDP-MT RTL: I32, 1 row per PE (nussinov_1row.py), same grid and RNAs as gendpmt_ablation.py.
Runs simulations 3 at a time (independent processes). Full table checked vs reference for n <= 128.
usage: python3 gendpmt_ablation_1row.py   (env GMT_PES="4 16 64", GMT_LATS="1 200", GMT_NS="64 128 254", GMT_JOBS=3)
Input fix (Dec 1): sequences are drawn from ONE random generator (an earlier version made a new generator per base,
giving a single repeated letter).
"""
import os, sys, random, struct
from multiprocessing import Pool
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import nussinov_1row as V
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw'); os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E, gmt_cases as C, rtl_run

PES = [int(x) for x in os.environ.get('GMT_PES', '4 16 64').split()]
LATS = [int(x) for x in os.environ.get('GMT_LATS', '1 200').split()]
NS = [int(x) for x in os.environ.get('GMT_NS', '64 128 254').split()]
IMG = V.image_1row()


def one(job):
    pe, lat, n = job
    seq = (lambda _r: ''.join(_r.choice('ACGU') for _ in range(n)))(random.Random(n))
    mem = bytearray(E.MEMSZ); mem[0x1000:0x1000 + len(IMG)] = IMG
    t = V.task_1row(mem, 0x10000, 0x700000, seq, 3, pe, 0x1000, len(IMG))
    sc = [f'lat {lat} {lat} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000'] + E.perf_reads()
    chk = n <= 128
    rc, out, res = rtl_run.run(mem, pe, sc, [(t['status'], 32)] + ([(0, E.MEMSZ)] if chk else []), timeout=6000)
    st = struct.unpack('<8I', res[t['status']])
    if rc != 0 or st[0] != 0:
        return pe, lat, n, None, f'FAILED rc={rc} status={st[0]}'
    ok = ('exact' if not C.nussinov_check(bytearray(res[0]), t)[0] else 'MISMATCH') if chk else 'not read back'
    return pe, lat, n, st[4], ok


if __name__ == '__main__':
    jobs = [(pe, lat, n) for pe in PES for lat in LATS for n in NS]
    for pe in PES:  # build each simulator once, serially, before the parallel runs
        rtl_run.simbin(pe)
    with Pool(int(os.environ.get('GMT_JOBS', '3'))) as p:
        rows = p.map(one, jobs)
    print('| N_PE | L2 lat | n | config | cycles | add-max/cycle/PE | result vs reference |')
    print('|---|---|---|---|---|---|---|')
    for pe, lat, n, c, ok in rows:
        print(f'| {pe} | {lat} | {n} | 1 row/PE (I32, 2 ctx) | {c} | {E.macs(n) / c / pe if c else 0:.2f} | {ok} |')
