#!/usr/bin/env python3
"""ISS vs golden (spec 14.1, milestone M0): reference programs on the instruction-set simulator."""
import os, random, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import gmt_cases as C
import golden as G
from gmt_iss import IssFault, Mem, Sim

VECT = [('A', 0, 0), ('AAAA', 0, 0), ('ACGU', 0, 2), ('GGGAAAUCC', 0, 3), ('GGGAAAUCC', 3, 3), ('GCAUCUAUGC', 0, 4),
        ('GCAUCUAUGC', 3, 3), ('GGGGAAAACCCC', 3, 4),
        ('CAGAUUUUCAUAUUAUGCAGAAAAUCUACUUCGCCUGAUACGAGUCGGUUAUCUUCGGAUACUG', 3, 24)]


def run_nus(seq, L, n_pe, fmt):
    img = C.image_nussinov(fmt)
    m = Mem()
    t = C.nussinov_task(m.b, 0x10000, 0x400000, seq, L, n_pe, 0, 0, fmt)
    args = list(struct.unpack_from('<7I', m.b, t['desc'] + 0x20))
    sim = Sim(m, img, args, n_pe=n_pe)
    res = sim.run()
    bad, corner = C.nussinov_check(m.b, t)
    return bad, corner, res, sim


def main():
    fails = 0
    for fmt in ('I16', 'F16', 'I32'):
        for s, L, e in VECT:
            bad, corner, res, sim = run_nus(s, L, 4, fmt)
            if bad or corner != e or res[2] != 0:
                fails += 1
                print('FAIL', fmt, s, L, 'corner', corner, 'want', e, 'bad cells', len(bad), bad[:3], res)
            if sim.warnings:
                fails += 1
                print('FAIL warnings', list(sim.warnings)[:4])
    rng = random.Random(1)
    for t in range(60):
        n = rng.choice([1, 2, 3, 5, 8, 9, 16, 17, 31, 33, 47, 64, 65])
        P = rng.choice([1, 2, 4, 8, 16])
        L = rng.choice([0, 1, 3])
        s = ''.join(rng.choice('ACGU') for _ in range(n))
        bad, corner, res, sim = run_nus(s, L, P, rng.choice(['I16', 'I32', 'F16']))
        if bad:
            fails += 1
            print('FAIL random', P, L, s, len(bad), bad[:3])
    print('nussinov ISS failures', fails)
    return fails


def run_pol(fmt, n_pe, idx, w, R, theta, kmax):
    img = C.image_policy(fmt)
    m = Mem()
    t = C.policy_setup(m.b, 0x10000, 0x400000, fmt, idx, w, R, theta, kmax, n_pe, 0, 0)
    args = list(struct.unpack_from('<7I', m.b, t['desc'] + 0x20))
    sim = Sim(m, img, args, n_pe=n_pe)
    res = sim.run()
    st = [res[2], res[0], res[1]]
    return C.policy_check(m.b, t, st), t, st, m


def main_pol():
    fails = 0
    idx, w, R = G.gridworld(4, 1.0)
    for fmt, th in (('F16', G.f2h(1e-3)), ('I32', 66), ('I16', 1)):
        for P in (4, 16):
            bad, t, st, m = run_pol(fmt, P, idx, w, R, th, 5000)
            v = C.policy_read(m.b, t)
            if fmt == 'F16':
                top = [float(G.h2f(x)) for x in v[:4]]
            elif fmt == 'I32':
                top = [round(G.s32(x) / 65536, 3) if hasattr(G, 's32') else x for x in v[:4]]
            else:
                top = [G.s16(x) / 256 for x in v[:4]]
            print(fmt, 'P', P, 'sweeps', st[1], 'code', st[0], 'top', top, 'bad', bad)
            fails += 1 if bad else 0
    print('policy ISS failures', fails)
    return fails


def run_task(img, make, n_pe):
    """make(mem) builds a task. Returns (status words as RTL writes them, task, memory, simulator)."""
    m = Mem()
    t = make(m.b)
    args = list(struct.unpack_from('<7I', m.b, t['desc'] + 0x20))
    sim = Sim(m, img, args, n_pe=n_pe)
    res = sim.run()
    return [res[2], res[0], res[1]], t, m, sim


def bad_run(name, probs, sim):
    if sim.warnings:
        probs = probs + ['ISS warnings ' + str(list(sim.warnings)[:3])]
    if probs:
        print('FAIL', name, probs)
    return 1 if probs else 0


def main_pairhmm():
    fails = 0
    rng = random.Random(11)
    img = C.image_pairhmm()
    for t in range(14):
        P = rng.choice([4, 8, 16])
        n, m = rng.choice([1, 3, 5, 16, 21, 33]), rng.choice([1, 2, 8, 19, 40])
        x, q, y = C.pairhmm_rand(rng, n, m)
        st, tk, mem, sim = run_task(img, lambda b: C.pairhmm_task(b, 0x10000, 0x400000, x, q, y, P, 0, 0), P)
        fails += bad_run(f'pairhmm P{P} n{n} m{m}', C.pairhmm_check(st, tk) + ([f'code {st[0]}'] if st[0] else []), sim)
        # the fixed-point result must track the real likelihood; pruning off for this comparison
        p = tk['p']
        ref = G.pairhmm_float(x, q, y, p['tmm'], p['tgm'], p['tmo'], p['tgx'], p['d0'])
        full = G.pairhmm(x, q, y, p['tmm'], p['tgm'], p['tmo'], p['tgx'], -(1 << 30), p['d0']) / 256
        if abs(full - ref) > 0.02 * (n + m) + 0.1:
            fails += 1
            print('FAIL pairhmm accuracy', n, m, full, ref)
    print('pairhmm ISS failures', fails)
    return fails


