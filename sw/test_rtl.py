#!/usr/bin/env python3
"""Kernel tests on the RTL (milestones M3, M4)."""
import argparse, os, random, re, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import gmt_cases as C
import golden as G
import rtl_run
from test_iss import VECT

MEMSZ = 1 << 22


def base_script(lat=(20, 20, 0, 1)):
    return [f'lat {lat[0]} {lat[1]} {lat[2]} {lat[3]}', 'csr 8 1']


def nus_case(seq, L, n_pe, fmt='I16', lat=(20, 20, 0, 1), extra=()):
    mem = bytearray(MEMSZ)
    img = C.image_nussinov(fmt)
    ia = 0x1000
    mem[ia:ia + len(img)] = img
    t = C.nussinov_task(mem, 0x10000, 0x300000, seq, L, n_pe, ia, len(img), fmt)
    sc = base_script(lat) + [f'csr 18 {t["desc"]:x}', 'run 20000000']
    rc, out, res = rtl_run.run(mem, n_pe, sc, [(0, MEMSZ)], extra=extra)
    m = bytearray(res[0]) if 0 in res else mem
    st = struct.unpack_from('<8I', m, t['status'])
    bad, corner = C.nussinov_check(m, t)
    return rc, out, st, bad, corner


def pol_case(fmt, idx, w, R, theta, kmax, n_pe, lat=(20, 20, 0, 1)):
    mem = bytearray(MEMSZ)
    img = C.image_policy(fmt)
    ia = 0x1000
    mem[ia:ia + len(img)] = img
    t = C.policy_setup(mem, 0x10000, 0x300000, fmt, idx, w, R, theta, kmax, n_pe, ia, len(img))
    sc = base_script(lat) + [f'csr 18 {t["desc"]:x}', 'run 20000000']
    rc, out, res = rtl_run.run(mem, n_pe, sc, [(0, MEMSZ)])
    m = bytearray(res[0])
    st = struct.unpack_from('<8I', m, t['status'])
    return rc, out, st, C.policy_check(m, t, st), t, m


def main_pol(pe):
    fails = 0
    idx, w, R = G.gridworld(4, 1.0)
    for fmt, th in (('F16', G.f2h(1e-3)), ('I32', 66), ('I16', 1)):
        rc, out, st, bad, t, m = pol_case(fmt, idx, w, R, th, 5000, pe)
        ok = rc == 0 and not bad and st[0] == 0
        print('ok  ' if ok else 'FAIL', 'policy', fmt, 'sweeps', st[1], 'delta', hex(st[2]), 'code', st[0], 'run', st[4], bad)
        if not ok:
            print(out[-500:])
            fails += 1
    return fails


def main_nus(pe, fmts=('I16', 'F16', 'I32'), rnd=6, seed=5):
    fails = 0
    for fmt in fmts:
        for s, L, e in VECT:
            rc, out, st, bad, corner = nus_case(s, L, pe, fmt)
            ok = rc == 0 and not bad and corner == e and st[0] == 0
            if not ok:
                print('FAIL', fmt, s[:20], L, 'corner', corner, 'want', e, 'code', st[0], 'bad', len(bad), bad[:2])
                print(out[-400:])
                fails += 1
        print('nussinov', fmt, 'vectors done, fails so far', fails)
    rng = random.Random(seed)
    for t in range(rnd):
        n = rng.choice([2, 5, 16, 17, 33, 47, 64, 90])
        L = rng.choice([0, 1, 3])
        fmt = rng.choice(fmts)
        s = ''.join(rng.choice('ACGU') for _ in range(n))
        lo = rng.choice([1, 40, 200])
        rc, out, st, bad, corner = nus_case(s, L, pe, fmt, lat=(lo, lo + rng.choice([0, 100]), rng.choice([0, 25]), t + 1))
        if rc or bad or st[0]:
            print('FAIL random', fmt, n, L, 'code', st[0], 'bad', len(bad), bad[:2], out[-300:])
            fails += 1
    return fails


