#!/usr/bin/env python3
"""Nussinov on GenDP-MT RTL with real Rfam sequences (same flow as the design's eval.nussinov_run, own sequence)."""
import os, sys, glob, struct, time
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw'); os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E, gmt_cases as C, rtl_run
LAT = int(os.environ.get('GMT_LAT', '1'))   # L2 latency; default 1 as in RUN 0035
print('| sequence | n | N_PE | cycles | MACs/cycle/PE | util (of 4/PE) | table checked |')
print('|---|---|---|---|---|---|---|')
for f in sorted(glob.glob('/mnt/r/code/570/eval/nussinov/seqs/rfam_*.txt')):
    seq = open(f).read().strip()
    n = len(seq)
    if n > 1022: print(f'| {os.path.basename(f)} | {n} | - | too long for GenDP-MT (n <= 1022) | | | |'); continue
    for pe in [int(x) for x in os.environ.get("GMT_PES", "4 16").split()]:   # GMT_PES="64" to run other sizes
        mem = bytearray(E.MEMSZ); img = C.image_nussinov('I16'); mem[0x1000:0x1000 + len(img)] = img
        t = C.nussinov_task(mem, 0x10000, 0x700000, seq, 3, pe, 0x1000, len(img), 'I16')
        sc = [f'lat {LAT} {LAT} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000'] + E.perf_reads()
        chk = n <= 128
        rc, out, res = rtl_run.run(mem, pe, sc, [(t['status'], 32)] + ([(0, E.MEMSZ)] if chk else []), timeout=3000)
        st = struct.unpack('<8I', res[t['status']]); assert rc == 0 and st[0] == 0, out[-300:]
        ok = 'yes, exact' if chk and not C.nussinov_check(bytearray(res[0]), t)[0] else ('FAILED' if chk else 'no (n>128, as in the design eval)')
        m = E.macs(n); c = st[4]
        print(f'| {os.path.basename(f)} | {n} | {pe} | {c} | {m/c/pe:.2f} | {100*m/(c*4*pe):.1f}% | {ok} |', flush=True)
