"""Golden models (spec 13.4): all six kernels, each independent of its program mapping."""
import math
import struct
import numpy as np

f16 = np.float16
PAIRS = {('A', 'U'), ('U', 'A'), ('G', 'C'), ('C', 'G'), ('G', 'U'), ('U', 'G')}
SYM = {'A': 0, 'C': 1, 'G': 2, 'T': 3, 'U': 3}


def nussinov(x, L, score=None):
    """Full table, bifurcation form of spec 2.2. score(a, b) defaults to 1 on PAIRS."""
    n = len(x)
    s = score or (lambda a, b: 1 if (a, b) in PAIRS else 0)
    N = [[0] * (n + 2) for _ in range(n + 2)]
    for d in range(1, n):
        for i in range(n - d):
            j = i + d
            inner = N[i + 1][j - 1] if i + 1 <= j - 1 else 0
            best = inner + (s(x[i], x[j]) if j - i > L else 0)
            for k in range(i, j):
                best = max(best, N[i][k] + N[k + 1][j])
            N[i][j] = best
    return N


def col_base(j):
    h = j // 2
    return h * (h + 1) if j % 2 == 0 else (h + 1) * (h + 1)


def h2f(b):
    return np.frombuffer(struct.pack('<H', b & 0xFFFF), dtype=f16)[0]


def f2h(v):
    return struct.unpack('<H', f16(v).tobytes())[0]


def sat(v, bits):
    lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    return max(lo, min(hi, v))


def s32(x):
    x &= 0xFFFFFFFF
    return x - (1 << 32) if x & 0x80000000 else x


def s16(x):
    x &= 0xFFFF
    return x - 65536 if x & 0x8000 else x


def mulq(a, b, q, bits):
    p = a * b
    if q > 0:
        p = (p + (1 << (q - 1))) >> q
    return sat(p, bits)


def gridworld(W, gamma):
    S = W * W
    idx = np.zeros((S, 4), np.int64)
    w = np.zeros((S, 4))
    R = np.zeros(S)
    term = {0, S - 1}
    for s in range(S):
        if s in term:
            continue
        r, c = divmod(s, W)
        for a, (dr, dc) in enumerate([(-1, 0), (1, 0), (0, 1), (0, -1)]):
            rr, cc = r + dr, c + dc
            if not (0 <= rr < W and 0 <= cc < W):
                rr, cc = r, c
            idx[s, a] = rr * W + cc
            w[s, a] = 0.25 * gamma
        R[s] = -1
    return idx, w, R


def policy_f16(idx, w, R, theta_bits, kmax):
    """Normative order: acc = R(s), then products in entry order, two-array form."""
    S, D = idx.shape
    wb = np.array(w, dtype=f16)
    Rb = np.array(R, dtype=f16)
    V = np.zeros(S, dtype=f16)
    k = 0
    with np.errstate(all='ignore'):
        while True:
            Vn = Rb.copy()
            for d in range(D):
                Vn = (Vn + (wb[:, d] * V[idx[:, d]]).astype(f16)).astype(f16)
            dl = np.abs((Vn - V).astype(f16))
            delta = np.nanmax(dl) if S else f16(0)
            V = Vn
            k += 1
            db = f2h(delta)
            if db < theta_bits or k == kmax:
                return V, k, db


def policy_fix(idx, wq, Rq, theta, kmax, bits):
    """Fixed point: wq Q1.15, Rq and V in the element format, QSHIFT = 15, SAT = 1."""
    S, D = idx.shape
    V = [0] * S
    k = 0
    while True:
        Vn = []
        delta = 0
        for s in range(S):
            acc = int(Rq[s])
            for d in range(D):
                acc = sat(acc + mulq(int(wq[s, d]), V[int(idx[s, d])], 15, bits), bits)
            Vn.append(acc)
            delta = max(delta, sat(abs(sat(acc - V[s], bits)), bits))
        V = Vn
        k += 1
        if delta < theta or k == kmax:
            return V, k, delta


