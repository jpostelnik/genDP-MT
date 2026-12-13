"""L1 bank contention and cross-context interference models for spec Sections 8.3 and 12.

Part 1: all-hit cycle model of the Policy Evaluation row phase. 16 PEs read private streams through
4 group ports and N_BANK line-interleaved banks. Ideal time is S_P * (D + 5).
Part 2: trace-driven LRU check of what a streaming Nussinov task does to the Policy Evaluation
working set, with and without per-context fill masks.
"""
N_PE, GROUP = 16, 4


def bank_of(line, nb, hashed):
    if hashed:
        x, b = line, 0
        while x:
            b ^= x % nb
            x //= nb
        return b
    return line % nb


def row_phase(S_P, D, depth, lat, nb, hashed, stagger):
    words = S_P * (D + 1)
    stride = -(-words * 4 // 64) * 64
    base = [p * (stride + (64 if stagger else 0)) for p in range(N_PE)]
    beats = -(-words // 4)
    issued = [0] * N_PE          # beats requested
    arrived = [[] for _ in range(N_PE)]
    avail = [0] * N_PE           # words landed
    consumed = [0] * N_PE
    gap = [0] * N_PE             # cycles left in row tail
    rr_g = [0] * (N_PE // GROUP)
    rr_b = [0] * nb
    t = 0
    pipe = []
    while min(consumed) < words:
        t += 1
        for it in [x for x in pipe if x[0] <= t]:
            avail[it[1]] += 4
        pipe = [x for x in pipe if x[0] > t]
        reqs = {}
        for g in range(N_PE // GROUP):
            for k in range(GROUP):
                p = g * GROUP + (rr_g[g] + k) % GROUP
                room = depth - (avail[p] - consumed[p]) - 4 * sum(1 for x in pipe if x[1] == p)
                if issued[p] < beats and room >= 4:
                    line = (base[p] + 16 * issued[p]) // 64
                    reqs.setdefault(bank_of(line, nb, hashed), []).append((g, p))
                    break
        for b, lst in reqs.items():
            lst.sort(key=lambda gp: (gp[0] - rr_b[b]) % (N_PE // GROUP))
            g, p = lst[0]
            rr_b[b] = (g + 1) % (N_PE // GROUP)
            rr_g[g] = (p % GROUP + 1) % GROUP
            issued[p] += 1
            pipe.append((t + lat, p))
        for p in range(N_PE):
            if gap[p] > 0:
                gap[p] -= 1
            elif consumed[p] < words and avail[p] > consumed[p]:
                consumed[p] += 1
                if consumed[p] % (D + 1) == 0:
                    gap[p] = 4
    return t


print('--- Policy row phase, all hits, S_P = 64 (1024 states) ---')
print(f"{'D':>2} {'SQ_DEPTH':>8} {'banks':>5} {'hash':>5} {'stagger':>7} {'cycles':>7} {'vs ideal':>8}")
for D in (4, 8):
    ideal = 64 * (D + 5)
    for depth, nb, hashed, stagger in [(8, 4, False, False), (16, 4, False, False), (8, 4, False, True),
                                       (16, 4, False, True), (8, 4, True, False), (16, 4, True, False),
                                       (16, 8, True, False)]:
        c = row_phase(64, D, depth, 6, nb, hashed, stagger)
        print(f'{D:2d} {depth:8d} {nb:5d} {str(hashed):>5} {str(stagger):>7} {c:7d} {c / ideal:8.2f}')


class Cache:
    """Real way-indexed LRU. A context may hit in any way but fills only ways in its mask."""

    def __init__(s, sets=1024, ways=4):
        s.sets, s.ways = sets, ways
        s.tag = [[None] * ways for _ in range(sets)]
        s.age = [[0] * ways for _ in range(sets)]
        s.t = 0

    def access(s, line, mask):
        i = line % s.sets
        s.t += 1
        for w in range(s.ways):
            if s.tag[i][w] == line:
                s.age[i][w] = s.t
                return True
        v = min((w for w in range(s.ways) if mask >> w & 1), key=lambda w: s.age[i][w])
        s.tag[i][v], s.age[i][v] = line, s.t
        return False


def col_base(j):
    h = j // 2
    return h * (h + 1) if j % 2 == 0 else (h + 1) * (h + 1)


def nuss_lines(n, P):
    R = 2 * P
    npad = -(-n // R) * R
    base = 1 << 22
    for b in range(npad // R - 1, -1, -1):
        ib = b * R + R - 1
        for j in range(b * R, n):
            if j > ib:
                A = j // 2 - (ib + 1) // 2 + 1
                lo = col_base(j)
                for l in range(lo // 16, (lo + A - 1) // 16 + 1):
                    yield base + l


def policy_lines(S, D):
    for l in range(S * (D + 1) * 4 // 64 + S * 2 // 64):
        yield l


print('--- Steady-state hit rates sharing L1 with streaming Nussinov, n = 510 (first sweep excluded) ---')
print(f"{'fill masks':>22} {'Nussinov lines per sweep':>25} {'policy hit':>11} {'nussinov hit':>13}")
for label, mp, mn in [('shared', 0xF, 0xF), ('policy 2, nussinov 2', 0x3, 0xC), ('policy 1, nussinov 3', 0x1, 0xE)]:
    for slice_lines in (1000, 8000, 30000):
        c = Cache()
        g = nuss_lines(510, 16)
        ph = pa = nh = na = 0
        for sweep in range(31):
            for l in policy_lines(1024, 8):
                h = c.access(l, mp)
                if sweep:
                    ph, pa = ph + h, pa + 1
            for _ in range(slice_lines):
                l = next(g, None)
                if l is None:
                    g = nuss_lines(510, 16)
                    l = next(g)
                h = c.access(l, mn)
                if sweep:
                    nh, na = nh + h, na + 1
        print(f'{label:>22} {slice_lines:25d} {ph / pa:11.3f} {nh / na:13.3f}')
