#!/usr/bin/env python3
"""
Nussinov ablation on GenDP-MT RTL (Verilator), steps that need no kernel rewrite. Same RNA, same RTL source.

  baseline     : I16 kernel (2 x 16-bit lanes), N_CTX = 2   (the design's default)
  lanes off    : I32 kernel (one value per word, same mapping otherwise), N_CTX = 2
  MT off       : I16 kernel, N_CTX = 1 (one thread context; that context gets the whole SPM/LOOP windows)
Sequence: random ACGU seeded by n (as the design's eval.py). n = 254 max: I32 doesn't fit n = 256 in a
2-context SPM window (design doc pe64-pairs-evaluation.md section 4). Full result table checked against the
design's reference (golden.nussinov) for n <= 128, as in its eval; larger tables aren't read back.
Work = n(n^2-1)/6 add-max operations (design's eval.macs).
usage: python3 gendpmt_ablation.py   (env GMT_PES="4 16 64", GMT_LATS="1 200", GMT_NS="64 128 254")
Input fix (Dec 1): sequences are drawn from ONE random generator (an earlier version made a new generator per base,
giving a single repeated letter).
"""
import os, sys, random, struct
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw'); os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E, gmt_cases as C, rtl_run

PES = [int(x) for x in os.environ.get('GMT_PES', '4 16 64').split()]
LATS = [int(x) for x in os.environ.get('GMT_LATS', '1 200').split()]
NS = [int(x) for x in os.environ.get('GMT_NS', '64 128 254').split()]
CONFIGS = [('baseline (I16, 2 ctx)', 'I16', 2), ('lanes off (I32, 2 ctx)', 'I32', 2), ('MT off (I16, 1 ctx)', 'I16', 1)]
if os.environ.get('GMT_ONLY'): CONFIGS = [c for c in CONFIGS if c[0] in ('baseline (I16, 2 ctx)', os.environ['GMT_ONLY'])]

def run(n, lat, pe, fmt, ctx):
    os.environ['GMT_CTX'] = str(ctx)   # SPM_SIZE arg = 512 // GMT_CTX; must match the build (bug in RUN 0058: unset -> 256 on a 1-ctx build)
    seq = (lambda _r: ''.join(_r.choice('ACGU') for _ in range(n)))(random.Random(n))
    mem = bytearray(E.MEMSZ)
    img = C.image_nussinov(fmt); mem[0x1000:0x1000 + len(img)] = img
    t = C.nussinov_task(mem, 0x10000, 0x700000, seq, 3, pe, 0x1000, len(img), fmt)
    sc = [f'lat {lat} {lat} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000'] + E.perf_reads()
    chk = n <= 128
    rc, out, res = rtl_run.run(mem, pe, sc, [(t['status'], 32)] + ([(0, E.MEMSZ)] if chk else []), n_ctx=ctx, timeout=6000)
    st = struct.unpack('<8I', res[t['status']])
    if rc != 0 or st[0] != 0:
        return None, f'FAILED rc={rc} status={st[0]}'
    if chk:
        bad, _ = C.nussinov_check(bytearray(res[0]), t)
        return st[4], ('exact' if not bad else f'MISMATCH ({len(bad)})')
    return st[4], 'not read back'

print('| N_PE | L2 lat | n | config | cycles | add-max/cycle/PE | vs baseline | result vs reference |')
print('|---|---|---|---|---|---|---|---|')
for pe in PES:
    for lat in LATS:
        for n in NS:
            base = None
            for name, fmt, ctx in CONFIGS:
                c, ok = run(n, lat, pe, fmt, ctx)
                if c is None:
                    print(f'| {pe} | {lat} | {n} | {name} | {ok} | | | |', flush=True); continue
                if base is None and fmt == 'I16' and ctx == 2: base = c
                rel = f'{base / c:.2f}x' if base else '-'
                print(f'| {pe} | {lat} | {n} | {name} | {c} | {E.macs(n) / c / pe:.2f} | {rel} | {ok} |', flush=True)
