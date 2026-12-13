#!/usr/bin/env python3
"""Evaluation, spec 14.4 (milestone M8): measurements on the RTL, against the Section 12 models.

  kernels    cycles, L1 hit rate, and L2 traffic per kernel
  policy     Policy Evaluation sweep time, against the 12.2 formula
  ttail      the per-column cost of Nussinov, against the 16-cycle T_TAIL budget
  lookahead  Nussinov at L2 latency 200 across HS_PF_LINES
  latency    Nussinov across L2 latency, and the HS_QUEUE sweep
  ctx        throughput with N_CTX 1 versus 2 on mixed workloads, across L2 latency
  link       Nussinov across LINK_DEPTH
  wcb        Policy and Nussinov across WCB_ENTRIES

Each mode prints a Markdown table. `sw/eval.py all` runs them all.
"""
import os, random, re, struct, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import gmt_cases as C
import golden as G
import rtl_run

MEMSZ = 1 << 23
PE = int(os.environ.get('GMT_EVAL_PE', '16'))
WIN = 0x100000


def variant(name='', defs=''):
    os.environ['GMT_VAR'] = name
    os.environ['GMT_DEFS'] = defs


def macs(n):
    return n * (n * n - 1) // 6


def perf_reads(c=0):
    b = 0x100 + 0x40 * c
    return [f'read {b + o:x}' for o in (0x14, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30, 0x34)]


def counters(out, c=0):
    v = {k: int(x, 16) for k, x in re.findall(r'csr (\w+) = (\w+)', out)}
    b = 0x100 + 0x40 * c
    g = lambda o: v.get(f'{b + o:03x}', 0)
    return dict(run=g(0x14), stall=g(0x1C), switches=g(0x20), bundles=g(0x24), rd=g(0x28), wr=g(0x2C), hit=g(0x30), miss=g(0x34))


def nussinov_run(n, lat, pe=None):
    pe = pe or PE
    rng = random.Random(n)
    seq = ''.join(rng.choice('ACGU') for _ in range(n))
    mem = bytearray(MEMSZ)
    img = C.image_nussinov('I16')
    ia = 0x1000
    mem[ia:ia + len(img)] = img
    t = C.nussinov_task(mem, 0x10000, 0x700000, seq, 3, pe, ia, len(img), 'I16')
    sc = [f'lat {lat} {lat} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000'] + perf_reads()
    rc, out, res = rtl_run.run(mem, pe, sc, [(t['status'], 32)] + ([(0, MEMSZ)] if n <= 128 else []), timeout=3000)
    st = struct.unpack('<8I', res[t['status']])
    assert rc == 0 and st[0] == 0, out[-300:]
    if n <= 128:
        bad, _ = C.nussinov_check(bytearray(res[0]), t)
        assert not bad
    return st[4], counters(out)


def table(head, rows):
    print('| ' + ' | '.join(head) + ' |')
    print('|' + '---|' * len(head))
    for r in rows:
        print('| ' + ' | '.join(str(x) for x in r) + ' |')
    print()
    sys.stdout.flush()


def util(n, c, pe=None):
    return f'{100 * macs(n) / (c * 4 * (pe or PE)):.1f}%'


