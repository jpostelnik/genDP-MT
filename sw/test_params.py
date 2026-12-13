#!/usr/bin/env python3
"""Legal values of the spec 3.2 parameters: each builds and runs a kernel from each family.

A parameter that only exists at its default is not a parameter. Each variant here is one value away
from the default, at the limit the spec's Legal column gives.
"""
import argparse, os, random, struct, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import gmt_cases as C
import golden as G
import rtl_run

MEMSZ = 1 << 23
# name, N_PE, N_CTX, defines
VARIANTS = [
    ('ways2', 4, 2, '-DGMT_L1_WAYS=2'),
    ('ways8', 4, 2, '-DGMT_L1_WAYS=8'),
    ('mshr4', 4, 2, '-DGMT_MSHR_PER_BANK=4'),
    ('wcb4', 4, 2, '-DGMT_WCB_ENTRIES=4'),
    ('hsq4', 4, 2, '-DGMT_HS_QUEUE=4'),
    ('hspf4', 4, 2, '-DGMT_HS_PF_LINES=4'),
    ('sqpf1', 4, 2, '-DGMT_SQ_PF_LINES=1'),
    ('link18', 4, 2, '-DGMT_LINK_DEPTH=18'),
    ('sq8', 4, 2, '-DGMT_SQ_DEPTH=8'),
    ('l1small', 4, 2, '-DGMT_L1_BANK_BYTES=8192'),
    ('spm1k', 4, 2, '-DGMT_SPM_BANK_WORDS=1024'),
    ('loop2k', 4, 2, '-DGMT_LOOP_WORDS=2048'),
    ('ctrl1k', 4, 2, '-DGMT_CTRL_WORDS=1024'),
    ('acctrl1k', 4, 2, '-DGMT_AC_CTRL_WORDS=1024'),
    ('', 4, 1, ''),
    ('', 4, 4, ''),
    ('', 8, 2, ''),
    ('', 32, 2, ''),
    ('', 64, 2, ''),
]


def tasks(mem, pe, rng):
    """One of each program family, sized to stay within any variant above."""
    cur = 0x1000
    ts = []

    def img(b):
        nonlocal cur
        a = cur
        mem[a:a + len(b)] = b
        cur += -(-len(b) // 64) * 64
        return a, len(b)

    seq = ''.join(rng.choice('ACGU') for _ in range(40))
    ia, il = img(C.image_nussinov('I16'))
    ts.append(C.nussinov_task(mem, 0x100000, 0x100000, seq, 3, pe, ia, il, 'I16'))
    ia, il = img(C.image_policy('F16'))
    idx, w, R = G.gridworld(4, 1.0)
    ts.append(C.policy_setup(mem, 0x200000, 0x100000, 'F16', idx, w, R, G.f2h(1e-2), 200, pe, ia, il))
    ia, il = img(C.image_bsw('I16'))
    refs = [[rng.randrange(4) for _ in range(pe + 3)] for _ in (0, 1)]
    qrys = [[rng.randrange(4) for _ in range(30)] for _ in (0, 1)]
    ts.append(C.bsw_task(mem, 0x300000, 0x100000, refs, qrys, 5, 1, pe, ia, il))
    ia, il = img(C.image_chain())
    xs, ys, ws = C.chain_rand(rng, 60)
    ts.append(C.chain_task(mem, 0x400000, 0x100000, xs, ys, ws, pe, ia, il))
    ia, il = img(C.image_pairhmm())
    x, q, y = C.pairhmm_rand(rng, pe + 2, 12)
    ts.append(C.pairhmm_task(mem, 0x500000, 0x100000, x, q, y, pe, ia, il))
    ia, il = img(C.image_poa())
    b, pr, s = C.poa_rand(rng, 25, 4, pe + 2)
    ts.append(C.poa_task(mem, 0x600000, 0x100000, b, pr, s, pe, ia, il))
    return ts


def check(mem, t):
    st = struct.unpack_from('<8I', mem, t['status'])
    k = t['kind']
    b = {'bsw': lambda: C.bsw_check(st, t), 'pairhmm': lambda: C.pairhmm_check(st, t), 'chain': lambda: C.chain_check(mem, st, t),
         'poa': lambda: C.poa_check(mem, st, t), 'policy': lambda: C.policy_check(mem, t, st),
         'nussinov': lambda: [str(x) for x in C.nussinov_check(mem, t)[0][:2]]}[k]()
    return b + ([f'{k} code {st[0]}'] if st[0] else [])


def run(name, pe, ctx, defs):
    os.environ['GMT_VAR'] = name and '_' + name
    os.environ['GMT_DEFS'] = defs
    os.environ['GMT_CTX'] = str(ctx)
    t0 = time.time()
    mem = bytearray(MEMSZ)
    ts = tasks(mem, pe, random.Random(pe * 7 + ctx))
    sc = ['lat 40 80 5 3', 'csr 20 200', 'csr 8 1'] + [f'csr 18 {t["desc"]:x}' for t in ts] + ['run 30000000']
    rc, out, res = rtl_run.run(mem, pe, sc, [(0, MEMSZ)], n_ctx=ctx, timeout=3000)
    probs = [f'rc {rc} {out[-200:]}'] if rc else []
    m = bytearray(res[0]) if res else mem
    for t in ts:
        probs += check(m, t)
    print('ok  ' if not probs else 'FAIL', f'{name or "default"} N_PE={pe} N_CTX={ctx} {defs}', f'{time.time() - t0:.0f}s', probs[:3])
    sys.stdout.flush()
    return 1 if probs else 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--max-pe', type=int, default=64)
    ap.add_argument('--min-pe', type=int, default=4)
    a = ap.parse_args()
    f = sum(run(n, p, c, d) for n, p, c, d in VARIANTS if a.min_pe <= p <= a.max_pe)
    print('param failures', f)
    sys.exit(1 if f else 0)