def bsw(ref, qry, go, ge, match=2, mismatch=-3, bits=16):
    """Affine-gap Smith-Waterman best score, same recurrences as spec 11.1, saturating at the element width."""
    NEG = -30000
    m = len(qry)
    Hup = [0] * (m + 1)
    Fup = [NEG] * (m + 1)
    best = 0
    for i, r in enumerate(ref):
        Hl, E, Hd = 0, NEG, 0
        Hn_row = [0] * (m + 1)
        Fn_row = [NEG] * (m + 1)
        for j in range(1, m + 1):
            s = match if r == qry[j - 1] and r < 4 else mismatch
            E = max(sat(Hl - go, bits), sat(E - ge, bits))
            F = max(sat(Hup[j] - go, bits), sat(Fup[j] - ge, bits))
            H = max(max(sat(Hd + s, bits), E), max(F, 0))
            Hd = Hup[j]
            Hl = H
            Hn_row[j] = H
            Fn_row[j] = F
            best = max(best, H)
        Hup, Fup = Hn_row, Fn_row
    return best


# ---- PairHMM (spec 11.2): forward algorithm in fixed-point log2, values in units of 1/256
PH_F = 8
PH_LSHIFT = 4
PH_NEG = -(1 << 24)


def ph_lut():
    """LUT image: quality tables in the MATCH region, log2(1 + 2^-d) in the LOGSUM region."""
    t = [0] * 256
    for q in range(1, 32):
        e = 10 ** (-q / 10)
        t[q] = int(round(math.log2(1 - e) * (1 << PH_F))) & 0xFFFF
        t[32 + q] = int(round(math.log2(e / 3) * (1 << PH_F))) & 0xFFFF
    for k in range(128):
        d = (k * (1 << PH_LSHIFT) + (1 << (PH_LSHIFT - 1))) / (1 << PH_F)
        t[128 + k] = int(round(math.log2(1 + 2.0 ** -d) * (1 << PH_F)))
    return t


def ph_ls(a, b, lut):
    """log2(2^a + 2^b), through the table: spec 11.2."""
    d = sat(abs(sat(a - b, 32)), 32)
    return sat(lut[128 + min(d >> PH_LSHIFT, 127)] + max(a, b), 32)


def pairhmm(x, q, y, tmm, tgm, tmo, tgx, prune, d0):
    """Log-likelihood of read x with qualities q given haplotype y. A cell below prune becomes PH_NEG,
    which is the pruned scan of spec 11.2: the host recomputes a task whose result it does not trust."""
    lut = [s16(v) if i < 128 else v for i, v in enumerate(ph_lut())]
    n, m = len(x), len(y)
    NEG = PH_NEG
    pM, pI, pD = [NEG] * m, [NEG] * m, [d0] * m       # the row above
    acc = NEG
    for i in range(n):
        Md, Id, Dd = NEG, NEG, d0 if i == 0 else NEG  # column -1 of the row above
        Ml, Dl = NEG, NEG
        cM, cI, cD = [0] * m, [0] * m, [0] * m
        pm, px = lut[q[i]], lut[32 + q[i]]
        for j in range(m):
            prior = pm if x[i] == y[j] else px
            a, b, c = sat(Md + tmm, 32), sat(Id + tgm, 32), sat(Dd + tgm, 32)
            s2 = ph_ls(ph_ls(a, b, lut), c, lut)
            Mn = sat(s2 + prior, 32)
            In = ph_ls(sat(pM[j] + tmo, 32), sat(pI[j] + tgx, 32), lut)
            Dn = ph_ls(sat(Ml + tmo, 32), sat(Dl + tgx, 32), lut)
            Mn = Mn if Mn > prune else NEG
            In = In if In > prune else NEG
            Dn = Dn if Dn > prune else NEG
            Md, Id, Dd = pM[j], pI[j], pD[j]
            Ml, Dl = Mn, Dn
            cM[j], cI[j], cD[j] = Mn, In, Dn
        pM, pI, pD = cM, cI, cD
    for j in range(m):
        acc = ph_ls(acc, pM[j], lut)
        acc = ph_ls(acc, pI[j], lut)
    return acc