def kernel_task(kind, mem, rng, pe, base=0x100000, size=0x600000, ia=0x1000, item_pe=None):
    """A task sized like a real run of each kernel. Returns the task and the image size.
    item_pe: size the input as for this many PEs instead of pe (sw/eval_batched.py)."""
    ip = item_pe or pe
    if kind == 'nussinov':
        img = C.image_nussinov('I16')
        mem[ia:ia + len(img)] = img
        s = ''.join(rng.choice('ACGU') for _ in range(256))
        return C.nussinov_task(mem, base, size, s, 3, pe, ia, len(img), 'I16'), img
    if kind.startswith('policy'):
        fmt = kind.split()[1]
        img = C.image_policy(fmt)
        mem[ia:ia + len(img)] = img
        S, D = (512, 4) if fmt == 'I32' else (1024, 8)
        r = np.random.RandomState(S + D)
        idx = r.randint(0, S, size=(S, D))
        return C.policy_setup(mem, base, size, fmt, idx, np.full((S, D), 0.9 / D), r.rand(S), 0, 8, pe, ia, len(img)), img
    if kind == 'bsw':
        img = C.image_bsw('I16')
        mem[ia:ia + len(img)] = img
        refs = [[rng.randrange(4) for _ in range(4 * ip)] for _ in (0, 1)]
        qrys = [[rng.randrange(4) for _ in range(256)] for _ in (0, 1)]
        return C.bsw_task(mem, base, size, refs, qrys, 5, 1, pe, ia, len(img)), img
    if kind == 'pairhmm':
        img = C.image_pairhmm()
        mem[ia:ia + len(img)] = img
        x, q, y = C.pairhmm_rand(rng, 4 * ip, 256)
        return C.pairhmm_task(mem, base, size, x, q, y, pe, ia, len(img), prune=-(1 << 26)), img
    if kind == 'chain':
        img = C.image_chain()
        mem[ia:ia + len(img)] = img
        xs, ys, ws = C.chain_rand(rng, 1000)
        return C.chain_task(mem, base, size, xs, ys, ws, pe, ia, len(img)), img
    if kind == 'poa':
        img = C.image_poa()
        mem[ia:ia + len(img)] = img
        b, pr, s = C.poa_rand(rng, 300, 40, 4 * ip)
        return C.poa_task(mem, base, size, b, pr, s, pe, ia, len(img)), img
    raise ValueError(kind)


def mode_kernels():
    variant()
    print(f'Per kernel at N_PE = {PE}, L2 latency 200. Hit rate counts demand reads.\n')
    rows = []
    for k in ('nussinov', 'policy F16', 'policy I32', 'bsw', 'pairhmm', 'chain', 'poa'):
        rng = random.Random(4)
        mem = bytearray(MEMSZ)
        t, img = kernel_task(k, mem, rng, PE)
        sc = ['lat 200 200 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000'] + perf_reads()
        rc, out, res = rtl_run.run(mem, PE, sc, [(t['status'], 32)], timeout=3000)
        st = struct.unpack('<8I', res[t['status']])
        assert rc == 0 and st[0] in (0, 1), (k, st[0], out[-300:])
        c = counters(out)
        tot = max(1, c['hit'] + c['miss'])
        rows.append((k, st[4], f'{100 * c["stall"] / st[4]:.1f}%', c['bundles'], f'{100 * c["hit"] / tot:.1f}%',
                     f'{c["rd"] / st[4]:.2f}', f'{c["wr"] / st[4]:.2f}'))
    table(['Kernel', 'Cycles', 'Array idle', 'Bundles', 'L1 hit rate', 'L2 read B/cycle', 'L2 write B/cycle'], rows)


