#!/usr/bin/env python3
"""BSW ablation, 16-bit lanes: I16 (2 tables per PE, one per lane) vs I32 (1 table) on the same random alignments.
Task shape as the design's eval kernel_task('bsw'): ref length 4 * N_PE (rows), query 256 (stream). Results checked
against the design's reference (bsw_check). Metric: cells per cycle per PE (I16 counts both lanes' cells).
usage: python3 bsw_lanes.py  (env GMT_PES="4 16 64", GMT_LATS="1 200", GMT_REPS=4)
"""
import os, sys, random, struct
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw'); os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E, gmt_cases as C, rtl_run
PES = [int(x) for x in os.environ.get('GMT_PES', '4 16 64').split()]
LATS = [int(x) for x in os.environ.get('GMT_LATS', '1 200').split()]
REPS = int(os.environ.get('GMT_REPS', '4'))
print('| N_PE | L2 lat | format | tables/task | cells | cycles | cells/cycle/PE | vs I16 | results |')
print('|---|---|---|---|---|---|---|---|---|')
for pe in PES:
    for lat in LATS:
        base = None
        for fmt in ('I16', 'I32'):
            img = C.image_bsw(fmt); cells = cyc = 0; bad = 0
            for rep in range(REPS):
                rng = random.Random(100 + rep)
                refs = [[rng.randrange(4) for _ in range(4 * pe)] for _ in (0, 1)]
                qrys = [[rng.randrange(4) for _ in range(256)] for _ in (0, 1)]
                mem = bytearray(E.MEMSZ); mem[0x1000:0x1000 + len(img)] = img
                t = C.bsw_task(mem, 0x100000, 0x600000, refs, qrys, 5, 1, pe, 0x1000, len(img), fmt=fmt)
                sc = [f'lat {lat} {lat} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000']
                rc, out, res = rtl_run.run(mem, pe, sc, [(t['status'], 32)], timeout=1200)
                st = struct.unpack('<8I', res[t['status']])
                ok = rc == 0 and st[0] in (0, 1) and not C.bsw_check(st, t)
                bad += not ok
                cyc += st[4]; cells += (1 if fmt == 'I32' else 2) * 4 * pe * 256
            v = cells / cyc / pe; base = base or v
            print(f'| {pe} | {lat} | {fmt} | {1 if fmt == "I32" else 2} | {cells} | {cyc} | {v:.3f} | {v / base:.2f}x | {REPS - bad}/{REPS} exact |', flush=True)