def main_bsw(pe, n=4, seed=9):
    fails = 0
    rng = random.Random(seed)
    img = C.image_bsw()
    for t in range(n):
        mem = bytearray(MEMSZ)
        ia = 0x1000
        mem[ia:ia + len(img)] = img
        rows, mq = rng.choice([5, 16, 37]), rng.choice([7, 40, 120])
        refs = [[rng.randrange(4) for _ in range(rows)] for _ in (0, 1)]
        qrys = [[rng.randrange(4) for _ in range(mq)] for _ in (0, 1)]
        tk = C.bsw_task(mem, 0x10000, 0x300000, refs, qrys, 5, 1, pe, ia, len(img))
        rc, out, res = rtl_run.run(mem, pe, base_script() + [f'csr 18 {tk["desc"]:x}', 'run 5000000'], [(0, MEMSZ)])
        st = struct.unpack_from('<8I', res[0], tk['status'])
        bad = C.bsw_check(st, tk)
        if rc or bad or st[0]:
            print('FAIL bsw', rows, mq, 'code', st[0], bad, out[-300:])
            fails += 1
    print('bsw done, fails', fails)
    return fails


def run_task(img, make, pe, check, lat=(20, 20, 0, 1), name=''):
    """make(mem, img_addr, img_len) builds a task. check(mem, status, task) lists problems."""
    mem = bytearray(MEMSZ)
    ia = 0x1000
    mem[ia:ia + len(img)] = img
    t = make(mem, ia, len(img))
    rc, out, res = rtl_run.run(mem, pe, base_script(lat) + [f'csr 18 {t["desc"]:x}', 'run 20000000'], [(0, MEMSZ)])
    m = bytearray(res[0])
    st = struct.unpack_from('<8I', m, t['status'])
    probs = check(m, st, t)
    if rc or st[0] or probs:
        print('FAIL', name, 'rc', rc, 'code', st[0], probs, out[-300:])
        return 1
    return 0


def main_bsw32(pe, n=3, seed=19):
    fails = 0
    rng = random.Random(seed)
    img = C.image_bsw('I32')
    for t in range(n):
        rows, mq = rng.choice([5, 16, 37]), rng.choice([7, 40])
        refs = [[rng.randrange(4) for _ in range(rows)]] * 2
        qrys = [[rng.randrange(4) for _ in range(mq)]] * 2
        fails += run_task(img, lambda mem, ia, il: C.bsw_task(mem, 0x10000, 0x300000, refs, qrys, 5, 1, pe, ia, il, fmt='I32'), pe,
                          lambda m, st, tk: C.bsw_check(st, tk), name='bsw I32')
    print('bsw I32 done, fails', fails)
    return fails


def main_pairhmm(pe, n=6, seed=21):
    fails = 0
    rng = random.Random(seed)
    img = C.image_pairhmm()
    for t in range(n):
        rows, m = rng.choice([1, 3, 5, 16, 21, 33]), rng.choice([1, 2, 8, 19, 40])
        x, q, y = C.pairhmm_rand(rng, rows, m)
        lo = rng.choice([1, 40, 200])
        fails += run_task(img, lambda mem, ia, il: C.pairhmm_task(mem, 0x10000, 0x300000, x, q, y, pe, ia, il), pe,
                          lambda mm, st, tk: C.pairhmm_check(st, tk), (lo, lo + 40, 5, t + 1), f'pairhmm n{rows} m{m}')
    print('pairhmm done, fails', fails)
    return fails


def main_chain(pe, n=6, seed=22):
    fails = 0
    rng = random.Random(seed)
    img = C.image_chain()
    for t in range(n):
        k = rng.choice([1, 2, 7, 16, 17, 40, 90, 300])
        xs, ys, ws = C.chain_rand(rng, k)
        lo = rng.choice([1, 40, 200])
        fails += run_task(img, lambda mem, ia, il: C.chain_task(mem, 0x10000, 0x300000, xs, ys, ws, pe, ia, il), pe,
                          lambda mm, st, tk: C.chain_check(mm, st, tk), (lo, lo + 40, 5, t + 1), f'chain n{k}')
    print('chain done, fails', fails)
    return fails


