#!/usr/bin/env python3
"""RTL vs ISS (spec 14.1): compute results at every block end, CSET snapshots, and HS and TS enqueues.

A hash of results is compared rather than the register file, because a program may legally change
registers the running block does not use, so the register file is not defined at a block end.
"""
import argparse, os, random, re, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import gmt_cases as C
import golden as G
import rtl_run
from gmt_iss import Mem, Sim

MEMSZ = 1 << 22


def compare(name, img, setup, n_pe, spm_size=None):
    """setup(mem_bytes, img_addr, img_len) -> task dict with 'desc'. Runs both, returns problems."""
    n_ctx = int(os.environ.get('GMT_CTX', '2'))
    m = Mem(MEMSZ)
    ia = 0x1000
    m.b[ia:ia + len(img)] = img
    t = setup(m.b, ia, len(img))
    mem = bytearray(m.b)
    args = list(struct.unpack_from('<7I', m.b, t['desc'] + 0x20))
    sim = Sim(m, img, args, n_pe=n_pe, spm_size=spm_size or 512 // n_ctx)
    sim.run()
    rc, out, res = rtl_run.run(mem, n_pe, ['lat 30 60 5 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 20000000', 'read 124'], [(0, 64)], trace=True)
    got = {}
    for k, p, c, h in re.findall(r'^([TC]) (\d+) (\d+) (\w+)$', out, re.M):
        got.setdefault(int(p), []).append((k, int(h, 16)))
    ac = [int(h, 16) for h in re.findall(r'^A \d+ (\w+)$', out, re.M)]
    probs = []
    if rc:
        probs.append(f'rc {rc}: {out[-200:]}')
    events = 0
    for pe in sim.pes:
        want = {k: [v for kk, v in pe.trace if kk == k] for k in 'TC'}
        have = {k: [v for kk, v in got.get(pe.p, []) if kk == k] for k in 'TC'}
        for k in 'TC':
            events += len(want[k])
            if want[k] != have[k]:
                i = next((i for i, (a, b) in enumerate(zip(want[k], have[k])) if a != b), min(len(want[k]), len(have[k])))
                probs.append(f'PE{pe.p} {k}: {len(want[k])} events vs {len(have[k])}, first difference at {i}')
                break
    pb = re.search(r'csr 124 = (\w+)', out)
    want_b = sum(p.bundles for p in sim.pes)
    if pb and int(pb.group(1), 16) != want_b:
        probs.append(f'PERF_BUNDLES {int(pb.group(1), 16)} want {want_b}')
    if sim.ac_trace != ac:
        probs.append(f'AC: {len(sim.ac_trace)} enqueues vs {len(ac)}')
    if sim.warnings:
        probs.append(f'ISS warnings {list(sim.warnings)[:3]}')
    print('ok  ' if not probs else 'FAIL', name, f'{events} block events, {len(ac)} enqueues', probs[:3])
    return 1 if probs else 0


def cases(pe):
    rng = random.Random(7)
    seq = ''.join(rng.choice('ACGU') for _ in range(3 * pe + 5))
    for fmt in ('I16', 'F16', 'I32'):
        yield f'nussinov {fmt}', C.image_nussinov(fmt), \
            lambda mem, ia, il, fmt=fmt: C.nussinov_task(mem, 0x10000, 0x200000, seq, 3, pe, ia, il, fmt)
    idx, w, R = G.gridworld(4, 1.0)
    for fmt, th in (('F16', G.f2h(1e-2)), ('I32', 640), ('I16', 4)):
        yield f'policy {fmt}', C.image_policy(fmt), \
            lambda mem, ia, il, fmt=fmt, th=th: C.policy_setup(mem, 0x10000, 0x200000, fmt, idx, w, R, th, 40, pe, ia, il)
    refs = [[rng.randrange(4) for _ in range(2 * pe + 3)] for _ in (0, 1)]
    qrys = [[rng.randrange(4) for _ in range(20)] for _ in (0, 1)]
    yield 'bsw', C.image_bsw(), lambda mem, ia, il: C.bsw_task(mem, 0x10000, 0x200000, refs, qrys, 5, 1, pe, ia, il)
    extra = getattr(C, 'trace_cases', None)
    if extra:
        yield from extra(pe, rng)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pe', type=int, default=4)
    a = ap.parse_args()
    fails = sum(compare(n, img, f, a.pe) for n, img, f in cases(a.pe))
    print('trace failures', fails)
    sys.exit(1 if fails else 0)