def main_chain():
    fails = 0
    rng = random.Random(12)
    img = C.image_chain()
    for t in range(14):
        P = rng.choice([4, 8, 16])
        n = rng.choice([1, 2, 7, 16, 17, 40, 90, 300])
        xs, ys, ws = C.chain_rand(rng, n)
        st, tk, mem, sim = run_task(img, lambda b: C.chain_task(b, 0x10000, 0x400000, xs, ys, ws, P, 0, 0), P)
        fails += bad_run(f'chain P{P} n{n}', C.chain_check(mem.b, st, tk) + ([f'code {st[0]}'] if st[0] else []), sim)
    print('chain ISS failures', fails)
    return fails


def main_poa():
    fails = 0
    rng = random.Random(13)
    img = C.image_poa()
    for t in range(14):
        P = rng.choice([4, 8, 16])
        V, m = rng.choice([1, 2, 9, 30, 70, 200]), rng.choice([1, 3, 16, 21, 40])
        b, pr, q = C.poa_rand(rng, V, rng.choice([2, 8, 60]), m)
        st, tk, mem, sim = run_task(img, lambda x: C.poa_task(x, 0x10000, 0x400000, b, pr, q, P, 0, 0), P)
        fails += bad_run(f'poa P{P} V{V} m{m}', C.poa_check(mem.b, st, tk) + ([f'code {st[0]}'] if st[0] else []), sim)
    print('poa ISS failures', fails)
    return fails


def main_bsw():
    fails = 0
    rng = random.Random(3)
    img = C.image_bsw()
    for t in range(12):
        P = rng.choice([4, 8, 16])
        n, mq = rng.choice([5, 16, 23, 40]), rng.choice([3, 17, 40])
        refs = [[rng.randrange(4) for _ in range(n)] for _ in (0, 1)]
        qrys = [[rng.randrange(4) for _ in range(mq)] for _ in (0, 1)]
        refs[1] = refs[1][:n]
        m = Mem()
        tk = C.bsw_task(m.b, 0x10000, 0x400000, refs, qrys, 5, 1, P, 0, 0)
        args = list(struct.unpack_from('<7I', m.b, tk['desc'] + 0x20))
        sim = Sim(m, img, args, n_pe=P)
        res = sim.run()
        bad = C.bsw_check([res[2], res[0]], tk)
        if bad:
            fails += 1
            print('FAIL bsw', P, n, mq, bad)
    img = C.image_bsw('I32')
    for t in range(6):
        P = rng.choice([4, 8, 16])
        n, mq = rng.choice([5, 16, 23, 40]), rng.choice([3, 17, 40])
        refs = [[rng.randrange(4) for _ in range(n)]] * 2
        qrys = [[rng.randrange(4) for _ in range(mq)]] * 2
        st, tk, mem, sim = run_task(img, lambda b: C.bsw_task(b, 0x10000, 0x400000, refs, qrys, 5, 1, P, 0, 0, fmt='I32'), P)
        fails += bad_run(f'bsw I32 P{P}', C.bsw_check(st, tk), sim)
    print('bsw ISS failures', fails)
    return fails


def main_races():
    """Negative controls: each deliberate violation of spec 6.6 and 6.1 must be flagged."""
    from gmt_asm import Assembler, pack_image
    head = """.comp
blk: {I32 END} r1 = COPY(r2) || SP0 = COPY(r3)
rd:  {I32 END} r4 = COPY(SP0)
sq:  {I32 END} SQ = COPY(r2)
.ctrl
go: li a0, 0
    li a1, 4
    mv spm[a0+0], a1
    mv spm[a0+1], a1
    li a10, 1 || li a11, 0
    li a12, 0 || li a13, 0
    li a14, 1
"""
    tail = """
    cwait
    halt
.ac
    pestart go
    pewait
    halt
"""
    cases = [('control writes a register the block reads', 'cset blk\n    mv r2, a1', 'race: rf 2'),
             ('control reads a register the block writes', 'cset blk\n    mv a2, r1', 'race: rf 1'),
             ('control writes SPM the block reads', 'cset rd\n    mv spm[a0+0], a1', 'race: sp 0'),
             ('control reads SPM the block writes', 'cset blk\n    mv a2, spm[a0+0]', 'race: sp 0'),
             ('both engines use the write queue', 'li a3, 8\n    mv sqcfg[3], a3\n    cset sq\n    mv sq, a1', 'race: queue sq-write'),
             ('no race once CWAIT separates them', 'cset blk\n    cwait\n    mv r2, a1', None)]
    fails = 0
    for name, body, want in cases:
        ac, ct, co = Assembler().assemble(head + '    ' + body + tail)
        m = Mem()
        sim = Sim(m, pack_image(300, ac, ct, co, []), [0] * 7, n_pe=1)
        sim.run()
        hit = any(want in w for w in sim.warnings) if want else not any('race' in w for w in sim.warnings)
        if not hit:
            fails += 1
            print('FAIL race check:', name, list(sim.warnings))
    ac, ct, co = Assembler().assemble(""".ctrl
go: mv a0, link || mv a1, link
    halt
.ac
    pestart go
    li a0, 1
    mv head, a0
    mv head, a0
    pewait
    halt
""")
    try:
        Sim(Mem(), pack_image(300, ac, ct, co, []), [0] * 7, n_pe=1).run()
        fails += 1
        print('FAIL race check: two pops in a control bundle were not flagged')
    except IssFault:
        pass
    print('race check failures', fails)
    return fails


if __name__ == '__main__':
    r = main_races()
    r += main()
    r += main_pol()
    r += main_bsw()
    r += main_pairhmm()
    r += main_chain()
    r += main_poa()
    sys.exit(1 if r else 0)