def main_poa(pe, n=6, seed=23):
    fails = 0
    rng = random.Random(seed)
    img = C.image_poa()
    for t in range(n):
        V, m = rng.choice([1, 2, 9, 30, 70, 200]), rng.choice([1, 3, 16, 21, 40])
        b, pr, q = C.poa_rand(rng, V, rng.choice([2, 8, 60]), m)
        lo = rng.choice([1, 40, 200])
        fails += run_task(img, lambda mem, ia, il: C.poa_task(mem, 0x10000, 0x300000, b, pr, q, pe, ia, il), pe,
                          lambda mm, st, tk: C.poa_check(mm, st, tk), (lo, lo + 40, 5, t + 1), f'poa V{V} m{m}')
    print('poa done, fails', fails)
    return fails


NOPB = (14 << 27) | (14 << 59)


def raw_image(ac, ctrl=(), comp=()):
    from gmt_asm import pack_image
    return pack_image(300, list(ac), list(ctrl), list(comp), [])


def ld32(reg, v):
    """Load a 32-bit constant: LI sign-extends imm16, then LUI sets the upper half."""
    return f'    li {reg}, {v & 0xFFFF:#x}\n    lui {reg}, {v >> 16:#x}\n'


def fault_case(name, img, code, pe, extra_script=(), want_detail=None, desc_bad=False, status=True):
    """A faulting task beside a good Nussinov task. The good task must be unaffected."""
    mem = bytearray(MEMSZ)
    good = C.image_nussinov('I16')
    ga = 0x1000
    mem[ga:ga + len(good)] = good
    t = C.nussinov_task(mem, 0x10000, 0x100000, 'GGGGAAAACCCCGCAUCUAUGCAGAUUUUCAU', 3, pe, ga, len(good), 'I16')
    ba = 0x8000
    mem[ba:ba + len(img)] = img
    lay = C.Layout(mem, 0x200000)
    desc = lay.alloc(64)
    stat = lay.alloc(32)
    C.descriptor(mem, desc, 300, ba, len(img), 0x200000, 0x10000, [], stat)
    if desc_bad:
        struct.pack_into('<I', mem, desc, 0x12345678)
    struct.pack_into('<I', mem, stat, 0xDEAD)
    sc = base_script() + ['csr 14 ffff', f'csr 18 {t["desc"]:x}', f'csr 18 {desc:x}'] + list(extra_script) + \
         ['run 3000000', 'read 10', 'read 14c', 'read 10c']
    rc, out, res = rtl_run.run(mem, pe, sc, [(0, MEMSZ)])
    # A failed assertion ends the run before the dump: report it below instead of crashing here
    m = bytearray(res[0]) if 0 in res else mem
    st = struct.unpack_from('<8I', m, stat)
    bad, _ = C.nussinov_check(m, t)
    gst = struct.unpack_from('<8I', m, t['status'])
    probs = []
    if rc:
        probs.append('timeout')
    if bad or gst[0]:
        probs.append(f'good task damaged: code {gst[0]} bad {len(bad)}')
    if status and st[0] != 16 + code:
        probs.append(f'code {st[0]} want {16 + code}')
    if not status and st[0] != 0xDEAD:
        probs.append('status written')
    if want_detail is not None and st[7] != want_detail:
        probs.append(f'detail {st[7]} want {want_detail}')
    if f'csr 10c = 0000000{code:x}' not in out and f'csr 14c = 0000000{code:x}' not in out:
        probs.append('CTX_FAULT not set: ' + str(re.findall(r'csr 1.c = \w+', out)))
    print('ok  ' if not probs else 'FAIL', 'fault', name, probs)
    return 1 if probs else 0


