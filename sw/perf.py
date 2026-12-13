#!/usr/bin/env python3
"""Measurements against spec Section 12 and 14.4, at N_PE = 16 with real RTL cycle counts."""
import os, random, re, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import gmt_cases as C
import golden as G
import rtl_run

MEMSZ = 1 << 23
PE = 16


def macs(n):
    return n * (n * n - 1) // 6


def nus(n, lat=200):
    rng = random.Random(n)
    seq = ''.join(rng.choice('ACGU') for _ in range(n))
    mem = bytearray(MEMSZ)
    img = C.image_nussinov('I16')
    ia = 0x1000
    mem[ia:ia + len(img)] = img
    t = C.nussinov_task(mem, 0x10000, 0x700000, seq, 3, PE, ia, len(img), 'I16')
    sc = [f'lat {lat} {lat} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000', 'read 114', 'read 124', 'read 128', 'read 12c',
          'read 130', 'read 134', 'read 11c']
    rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)], timeout=3000)
    m = bytearray(res[0])
    st = struct.unpack_from('<8I', m, t['status'])
    v = {k: int(x, 16) for k, x in re.findall(r'csr (\w+) = (\w+)', out)}
    bad, corner = C.nussinov_check(m, t) if n <= 256 else ([], None)
    cyc = st[4]
    util = macs(n) / (cyc * 4 * PE)
    print(f'nussinov n={n} L2lat={lat}: cycles {cyc}, MAC/cycle {macs(n)/cyc:.1f} of {4*PE}, util {util*100:.1f}%, '
          f'L1 hit {v.get("130")} miss {v.get("134")}, L2 rd {v.get("128")} B, wr {v.get("12c")} B, code {st[0]}, bad {len(bad)}')
    sys.stdout.flush()
    assert st[0] == 0 and not bad, 'a wrong run has no meaningful cycle count'
    return cyc


def pol(fmt, S, D, sweeps=4, lat=200):
    rng = np.random.RandomState(S + D)
    idx = rng.randint(0, S, size=(S, D))
    w = np.full((S, D), 0.9 / D)
    R = rng.rand(S)
    mem = bytearray(MEMSZ)
    img = C.image_policy(fmt)
    ia = 0x1000
    mem[ia:ia + len(img)] = img
    th = 0
    t = C.policy_setup(mem, 0x10000, 0x700000, fmt, idx, w, R, th, sweeps, PE, ia, len(img))
    sc = [f'lat {lat} {lat} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000']
    rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)], timeout=3000)
    m = bytearray(res[0])
    st = struct.unpack_from('<8I', m, t['status'])
    bad = C.policy_check(m, t, st)
    vpw = 1 if fmt == 'I32' else 2
    sp = t['sp']
    model = S // vpw + sp * (D + 5 + (1 if fmt == 'I32' else 0)) + 3 * PE + 32
    print(f'policy {fmt} S={S} D={D}: {st[4]} cycles for {sweeps} sweeps = {st[4]/sweeps:.0f}/sweep (first is cold), spec model {model}, code {st[0]}, {bad[:1]}')
    sys.stdout.flush()


if __name__ == '__main__':
    if len(sys.argv) > 1:
        PE = int(sys.argv[1])
    for n in (64, 128, 256, 510):
        nus(n)
    nus(128, lat=1)
    nus(510, lat=1)
    pol('F16', 1024, 8, 8)
    pol('F16', 256, 4, 8)
    pol('I32', 512, 4, 8)
