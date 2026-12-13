"""Shared test-case construction: memory layout, descriptors, images, expected results."""
import math
import struct
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from gmt_asm import build
from kernels import nussinov as nus, policy as pol, bsw as bswk, pairhmm as phk, chain as chk, poa as poak
import golden as G

SYMS = {'A': 0, 'C': 1, 'G': 2, 'U': 3, 'T': 3}


def nus_pairs(score_bits=1):
    t = {}
    for a, b in G.PAIRS:
        t[(SYMS[a], SYMS[b])] = score_bits
    return t


def image_nussinov(fmt='I16', pad=False):
    sb = 1 if fmt != 'F16' else 0x3C00
    return build(5, nus.source(fmt, pad), nus.lut(nus_pairs(sb)), sat=1)


def image_policy(fmt='F16'):
    return build(6, pol.source(fmt), [], sat=1, qshift=0 if fmt == 'F16' else 15)


class Layout:
    """A window of memory for one task."""

    def __init__(self, mem, base):
        self.mem, self.base, self.cur = mem, base, base

    def alloc(self, size, align=64):
        self.cur = -(-self.cur // align) * align
        a = self.cur
        self.cur += size
        return a

    def put(self, data, align=64):
        a = self.alloc(len(data), align)
        self.mem[a:a + len(data)] = data
        return a


def descriptor(mem, addr, kid, img_addr, img_len, mem_base, mem_size, args, status, flags=0, waymask=0, spm=0, loop=0):
    a = list(args) + [0] * (7 - len(args))
    w = [0x474D5431, kid | flags | waymask << 20, img_addr, img_len, mem_base, mem_size, spm, loop] + a + [status]
    struct.pack_into('<16I', mem, addr, *w)


def nussinov_task(mem, base, size, seq, L, n_pe, img_addr, img_len, fmt='I16', flags=0, waymask=0, spm=0):
    lay = Layout(mem, base)
    n = len(seq)
    R = 2 * n_pe
    npad = -(-n // R) * R
    syms = [SYMS[c] for c in seq] + [4] * (npad - n)
    sa = lay.put(b''.join(struct.pack('<I', s | s << 16) for s in syms))
    col = lay.alloc(4 * (n * (n + 1) // 2 + 16 * n + 8) + 64)
    desc = lay.alloc(64)
    status = lay.alloc(32)
    # ARG4: SPM_SIZE, which the program needs for its row store. The default window is 512 / N_CTX.
    args = [sa, n, L, col, (spm >> 16) or 512 // int(os.environ.get('GMT_CTX', '2'))]
    descriptor(mem, desc, 5, img_addr, img_len, base, size, args, status, flags, waymask, spm)
    return dict(kind='nussinov', desc=desc, status=status, col=col, n=n, L=L, seq=seq, fmt=fmt)


def nussinov_get(mem, t):
    """Table reader: lane of pair word, like spec_iss.py."""
    n, col = t['n'], t['col']

    def get(i, j):
        if t['fmt'] == 'I32':
            w = struct.unpack_from('<I', mem, col + 4 * (j * (j + 1) // 2 + j - i))[0]
            return G.s32(w)
        w = struct.unpack_from('<I', mem, col + 4 * (G.col_base(j) + j // 2 - i // 2))[0]
        v = (w >> (16 * (i % 2))) & 0xFFFF
        if t['fmt'] == 'F16':
            return float(G.h2f(v))
        return G.s16(v)
    return get


def nussinov_check(mem, t):
    x = list(t['seq'])
    Gt = G.nussinov(x, t['L'])
    get = nussinov_get(mem, t)
    bad = []
    n = t['n']
    for j in range(n):
        for i in range(j + 1):
            if get(i, j) != Gt[i][j]:
                bad.append((i, j, get(i, j), Gt[i][j]))
    return bad, Gt[0][n - 1] if n else 0


def policy_stream_f16(idx, w, R, n_pe, fmt='F16'):
    """Row image for F16 or I16 (spec 11.6). w, R already in element bits. Returns (per-PE words, S_P, D)."""
    S, D = idx.shape
    sp = -(-S // n_pe)
    sp += sp % 2
    pes = [[] for _ in range(n_pe)]
    for s in range(sp * n_pe):
        p = s // sp
        if s < S:
            pes[p].append((R[s] & 0xFFFF) << 16 | s)
            for d in range(D):
                pes[p].append((w[s][d] & 0xFFFF) << 16 | int(idx[s, d]))
        else:
            pes[p].append(s)
            pes[p] += [0] * D
    return pes, sp, D


def policy_stream_i32(idx, w, R, n_pe):
    S, D = idx.shape
    sp = -(-S // n_pe)
    sp += sp % 2
    pes = [[] for _ in range(n_pe)]
    for s in range(sp * n_pe):
        p = s // sp
        if s < S:
            pes[p].append(R[s] & 0xFFFFFFFF)
            pes[p].append(s)
            for d in range(D):
                pes[p].append((w[s][d] & 0xFFFF) << 16 | int(idx[s, d]))
        else:
            pes[p].append(0)
            pes[p].append(s)
            pes[p] += [0] * D
    return pes, sp, D


def policy_task(mem, base, size, pes, sp, D, theta, kmax, n_pe, img_addr, img_len, fmt='F16', n_bank=None, flags=0, waymask=0):
    lay = Layout(mem, base)
    n_bank = n_bank or max(1, n_pe // 4)
    words = max(len(p) for p in pes)
    lines = -(-4 * words // 64)
    while lines % n_bank != 1 % n_bank:
        lines += 1
    stride = lines * 64
    a0 = lay.alloc(stride * n_pe)
    for p, ws in enumerate(pes):
        mem[a0 + p * stride:a0 + p * stride + 4 * len(ws)] = b''.join(struct.pack('<I', x) for x in ws)
    vb = 4 if fmt == 'I32' else 2
    v = lay.alloc(sp * n_pe * vb)
    desc = lay.alloc(64)
    status = lay.alloc(32)
    args = [a0, sp, D, v, theta, kmax, stride]
    descriptor(mem, desc, 6, img_addr, img_len, base, size, args, status, flags, waymask)
    return dict(kind='policy', desc=desc, status=status, v=v, sp=sp, n_pe=n_pe, fmt=fmt)


def policy_inputs(fmt, idx, w, R):
    """Quantize a problem for a format. Returns stream words, S_P, D, golden runner."""
    S, D = idx.shape
    if fmt == 'F16':
        wb = [[G.f2h(w[s, d]) for d in range(D)] for s in range(S)]
        rb = [G.f2h(R[s]) for s in range(S)]
        return wb, rb
    if fmt == 'I16':
        wq = [[int(round(w[s, d] * 32768)) if w[s, d] < 1 else 32767 for d in range(D)] for s in range(S)]
        rq = [int(round(R[s] * 256)) for s in range(S)]
        return wq, rq
    wq = [[int(round(w[s, d] * 32768)) if w[s, d] < 1 else 32767 for d in range(D)] for s in range(S)]
    rq = [int(round(R[s] * 65536)) for s in range(S)]
    return wq, rq


def policy_setup(mem, base, size, fmt, idx, w, R, theta, kmax, n_pe, img_addr, img_len, flags=0, waymask=0):
    """theta in format bits. Returns task dict with 'exp' = (values, sweeps, delta bits)."""
    import numpy as np
    wq, rq = policy_inputs(fmt, idx, w, R)
    if fmt == 'I32':
        pes, sp, D = policy_stream_i32(idx, wq, rq, n_pe)
        V, k, dl = G.policy_fix(idx, np.array(wq), rq, theta, kmax, 32)
        exp = ([v & 0xFFFFFFFF for v in V], k, dl)
    elif fmt == 'I16':
        pes, sp, D = policy_stream_f16(idx, wq, rq, n_pe, fmt)
        V, k, dl = G.policy_fix(idx, np.array(wq), rq, theta, kmax, 16)
        exp = ([v & 0xFFFF for v in V], k, dl)
    else:
        pes, sp, D = policy_stream_f16(idx, wq, rq, n_pe, fmt)
        V, k, dl = G.policy_f16(idx, w, R, theta, kmax)
        exp = ([G.f2h(v) for v in V], k, dl)
    t = policy_task(mem, base, size, pes, sp, D, theta, kmax, n_pe, img_addr, img_len, fmt, flags=flags, waymask=waymask)
    t['exp'] = exp
    t['S'] = idx.shape[0]
    return t


def policy_read(mem, t):
    S = t['S']
    if t['fmt'] == 'I32':
        return list(struct.unpack_from(f'<{S}I', mem, t['v']))
    return list(struct.unpack_from(f'<{S}H', mem, t['v']))


def policy_check(mem, t, st):
    """st: status record words. Returns list of problems."""
    v = policy_read(mem, t)
    e, k, dl = t['exp']
    bad = []
    if v != list(e):
        n = sum(1 for a, b in zip(v, e) if a != b)
        bad.append(f'V mismatch {n}/{len(e)}, first {[hex(x) for x in v[:4]]} want {[hex(x) for x in e[:4]]}')
    if st[1] != k:
        bad.append(f'sweeps {st[1]} want {k}')
    return bad


def image_bsw(fmt='I16'):
    return build(1, bswk.source(fmt), bswk.lut(), sat=1)


def bsw_task(mem, base, size, refs, qrys, go, ge, n_pe, img_addr, img_len, flags=0, fmt='I16'):
    """refs, qrys: two symbol lists each (one per lane), equal lengths within a pair. I32 uses the first."""
    i32 = fmt == 'I32'
    lay = Layout(mem, base)
    m = len(qrys[0])
    passes = -(-len(refs[0]) // n_pe)
    rows = passes * n_pe
    rw = []
    for i in range(rows):
        a = refs[0][i] if i < len(refs[0]) else 4
        b = refs[1][i] if i < len(refs[1]) else 4
        rw.append(a if i32 else a | b << 16)
    ra = lay.put(b''.join(struct.pack('<I', x) for x in rw))
    st = []
    neg = bswk.NEG[fmt]
    for j in range(m):
        st += [qrys[0][j] if i32 else qrys[0][j] | qrys[1][j] << 16, 0, neg]
    sa = lay.put(b''.join(struct.pack('<I', x) for x in st))
    desc = lay.alloc(64)
    status = lay.alloc(32)
    mul = 1 if i32 else 0x10001
    args = [sa, m, ra, passes, go * mul, ge * mul]
    descriptor(mem, desc, 1, img_addr, img_len, base, size, args, status, flags)
    exp = [G.bsw(refs[0], qrys[0], go, ge, bits=32)] if i32 else [G.bsw(refs[k], qrys[k], go, ge) for k in (0, 1)]
    return dict(kind='bsw', desc=desc, status=status, exp=exp, fmt=fmt)


def bsw_check(st, t):
    r = st[1]
    got = [G.s32(r)] if t['fmt'] == 'I32' else [G.s16(r), G.s16(r >> 16)]
    return [] if got == t['exp'] else [f'best {got} want {t["exp"]}']


# ---- PairHMM (spec 11.2)
def image_pairhmm():
    return build(2, phk.source(), G.ph_lut(), sat=1, lshift=G.PH_LSHIFT)


def ph_params(m):
    """Transitions in log2, units of 1/256: match to match, gap to match, gap open, gap extend."""
    q = lambda p: int(round(math.log2(p) * 256))
    return dict(tmm=q(0.9), tgm=q(0.9), tmo=q(0.05), tgx=q(0.1), prune=-(180 * 256), d0=q(1 / m))


def pairhmm_task(mem, base, size, x, qual, y, n_pe, img_addr, img_len, flags=0, prune=None):
    lay = Layout(mem, base)
    n, m = len(x), len(y)
    passes = -(-n // n_pe)
    p = ph_params(m)
    if prune is not None:
        p['prune'] = prune
    st = []
    for s in y:
        st += [s, G.PH_NEG & 0xFFFFFFFF, G.PH_NEG & 0xFFFFFFFF, p['d0'] & 0xFFFFFFFF]
    sa = lay.put(b''.join(struct.pack('<I', v) for v in st))
    rows = []
    for i in range(passes * n_pe):
        rows += [x[i], qual[i]] if i < n else [7, 1]
    ra = lay.put(b''.join(struct.pack('<I', v) for v in rows))
    pb = lay.put(b''.join(struct.pack('<i', p[k]) for k in ('d0', 'tmm', 'tgm', 'tmo', 'tgx', 'prune')))
    desc = lay.alloc(64)
    status = lay.alloc(32)
    descriptor(mem, desc, 2, img_addr, img_len, base, size, [sa, m, ra, passes, n - 1, pb], status, flags)
    exp = G.pairhmm(x, qual, y, p['tmm'], p['tgm'], p['tmo'], p['tgx'], p['prune'], p['d0'])
    return dict(kind='pairhmm', desc=desc, status=status, exp=exp, x=x, q=qual, y=y, p=p)


def pairhmm_check(st, t):
    got = G.s32(st[1])
    return [] if got == t['exp'] else [f'likelihood {got} want {t["exp"]}']


def pairhmm_rand(rng, n, m):
    y = [rng.randrange(4) for _ in range(m)]
    x = [y[(i + m // 4) % m] if rng.random() < 0.9 else rng.randrange(4) for i in range(n)]
    return x, [rng.randrange(10, 32) for _ in range(n)], y


# ---- Chain (spec 11.4)
def image_chain():
    return build(4, chk.source(), chk.lut(), sat=1, qshift=8)


def chain_task(mem, base, size, xs, ys, ws, n_pe, img_addr, img_len, flags=0, maxd=5000, bw=500, c=38):
    lay = Layout(mem, base)
    n = len(xs)
    N = 4 * n_pe
    rec = []
    for k in range(n):
        rec += [xs[k], ys[k], ws[k], (ws[k] << 8) + (k & 255)]
    rec += [0, 0, 0, 0] * (N + 1)
    ra = lay.put(b''.join(struct.pack('<I', v & 0xFFFFFFFF) for v in rec))
    out = lay.alloc(4 * n + 64)
    desc = lay.alloc(64)
    status = lay.alloc(32)
    descriptor(mem, desc, 4, img_addr, img_len, base, size, [ra, n, c, maxd, bw, out], status, flags)
    return dict(kind='chain', desc=desc, status=status, out=out, n=n, exp=G.chain(xs, ys, ws, N, maxd, bw, c))


def chain_check(mem, st, t):
    got = list(struct.unpack_from(f'<{t["n"]}i', mem, t['out']))
    if got != t['exp']:
        i = next(i for i, (a, b) in enumerate(zip(got, t['exp'])) if a != b)
        return [f'S[{i}] = {got[i]:#x} want {t["exp"][i]:#x}']
    return [] if st[1] == max(t['exp']) else [f'best {st[1]:#x}']


def chain_rand(rng, n):
    """Anchors along a few noisy diagonals, sorted by x, as a sorted seed list would be."""
    a = []
    for d in range(max(1, n // 24)):
        x, y = rng.randrange(1000, 3000), rng.randrange(1000, 3000)
        for _ in range(n):
            x += rng.randrange(5, 90)
            y += rng.randrange(5, 90)
            a.append((x, y, rng.randrange(11, 20)))
    a.sort()
    a = a[:n]
    return [p[0] for p in a], [p[1] for p in a], [p[2] for p in a]


# ---- POA (spec 11.3)
def image_poa():
    return build(3, poak.source(), poak.lut(), sat=1)


def poa_task(mem, base, size, bases, preds, seq, n_pe, img_addr, img_len, go=4, ge=1, spm=0, flags=0):
    lay = Layout(mem, base)
    V, m = len(bases), len(seq)
    passes = -(-m // n_pe)
    rows = passes * n_pe
    sz = (spm >> 16) or 512 // int(os.environ.get('GMT_CTX', '2'))
    st = []
    for b in bases:
        st += [b, 0, G.POA_NEG & 0xFFFFFFFF]
    sa = lay.put(b''.join(struct.pack('<I', v) for v in st))
    qa = lay.put(b''.join(struct.pack('<I', seq[i] if i < m else 4) for i in range(rows)))
    pl = []
    for v in range(V):
        pl.append(len(preds[v]))
        pl += [v - u for u in preds[v]]
    la = lay.put(b''.join(struct.pack('<I', v) for v in pl))
    mv = lay.alloc(4 * V * rows)
    pb = lay.put(struct.pack('<4I', mv, go, ge, 2 * sz - 1))
    desc = lay.alloc(64)
    status = lay.alloc(32)
    descriptor(mem, desc, 3, img_addr, img_len, base, size, [sa, V, qa, passes, la, len(pl), pb], status, flags, spm=spm)
    lut = poak.lut()
    score = lambda a, b: G.s16(lut[8 * a + b])
    H, moves = G.poa(bases, preds, seq, go, ge, score)
    return dict(kind='poa', desc=desc, status=status, mv=mv, V=V, m=m, H=H, moves=moves)


def poa_check(mem, st, t):
    V, m = t['V'], t['m']
    got = [list(struct.unpack_from(f'<{V}I', mem, t['mv'] + 4 * V * j)) for j in range(m)]
    bad = sum(1 for j in range(m) for v in range(V) if got[j][v] != t['moves'][j][v])
    best = max(max(r) for r in t['H'])
    pr = []
    if bad:
        j, v = next((j, v) for j in range(m) for v in range(V) if got[j][v] != t['moves'][j][v])
        pr.append(f'{bad} move words differ, first [{j}][{v}] = {got[j][v]:#x} want {t["moves"][j][v]:#x}')
    if st[1] != best:
        pr.append(f'best {st[1]} want {best}')
    else:
        row, node = st[2] >> 16, st[2] & 0xFFFF
        if row >= m or node >= V or t['H'][row][node] != best:
            pr.append(f'position {row},{node} does not hold the best score')
    return pr


def poa_rand(rng, V, reach, m):
    """A random DAG in topological order, with branches and merges reaching up to `reach` nodes back."""
    bases = [rng.randrange(4) for _ in range(V)]
    preds = [[]]
    for v in range(1, V):
        c = {v - 1}
        while rng.random() < 0.3:
            c.add(max(0, v - rng.randrange(1, reach + 1)))
        preds.append(sorted(c))
    start = rng.randrange(0, max(1, V - m))
    seq = [bases[min(V - 1, start + i)] if rng.random() < 0.85 else rng.randrange(4) for i in range(m)]
    return bases, preds, seq


def trace_cases(pe, rng):
    """Cases sw/test_trace.py adds to its own list: name, image, setup."""
    x, q, y = pairhmm_rand(rng, 2 * pe + 3, 12)
    yield 'pairhmm', image_pairhmm(), lambda mem, ia, il: pairhmm_task(mem, 0x10000, 0x200000, x, q, y, pe, ia, il)
    xs, ys, ws = chain_rand(rng, 60)
    yield 'chain', image_chain(), lambda mem, ia, il: chain_task(mem, 0x10000, 0x200000, xs, ys, ws, pe, ia, il)
    b, pr, s = poa_rand(rng, 30, 8, 2 * pe + 3)
    yield 'poa', image_poa(), lambda mem, ia, il: poa_task(mem, 0x10000, 0x200000, b, pr, s, pe, ia, il)
    refs = [[rng.randrange(4) for _ in range(2 * pe + 3)]] * 2
    qrys = [[rng.randrange(4) for _ in range(20)]] * 2
    yield 'bsw I32', image_bsw('I32'), lambda mem, ia, il: bsw_task(mem, 0x10000, 0x200000, refs, qrys, 5, 1, pe, ia, il, fmt='I32')