def main_fault(pe):
    from gmt_asm import Assembler
    f = 0
    f += fault_case('ILLEGAL_CTRL', raw_image([NOPB, (25 << 27) | (14 << 59)]), 1, pe, want_detail=1)
    a = Assembler()
    ac, ct, co = a.assemble(""".comp
b: {I32 END} r1 = LOG2(r2)
.ctrl
go: cset b
    cwait
    halt
.ac
    pestart go
    pewait
    halt
""")
    co[0] |= 3 << 57          # fmt 11 in slot 0: LOG2 in I8x4 is illegal
    f += fault_case('ILLEGAL_COMP', raw_image(ac, ct, co), 2, pe, want_detail=0)
    a = Assembler()
    ac, ct, co = a.assemble(""".ac
    li a0, 0x100
    mv a1, mem[a0+0]
    halt
""")
    f += fault_case('WINDOW mem', raw_image(ac), 3, pe, want_detail=1)
    a = Assembler()
    ac, ct, co = a.assemble(""".ctrl
go: li a0, 0x7000
    mv a1, spm[a0+0]
    halt
.ac
    pestart go
    pewait
    halt
""")
    f += fault_case('WINDOW spm', raw_image(ac, ct), 3, pe, want_detail=1)
    # Stream lengths too large for a 32-bit end address must still fault at the start check (5.9,
    # 8.3, 14.4). The faulting task's window is [0x200000, 0x210000); each stream starts inside it.
    top = 0x210000
    big = [('WINDOW SQ read, RD_LEN 2^31+1', 5,
            ld32('a0', top - 16) + ld32('a1', 0x80000001) + '    mv sqcfg[0], a0\n    mv sqcfg[1], a1\n'),
           ('WINDOW SQ write, WR_LEN 2^31+1', 7,
            ld32('a0', top - 4) + ld32('a1', 0x80000001) + ld32('a2', 0x1234) +
            '    mv sqcfg[2], a0\n    mv sqcfg[3], a1\n' + '    mv sq, a2\n' * 2),
           ('WINDOW SQ PACK16 write, WR_LEN 2^32-1', 9,
            ld32('a0', top - 4) + ld32('a1', 0xFFFFFFFF) + ld32('a2', 0x1234) +
            '    mv sqcfg[2], a0\n    li a3, 1\n    mv sqcfg[4], a3\n    mv sqcfg[3], a1\n' + '    mv sq, a2\n' * 4)]
    for name, pc, body in big:
        ac, ct, co = Assembler().assemble('.ctrl\ngo:\n' + body + '    halt\n.ac\n    pestart go\n    pewait\n    halt\n')
        f += fault_case(name, raw_image(ac, ct, co), 3, pe, want_detail=pc)
    ac, ct, co = Assembler().assemble('.ac\n' + ld32('a6', top - 16) + ld32('a7', 0x80000001) + '    hs\n    halt\n')
    f += fault_case('WINDOW HS, count 2^31+1', raw_image(ac), 3, pe, want_detail=4)
    a = Assembler()
    ac, ct, co = a.assemble(""".ac
    mv a0, tail
    halt
""")
    f += fault_case('WATCHDOG', raw_image(ac), 5, pe, extra_script=['csr 28 400'])
    a = Assembler()
    ac, ct, co = a.assemble(""".ac
spin: jmp spin
""")
    f += fault_case('ABORT', raw_image(ac), 7, pe, extra_script=['wait 3000', 'csr 150 1'])
    bad = bytearray(raw_image([NOPB]))
    bad[0] = 0
    f += fault_case('IMAGE magic', bytes(bad), 6, pe)
    f += fault_case('descriptor magic', raw_image([NOPB]), 6, pe, desc_bad=True, status=False)
    return f


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pe', type=int, default=4)
    ap.add_argument('--part', default='nus,pol,bsw,ph,chain,poa,fault')
    a = ap.parse_args()
    parts = a.part.split(',')
    fails = 0
    if 'nus' in parts:
        fails += main_nus(a.pe)
    if 'pol' in parts:
        fails += main_pol(a.pe)
    if 'bsw' in parts:
        fails += main_bsw(a.pe)
        fails += main_bsw32(a.pe)
    if 'ph' in parts:
        fails += main_pairhmm(a.pe)
    if 'chain' in parts:
        fails += main_chain(a.pe)
    if 'poa' in parts:
        fails += main_poa(a.pe)
    if 'fault' in parts:
        fails += main_fault(a.pe)
    print('rtl failures', fails)
    sys.exit(1 if fails else 0)
