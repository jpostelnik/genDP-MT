#!/usr/bin/env python3
"""BSW cells/cycle per PE on the GenDP-MT RTL, to set beside GenDP's measured 0.151 cells/cycle/PE.

Caveat: not the same work per cell. GenDP runs BWA's banded ksw_extend (z-drop, gscore tracking, 8-bit x 4 lanes);
GenDP-MT runs a plain full-table affine SW best score (16-bit x 2 lanes). Read as an order-of-magnitude check of
the spec's "about 1/8 the cell rate" (spec.md:280), not an exact comparison.
"""
import os, sys, random, struct, time
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw'); os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E, gmt_cases as C, rtl_run
print('| N_PE | ref len (rows) | query len | lanes | cells | L2 lat | cycles | cells/cycle/PE |')
print('|---|---|---|---|---|---|---|---|')
for pe in [int(x) for x in os.environ.get("GMT_PES", "4 16").split()]:   # GMT_PES="64" to run other sizes
    for lat in (1, 200):
        rng = random.Random(4)
        mem = bytearray(E.MEMSZ)
        img = C.image_bsw('I16'); mem[0x1000:0x1000 + len(img)] = img
        R, Q = 16 * pe, 150                        # 16 passes of the array, query ~ a short read
        refs = [[rng.randrange(4) for _ in range(R)] for _ in (0, 1)]
        qrys = [[rng.randrange(4) for _ in range(Q)] for _ in (0, 1)]
        t = C.bsw_task(mem, 0x100000, 0x600000, refs, qrys, 5, 1, pe, 0x1000, len(img))
        sc = [f'lat {lat} {lat} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000'] + E.perf_reads()
        rc, out, res = rtl_run.run(mem, pe, sc, [(t['status'], 32)], timeout=3000)
        st = struct.unpack('<8I', res[t['status']])
        assert rc == 0 and st[0] in (0, 1), out[-300:]
        cells = 2 * R * Q
        print(f'| {pe} | {R} | {Q} | 2 | {cells} | {lat} | {st[4]} | {cells / st[4] / pe:.3f} |', flush=True)