def pairhmm_float(x, q, y, tmm, tgm, tmo, tgx, d0):
    """The same model in double precision, to check the fixed-point result. Log2 arguments in 1/256."""
    t = lambda v: 2.0 ** (v / (1 << PH_F))
    n, m = len(x), len(y)
    pM, pI, pD = [0.0] * m, [0.0] * m, [t(d0)] * m
    for i in range(n):
        Md, Id, Dd = 0.0, 0.0, t(d0) if i == 0 else 0.0
        Ml, Dl = 0.0, 0.0
        e = 10 ** (-q[i] / 10)
        cM, cI, cD = [0.0] * m, [0.0] * m, [0.0] * m
        for j in range(m):
            pr = 1 - e if x[i] == y[j] else e / 3
            cM[j] = pr * (Md * t(tmm) + (Id + Dd) * t(tgm))
            cI[j] = pM[j] * t(tmo) + pI[j] * t(tgx)
            cD[j] = Ml * t(tmo) + Dl * t(tgx)
            Md, Id, Dd = pM[j], pI[j], pD[j]
            Ml, Dl = cM[j], cD[j]
        pM, pI, pD = cM, cI, cD
    return math.log2(sum(pM) + sum(pI))


# ---- Chain (spec 11.4): minimap2 chaining in pull form, with the predecessor in the low byte
def chain_gap(l, c, q=8):
    """Integer gap cost: 0.01 * average seed length * l, plus half of floor(log2 l)."""
    lg = (l.bit_length() - 1) >> 1 if l else 0
    return ((l * c + (1 << (q - 1))) >> q) + lg


def chain(xs, ys, ws, N, maxd, bw, c):
    """Returns S[k] = (f(k) << 8) + (index of the best predecessor, modulo 256). No predecessor: k mod 256."""
    n = len(xs)
    S = [0] * n
    for k in range(n):
        best = (ws[k] << 8) + (k & 255)
        for i in range(max(0, k - N), k):
            dx, dy = xs[k] - xs[i], ys[k] - ys[i]
            mn, mx, l = min(dx, dy), max(dx, dy), abs(dx - dy)
            if mn <= 0 or mx > maxd or l > bw:
                continue
            cand = (S[i] >> 8) + min(mn, ws[k]) - chain_gap(l, c)
            best = max(best, (cand << 8) + (i & 255))
        S[k] = best
    return S


# ---- POA (spec 11.3): local affine alignment of a sequence to a DAG in topological order
POA_NEG = -(1 << 24)


def poa(base, preds, seq, go, ge, score):
    """Returns H[j][v] and the move word per cell: code | diag distance << 8 | E distance << 16.
    Codes: 0 stop, 1 diagonal, 2 E (gap along the graph), 3 F (gap along the sequence)."""
    V, m = len(base), len(seq)
    NEG = POA_NEG
    H = [[0] * V for _ in range(m)]
    E = [[0] * V for _ in range(m)]
    F = [[0] * V for _ in range(m)]
    mv = [[0] * V for _ in range(m)]
    for j in range(m):
        for v in range(V):
            hup = H[j - 1][v] if j else 0
            fup = F[j - 1][v] if j else NEG
            bd, dd, be, de = 0, 0, NEG, 0
            for u in preds[v]:
                hu = H[j - 1][u] if j else 0
                if hu > bd:
                    bd, dd = hu, v - u
                e = max(H[j][u] - go, E[j][u] - ge)
                if e > be:
                    be, de = e, v - u
            mcell = bd + score(seq[j], base[v])
            f = max(hup - go, fup - ge)
            h = max(mcell, be, f, 0)
            code = 1 if h == mcell else 2 if h == be else 3 if h == f else 0
            H[j][v], E[j][v], F[j][v] = h, be, f
            mv[j][v] = (code if h > 0 else 0) + (dd << 8) + (de << 16)
    return H, mv