def mode_ttail():
    """Spec 12.1 floor: A_j + N_PE + T_TAIL + 2 per column. Solving for T_TAIL gives what RTL spends.
    L2 latency 1, so the 4-PE run measures the column cost and not its 64 KB L1 thrashing a 261 KB table."""
    print('Per-column cost of Nussinov, n = 510, L2 latency 1. `T_TAIL` measured = cycles left per column '
          'once the streamed words, `N_PE + 2`, and the 256 cycles per strip are taken out.\n')
    rows = []
    variant()
    for pe in (4, 8, 16):
        cyc, c = nussinov_run(510, 1, pe)
        R = 2 * pe
        n = 510
        strips = -(-n // R)
        npad = strips * R
        words = cols = 0
        for s in range(strips):
            i_top = npad - (s + 1) * R
            i_bot = i_top + R - 1
            for j in range(i_top, n):
                cols += 1
                words += j // 2 - (i_bot + 1) // 2 + 1 if j > i_bot else 0
        t = (cyc - words - cols * (pe + 2) - 256 * strips) / cols
        rows.append((pe, cyc, util(n, cyc, pe), cols, f'{t:.1f}'))
    table(['N_PE', 'Cycles', 'Utilization', 'Columns', 'T_TAIL measured'], rows)


def mode_lookahead():
    print('Nussinov n = 510, L2 latency 200, across `HS_PF_LINES`. Spec 12.1 models 74.1% from 16 lines up.\n')
    rows = []
    for k in (4, 8, 16, 32, 64):
        variant('' if k == 32 else f'_pf{k}', '' if k == 32 else f'-DGMT_HS_PF_LINES={k}')
        cyc, c = nussinov_run(510, 200)
        rows.append((k, cyc, util(510, cyc)))
    variant()
    table(['HS_PF_LINES', 'Cycles', 'Utilization'], rows)


def mode_latency():
    variant()
    print('Nussinov n = 510 across L2 latency, default parameters. Spec 12.1 models 74.1% to 400, then 58.4% at 800.\n')
    table(['L2 latency', 'Cycles', 'Utilization', 'L1 hit rate', 'L2 read B/cycle', 'L2 write B/cycle'], [
        (lat, cyc, util(510, cyc), f'{100 * c["hit"] / max(1, c["hit"] + c["miss"]):.1f}%', f'{c["rd"] / cyc:.2f}', f'{c["wr"] / cyc:.2f}')
        for lat, (cyc, c) in ((l, nussinov_run(510, l)) for l in (1, 100, 200, 400, 800))])
    print('Nussinov n = 510, L2 latency 200, across `HS_QUEUE`.\n')
    rows = []
    for q in (4, 8, 16):
        variant('' if q == 8 else f'_q{q}', '' if q == 8 else f'-DGMT_HS_QUEUE={q}')
        cyc, c = nussinov_run(510, 200)
        rows.append((q, cyc, util(510, cyc)))
    variant()
    table(['HS_QUEUE', 'Cycles', 'Utilization'], rows)


def mode_link():
    print('Nussinov n = 510, L2 latency 200, across `LINK_DEPTH`. Spec 12.1 models a knee at `T_TAIL + 2`.\n')
    rows = []
    for k in (12, 16, 20, 28, 36):
        variant('' if k == 20 else f'_lk{k}', '' if k == 20 else f'-DGMT_LINK_DEPTH={k}')
        cyc, c = nussinov_run(510, 200)
        rows.append((k, cyc, util(510, cyc)))
    variant()
    table(['LINK_DEPTH', 'Cycles', 'Utilization'], rows)


def mode_wcb():
    print('Policy Evaluation and Nussinov across `WCB_ENTRIES`, L2 latency 200 and 800. Policy is cycles per sweep in steady state.\n')
    rows = []
    dflt = max(32, 2 * PE)  # the gmt_pkg default
    for k in (4, 8, 16, 32):
        variant('' if k == dflt else f'_wcb{k}', '' if k == dflt else f'-DGMT_WCB_ENTRIES={k}')
        r = [k]
        for fmt, S, D in (('F16', 1024, 8), ('I32', 512, 4)):
            for lat in (200, 800):
                r.append(f'{(policy_run(fmt, S, D, 8, lat=lat)[0] - policy_run(fmt, S, D, 4, lat=lat)[0]) / 4:.0f}')
        cyc, c = nussinov_run(510, 200)
        r.append(f'{cyc} ({util(510, cyc)})')
        rows.append(r)
    variant()
    table(['WCB_ENTRIES', 'F16 1024 D=8, lat 200', 'Same, lat 800', 'I32 512 D=4, lat 200', 'Same, lat 800', 'Nussinov n=510, lat 200'], rows)


def mix_run(kinds, lat, n_ctx):
    """Makespan of a task list. Contexts share nothing but the array and L1."""
    os.environ['GMT_CTX'] = str(n_ctx)
    mem = bytearray(MEMSZ)
    ts = []
    ia = 0x1000
    for i, k in enumerate(kinds):
        t, img = kernel_task(k, mem, random.Random(10 + i), PE, base=0x100000 + i * 0x180000, size=0x180000, ia=ia)
        ia += -(-len(img) // 64) * 64
        ts.append(t)
    sc = [f'lat {lat} {lat} 0 1', 'csr 8 1'] + [f'csr 18 {t["desc"]:x}' for t in ts] + ['run 60000000']
    rc, out, res = rtl_run.run(mem, PE, sc, [(t['status'], 32) for t in ts], n_ctx=n_ctx, timeout=3000)
    assert rc == 0, out[-300:]
    for t in ts:
        assert struct.unpack('<I', res[t['status']][:4])[0] in (0, 1), t['kind']
    os.environ['GMT_CTX'] = '2'
    return int(re.search(r'run done cycles=(\d+)', out).group(1))


def policy_run(fmt, S, D, sweeps, lat=200, pe=None):
    pe = pe or PE
    r = np.random.RandomState(S + D)
    idx = r.randint(0, S, size=(S, D))
    mem = bytearray(MEMSZ)
    img = C.image_policy(fmt)
    ia = 0x1000
    mem[ia:ia + len(img)] = img
    t = C.policy_setup(mem, 0x10000, 0x700000, fmt, idx, np.full((S, D), 0.9 / D), r.rand(S), 0, sweeps, pe, ia, len(img))
    sc = [f'lat {lat} {lat} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000'] + perf_reads()
    rc, out, res = rtl_run.run(mem, pe, sc, [(0, MEMSZ)], timeout=3000)
    m = bytearray(res[0])
    st = struct.unpack_from('<8I', m, t['status'])
    assert rc == 0 and not C.policy_check(m, t, st), (out[-300:], C.policy_check(m, t, st))
    return st[4], counters(out)


def mode_policy():
    variant()
    print(f'Policy Evaluation, cycles per sweep in steady state at N_PE = {PE}: the difference between 8 and 4 '
          'sweeps, so the cold first sweep drops out. Results stay golden-exact.\n')
    rows = []
    for fmt, S, D in (('F16', 256, 4), ('F16', 1024, 4), ('F16', 1024, 8), ('I32', 512, 4)):
        a, _ = policy_run(fmt, S, D, 4)
        b, c = policy_run(fmt, S, D, 8)
        vpw = 1 if fmt == 'I32' else 2
        sp = S // PE
        model = S // vpw + sp * (D + 5 + (1 if fmt == 'I32' else 0)) + 3 * PE + 32
        per = (b - a) / 4
        rows.append((fmt, S, D, f'{per:.0f}', model, f'{per / model:.2f}x', f'{(S * D) / per:.1f}'))
    table(['Format', 'States', 'D', 'Cycles per sweep', 'Spec model', 'Ratio', 'Nonzeros per cycle'], rows)


def mode_ctx():
    variant()
    print('Makespan of a task list with `N_CTX` 1 and 2 across L2 latency, N_PE = {}. Gain is cycles(1) / cycles(2).\n'.format(PE))
    mixes = [('pairhmm', 'poa', 'chain', 'bsw'), ('policy F16', 'chain', 'policy I32', 'poa'), ('nussinov', 'policy F16')]
    rows = []
    for mix in mixes:
        for lat in (50, 200, 400, 800):
            a = mix_run(mix, lat, 1)
            b = mix_run(mix, lat, 2)
            rows.append((' + '.join(mix), lat, a, b, f'{a / b:.2f}x'))
    table(['Mix', 'L2 latency', 'N_CTX = 1', 'N_CTX = 2', 'Gain'], rows)


if __name__ == '__main__':
    modes = dict(kernels=mode_kernels, policy=mode_policy, ttail=mode_ttail, lookahead=mode_lookahead, latency=mode_latency, link=mode_link, wcb=mode_wcb, ctx=mode_ctx)
    want = sys.argv[1:] or ['all']
    for m in (modes if want == ['all'] else want):
        t0 = time.time()
        print(f'## {m}\n')
        modes[m]()
        print(f'<!-- {time.time() - t0:.0f} s -->\n')
