#!/usr/bin/env python3
"""Multithreading tests (spec 14.3): a task's output and status are independent of scheduling.

Modes:
  --n N      random mixes under random QUANTUM, SW_THRESH, AXI latency, and arbiter stalls, against golden
  --pairs    every pair of kernels together, each output compared bit for bit with its solo run
  --quads    four kernels at once on N_CTX = 4, each compared with its solo run
  --thrash   QUANTUM = 1 beside a competitor that streams through more than the whole L1
  --boundary a forced switch at every bundle boundary of short programs, one run per boundary
"""
import argparse, os, random, re, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import gmt_cases as C
import golden as G
import rtl_run
from gmt_asm import Assembler, pack_image

MEMSZ = 1 << 23
WIN = 0x100000
KINDS = ['nusI16', 'nusF16', 'nusI32', 'polF16', 'polI16', 'polI32', 'bswI16', 'bswI32', 'ph', 'chain', 'poa']


def make_tasks(mem, kinds, n_pe, rng, tiny=False):
    """n_pe: the chain length each task is built for, one int for all or a list with one per task."""
    n_pes = list(n_pe) if isinstance(n_pe, (list, tuple)) else [n_pe] * len(kinds)
    img_cache = {}
    ts = []
    cur = 0x1000

    def image(key, f):
        nonlocal cur
        if key not in img_cache:
            b = f()
            a = cur
            mem[a:a + len(b)] = b
            cur += -(-len(b) // 64) * 64
            img_cache[key] = (a, len(b))
        return img_cache[key]

    for i, k in enumerate(kinds):
        base = 0x100000 + i * WIN
        n_pe = n_pes[i]
        if k.startswith('nus'):
            fmt = k[3:] or 'I16'
            ia, il = image(k, lambda: C.image_nussinov(fmt))
            n = 7 if tiny else rng.choice([17, 33, 40, 48])
            seq = ''.join(rng.choice('ACGU') for _ in range(n))
            ts.append(C.nussinov_task(mem, base, WIN, seq, 0 if tiny else rng.choice([0, 3]), n_pe, ia, il, fmt))
        elif k.startswith('bsw'):
            fmt = k[3:] or 'I16'
            ia, il = image(k, lambda: C.image_bsw(fmt))
            n, mq = (n_pe + 1, 5) if tiny else (rng.choice([9, 16, 24]), rng.choice([10, 30]))
            refs = [[rng.randrange(4) for _ in range(n)] for _ in (0, 1)]
            qrys = [[rng.randrange(4) for _ in range(mq)] for _ in (0, 1)]
            ts.append(C.bsw_task(mem, base, WIN, refs, qrys, 5, 1, n_pe, ia, il, fmt=fmt))
        elif k == 'ph':
            ia, il = image(k, C.image_pairhmm)
            x, q, y = C.pairhmm_rand(rng, n_pe + 1 if tiny else rng.choice([5, 9, 16]), 4 if tiny else rng.choice([6, 12, 20]))
            ts.append(C.pairhmm_task(mem, base, WIN, x, q, y, n_pe, ia, il))
        elif k == 'chain':
            ia, il = image(k, C.image_chain)
            xs, ys, ws = C.chain_rand(rng, 6 if tiny else rng.choice([20, 40, 70]))
            ts.append(C.chain_task(mem, base, WIN, xs, ys, ws, n_pe, ia, il))
        elif k == 'poa':
            ia, il = image(k, C.image_poa)
            b, pr, sq = C.poa_rand(rng, 5 if tiny else rng.choice([10, 25, 50]), 4, n_pe + 1 if tiny else rng.choice([5, 9, 16]))
            ts.append(C.poa_task(mem, base, WIN, b, pr, sq, n_pe, ia, il))
        else:
            fmt = k[3:] or 'F16'
            ia, il = image(k, lambda: C.image_policy(fmt))
            idx, w, R = G.gridworld(4, 1.0)
            th = {'F16': G.f2h(1e-2), 'I32': 640, 'I16': 4}[fmt]
            ts.append(C.policy_setup(mem, base, WIN, fmt, idx, w, R, th, 3 if tiny else 300, n_pe, ia, il))
        ts[-1]['base'] = base
    return ts


def check(mem, ts):
    problems = []
    for t in ts:
        st = struct.unpack_from('<8I', mem, t['status'])
        k = t['kind']
        b = {'bsw': lambda: C.bsw_check(st, t), 'pairhmm': lambda: C.pairhmm_check(st, t), 'chain': lambda: C.chain_check(mem, st, t),
             'poa': lambda: C.poa_check(mem, st, t), 'policy': lambda: C.policy_check(mem, t, st),
             'nussinov': lambda: [str(x) for x in C.nussinov_check(mem, t)[0][:2]]}[k]()
        if b or (st[0] not in (0, 1) if k == 'policy' else st[0] != 0):
            problems.append(f"{k} code {st[0]:#x} {b}")
    return problems


def window(mem, t):
    """The task's window with the status record's timing words masked: cycles and switches differ."""
    b = bytearray(mem[t['base']:t['base'] + WIN])
    o = t['status'] - t['base']
    b[o + 0x10:o + 0x1C] = bytes(12)
    return bytes(b)


def script(ts, q, thr, lat, seed):
    sc = [f'lat {lat[0]} {lat[1]} {lat[2]} {seed}', f'csr 20 {q:x}', f'csr 24 {thr:x}', 'csr 8 1']
    return sc + [f'csr 18 {t["desc"]:x}' for t in ts] + ['run 40000000']


def run_mix(kinds, n_pe, q, thr, lat, seed):
    rng = random.Random(seed)
    mem = bytearray(MEMSZ)
    ts = make_tasks(mem, kinds, n_pe, rng)
    rc, out, res = rtl_run.run(mem, n_pe, script(ts, q, thr, lat, seed), [(0, MEMSZ)])
    return rc, out, check(bytearray(res[0]), ts)


def mode_random(a):
    rng = random.Random(a.seed)
    fails, swmax = 0, 0
    mixes = [['nusI16', 'polF16'], ['polF16', 'polI32'], ['nusI32', 'bswI16'], ['nusF16', 'polI16'], ['ph', 'chain'], ['poa', 'polF16'],
             ['nusI16', 'polI32', 'polF16', 'nusI16'], ['bswI16', 'polF16', 'nusI32', 'bswI16'], ['chain', 'poa', 'ph', 'bswI32']]
    for i in range(a.n):
        kinds = mixes[i % len(mixes)]
        q = rng.choice([1, 2, 7, 33, 200, 5000, 65536])
        thr = rng.choice([1, 2, 8, 30])
        lo = rng.choice([1, 20, 100])
        lat = (lo, lo + rng.choice([0, 50, 300]), rng.choice([0, 10, 40]))
        seed = rng.randrange(1 << 30)
        rc, out, prob = run_mix(kinds, a.pe, q, thr, lat, seed)
        s = (re.search(r'stats (.*)', out) or [None, ''])[1]
        m = re.search(r'sw_max=(\d+)', s)
        swmax = max(swmax, int(m.group(1)) if m else 0)
        ok = rc == 0 and not prob
        print('ok  ' if ok else 'FAIL', kinds, 'Q', q, 'thr', thr, 'lat', lat, 'seed', seed, s[:90])
        if not ok:
            print('   ', prob, out[-300:])
            fails += 1
    print('mt failures', fails, 'of', a.n, 'sw_max', swmax)
    return fails


def mode_pairs(a):
    """Spec 14.3: run each kernel alone, save output bits, run all pairs, compare bit for bit."""
    rng = random.Random(a.seed)
    fails = 0
    pairs = [(x, y) for i, x in enumerate(KINDS) for y in KINDS[i:]]
    for x, y in pairs:
        seed = rng.randrange(1 << 30)
        lo = rng.choice([1, 20, 100])
        lat = (lo, lo + rng.choice([0, 50, 300]), rng.choice([0, 10, 40]))
        q, thr = rng.choice([1, 2, 7, 33, 200, 5000]), rng.choice([1, 2, 8, 30])
        mem = bytearray(MEMSZ)
        ts = make_tasks(mem, [x, y], a.pe, random.Random(seed))
        solo = []
        for t in ts:
            rc, out, res = rtl_run.run(mem, a.pe, script([t], 65536, 8, (20, 20, 0), 1), [(0, MEMSZ)])
            if rc:
                print('FAIL solo', t['kind'], out[-200:])
                fails += 1
            solo.append(window(res[0], t))
        rc, out, res = rtl_run.run(mem, a.pe, script(ts, q, thr, lat, seed), [(0, MEMSZ)])
        same = [window(res[0], t) == s for t, s in zip(ts, solo)]
        gold = check(bytearray(res[0]), ts)
        ok = rc == 0 and all(same) and not gold
        print('ok  ' if ok else 'FAIL', x, y, 'Q', q, 'thr', thr, 'lat', lat, 'same as solo', same, gold[:2])
        fails += 0 if ok else 1
    print('pair failures', fails, 'of', len(pairs))
    return fails


def mode_quads(a):
    """N_CTX = 4: four kernels at once, each output compared bit for bit with its solo run.

    Quads are {i, i+1, i+3, i+7} mod 11 over KINDS: every kind is in 4 quads, and every pair of
    kinds shares at least one. Runs on the 4-context build; the SPM window is 1/4 of the SPM."""
    os.environ['GMT_CTX'] = '4'
    rng = random.Random(a.seed)
    fails = 0
    n = len(KINDS)
    quads = [[KINDS[i], KINDS[(i + 1) % n], KINDS[(i + 3) % n], KINDS[(i + 7) % n]] for i in range(n)]
    for quad in quads:
        seed = rng.randrange(1 << 30)
        lo = rng.choice([1, 20, 100])
        lat = (lo, lo + rng.choice([0, 50, 300]), rng.choice([0, 10, 40]))
        q, thr = rng.choice([1, 2, 7, 33, 200, 5000]), rng.choice([1, 2, 8, 30])
        if a.lat is not None:  # drawn above anyway, so the other knobs match a run without --lat
            lat = (a.lat, a.lat, 0)
        mem = bytearray(MEMSZ)
        ts = make_tasks(mem, quad, a.pe, random.Random(seed))
        solo = []
        for t in ts:
            rc, out, res = rtl_run.run(mem, a.pe, script([t], 65536, 8, (20, 20, 0), 1), [(0, MEMSZ)])
            if rc:
                print('FAIL solo', t['kind'], out[-200:])
                fails += 1
            solo.append(window(res[0], t))
        rc, out, res = rtl_run.run(mem, a.pe, script(ts, q, thr, lat, seed), [(0, MEMSZ)])
        same = [window(res[0], t) == s for t, s in zip(ts, solo)]
        gold = check(bytearray(res[0]), ts)
        st = (re.search(r'stats (.*)', out) or [None, ''])[1]
        ok = rc == 0 and all(same) and not gold
        print('ok  ' if ok else 'FAIL', quad, 'Q', q, 'thr', thr, 'lat', lat, 'same as solo', same, gold[:2], st[:120])
        fails += 0 if ok else 1
        if a.vs1:
            # Throughput, not stress: the quad again on 4 contexts with the default QUANTUM and
            # SW_THRESH, then the same four tasks queued on the 1-context build, both at this latency.
            # The 1-context tasks are rebuilt with its SPM window, as a 1-context system would run them.
            cyc = lambda o: int((re.search(r'run done cycles=(\d+)', o) or [0, 0])[1])
            rc4, out4, res4 = rtl_run.run(mem, a.pe, script(ts, 65536, 8, lat, seed), [(0, MEMSZ)])
            gold4 = check(bytearray(res4[0]), ts)
            os.environ['GMT_CTX'] = '1'
            m1 = bytearray(MEMSZ)
            t1 = make_tasks(m1, quad, a.pe, random.Random(seed))
            rc1, out1, res1 = rtl_run.run(m1, a.pe, script(t1, 65536, 8, lat, seed), [(0, MEMSZ)], n_ctx=1)
            os.environ['GMT_CTX'] = '4'
            gold1 = check(bytearray(res1[0]), t1)
            c1, c4 = cyc(out1), cyc(out4)
            sw4 = (re.search(r'switches=(\d+)', out4) or [0, 0])[1]
            ok1 = rc1 == 0 and rc4 == 0 and not gold1 and not gold4
            print('ok  ' if ok1 else 'FAIL', '  vs 1 context:', quad, 'cycles 1ctx', c1, '4ctx', c4,
                  f'gain {c1 / max(1, c4):.3f}', 'switches', sw4, gold1[:2], gold4[:2])
            fails += 0 if ok1 else 1
    print('quad failures', fails, 'of', len(quads))
    return fails


def thrash_task(mem, base, size, n_pe, loops):
    """Demand-misses through twice the L1 capacity, one word per line, so every line it touches evicts."""
    lines = 2 * max(1, n_pe // 4) * 65536 // 64
    src = f""".ac
    li a2, 0
    li a3, {loops}
    li a5, {lines & 0x7fff}
    lui a5, {lines >> 16}
lp: mv a1, acsr[0]
    li a4, 0
walk:
    mv a6, mem[a1+0]
    addi a1, a1, 64
    addi a4, a4, 1
    blt a4, a5, walk
    addi a2, a2, 1
    blt a2, a3, lp
    li a0, 0
    mv acsr[11], a0
    halt
"""
    ac, ct, co = Assembler().assemble(src)
    img = pack_image(300, ac, ct, co, [])
    ia = 0x600000
    mem[ia:ia + len(img)] = img
    lay = C.Layout(mem, base)
    area = lay.alloc(lines * 64)
    desc = lay.alloc(64)
    st = lay.alloc(32)
    C.descriptor(mem, desc, 300, ia, len(img), base, size, [area], st)
    return dict(desc=desc, status=st)


def mode_thrash(a):
    fails = 0
    for kind in ('polF16', 'nusI16', 'chain'):
        mem = bytearray(MEMSZ)
        ts = make_tasks(mem, [kind], a.pe, random.Random(3))
        th = thrash_task(mem, 0x300000, 0x200000, a.pe, 2)
        sc = ['lat 60 120 10 7', 'csr 20 1', 'csr 24 1', 'csr 8 1', f'csr 18 {th["desc"]:x}', f'csr 18 {ts[0]["desc"]:x}', 'run 60000000']
        rc, out, res = rtl_run.run(mem, a.pe, sc, [(0, MEMSZ)], timeout=3000)
        m = bytearray(res[0])
        p = check(m, ts)
        st = struct.unpack_from('<8I', m, th['status'])
        ok = rc == 0 and not p and st[0] == 0
        print('ok  ' if ok else 'FAIL', 'QUANTUM = 1 beside a thrashing competitor:', kind, 'code', st[0], p[:2], out[-120:] if not ok else '')
        fails += 0 if ok else 1
    return fails


def spinner(mem, base, size):
    """Holds a context for as long as the test needs it, so the task under test always has a partner."""
    src = """.ac
lp: nop
    jmp lp
"""
    ac, ct, co = Assembler().assemble(src)
    img = pack_image(301, ac, ct, co, [])
    ia = 0x600000
    mem[ia:ia + len(img)] = img
    lay = C.Layout(mem, base)
    desc = lay.alloc(64)
    st = lay.alloc(32)
    C.descriptor(mem, desc, 301, ia, len(img), base, size, [], st)
    return desc


def mode_boundary(a):
    """QUANTUM counts from the first issue after selection, so QUANTUM = k switches at cycle k of the
    task, then every k. Sweeping k from 1 to the task's length puts a switch at every bundle boundary.
    The spinner runs in context 0 and is aborted once the task is done."""
    fails = 0
    for kind in a.bkinds.split(','):
        mem = bytearray(1 << 23)
        ts = make_tasks(mem, [kind], a.pe, random.Random(5), tiny=True)
        t = ts[0]
        rc, out, res = rtl_run.run(mem, a.pe, script([t], 0, 8, (10, 10, 0), 1), [(0, 1 << 23)])
        ref = window(res[0], t)
        run_c = struct.unpack_from('<I', res[0], t['status'] + 0x10)[0]
        step = a.bstep
        ks = list(range(1, run_c + 2, step))
        bad = 0
        for k in ks:
            d = spinner(mem, 0x500000, 0x10000)
            sc = ['lat 10 10 0 1', f'csr 20 {k:x}', 'csr 8 1', f'csr 18 {d:x}', 'wait 300', f'csr 18 {t["desc"]:x}',
                  f'runctx 1 {400 * run_c + 200000}', 'csr 110 1', 'run 100000']
            rc, out, res = rtl_run.run(mem, a.pe, sc, [(0, 1 << 23)])
            if rc or window(res[0], t) != ref:
                bad += 1
                if bad < 4:
                    print('FAIL', kind, 'QUANTUM', k, 'rc', rc, out[-160:])
        print('ok  ' if not bad else 'FAIL', 'switch at every boundary:', kind, 'run', run_c, 'cycles,', len(ks), 'runs, bad', bad)
        fails += 1 if bad else 0
    return fails


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pe', type=int, default=4)
    ap.add_argument('--n', type=int, default=0)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--pairs', action='store_true')
    ap.add_argument('--quads', action='store_true')
    ap.add_argument('--lat', type=int, default=None, help='--quads: fixed L2 latency, no AXI stalls')
    ap.add_argument('--vs1', action='store_true', help='--quads: also run each quad on 1 context')
    ap.add_argument('--thrash', action='store_true')
    ap.add_argument('--boundary', action='store_true')
    ap.add_argument('--bkinds', default='bswI16,polF16,nusI16')
    ap.add_argument('--bstep', type=int, default=1)
    a = ap.parse_args()
    f = 0
    if a.n:
        f += mode_random(a)
    if a.pairs:
        f += mode_pairs(a)
    if a.thrash:
        f += mode_thrash(a)
    if a.boundary:
        f += mode_boundary(a)
    if a.quads:
        f += mode_quads(a)
    print('mt total failures', f)
    sys.exit(1 if f else 0)
