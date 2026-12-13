#!/usr/bin/env python3
"""GenDP's Chain workload on GenDP-MT with a kernel that computes EXACTLY what GenDP's Chain computes.

GenDP's Chain (kernel/chain, chain_dp_accelerator, setting -s 4, which GenDP's simulator reproduces): for each anchor i,
  score[i] = max(q_span[i], max over j in [i-64, i-1] of  alpha - gap + score[j]),  skipped when
  dr == 0 or dq <= 0 or dq > max_dist_y or dd > bw,
  dr = (int32)x_i - (int32)x_j, dq = (int32)y_i - (int32)y_j, dd = |dr - dq|, q_span = (y >> 32) & 0xff,
  alpha = min(min(dr, dq), q_span),
  gap = ((dd * c16) >> 16) + (floor(log2 dd) >> 1),  c16 = (int32)(0.01 * avg_qspan * 65536)   (GenDP's Fixed<16,16>)
Output: score[i] for every anchor; GenDP's check (scripts/chain_check_correctness.py) compares every score line.

GenDP-MT mapping: the design's own Chain program (sw/kernels/chain.py, push form: a finished anchor updates the anchors after
it, score and predecessor index in one word, S = (f << 8) + index mod 256) with three changes so it computes GenDP's Chain:
  1. look-back fixed at 64 anchors (GenDP) instead of 4 x N_PE: each PE holds C = 64 / N_PE anchors (ARG6 = C);
  2. the linear gap term is GenDP's 16.16 fixed point, truncated: MUL with qshift 0, then RSH16 (the design's version rounds
     at 8 fraction bits);
  3. GenDP's skip rules: dr == 0 or dq <= 0 or dq > max_dist_y or dd > bw (the design's version skips min(dr, dq) <= 0 or
     max(dr, dq) > max distance).
usage: python3 chain_gendp_kernel.py   (env GMT_PES="4 16 64", GMT_N=20, GMT_CHAIN_TAG, GMT_JOBS, GMT_LAT=200, GMT_ROOT, GMT_CTX)
"""
import os, sys, struct
from multiprocessing import Pool
_ROOT = os.environ.get('GMT_ROOT', '/mnt/r/code/570/wt_batched')
sys.path.insert(0, f'{_ROOT}/sw'); os.chdir(f'{_ROOT}/sw')
import gmt_cases as C, rtl_run
from gmt_asm import build
from kernels import chain as chk

PES = [int(x) for x in os.environ.get('GMT_PES', '4 16 64').split()]
NREADS = int(os.environ.get('GMT_N', '20'))
LAT = int(os.environ.get('GMT_LAT', '200'))
LOOKBACK = 64
D = '/mnt/r/code/570/GenDP/gendp-datasets'
TAG = os.environ.get('GMT_CHAIN_TAG', f'first{NREADS}x500')   # the input cut: first N reads, first 500 anchors of each
INPUT, GOLDEN = f'{D}/c_elegans_40x.{TAG}.in', f'{D}/chain_output_{TAG}.txt'
GSIM = f'/mnt/r/code/570/GenDP/gendp/chain_sim_results/chain_sim_result_{TAG}.txt'


def _mul_by_c(reg, tag):
    """reg *= C (a power of two, in a15) by doubling; a6 is scratch."""
    return f"""    li a6, 1
    bge a6, a15, {tag}x
{tag}:
    add {reg}, {reg}, {reg}
    add a6, a6, a6
    blt a6, a15, {tag}
{tag}x:
"""


def source():
    s = chk.source()
    def rep(a, b):
        nonlocal s
        assert s.count(a) == 1, a
        s = s.replace(a, b)
    a = s.index('upd:'); b = s.index('{I32 END} SP1 = COPY(r21)')
    s = s[:a] + """upd: {I32} r10 = SUB(SP0,r1)
    {I32} r11 = SUB(SP0,r2)
    {I32} r12 = COPY(SP0)
    {I32} r13 = COPY(SP0) || r14 = ABS(SUB(r10,r11))
    {I32} r15 = MIN(r10,r11)
    {I32} r17 = MIN(r15,r12) || r18 = MUL(r14,r6)
    {I32} r19 = LOG2(r14) || r20 = ADD(r3,r17)
    {I32} r18 = RSH16(r18)
    {I32} r18 = ADD(r18,r19)
    {I32} r20 = SUB(r20,r18)
    {I32} r21 = ADD(MUL(r20,r9), r4)
    {I32} r21 = MAX(r21,r13)
    {I32} r21 = CMPGT(r11,ZERO,r21,r13)
    {I32} r21 = CMPEQ(r10,ZERO,r13,r21)
    {I32} r21 = CMPGT(r11,r7,r13,r21)
    {I32} r21 = CMPGT(r14,r8,r13,r21)
    """ + s[b:]
    # PE init: read C, S scale 256 (qshift 0), slots per PE = C, N = 64
    rep("""    mv r8, a5
    li a5, 0
    lui a5, 1
    mv r9, a5
    mv a1, pecsr[0]
    add a1, a1, a1
    add a1, a1, a1
    addi a2, a1, 4
    mv a3, pecsr[1]
    add a5, a3, a3
    add a3, a5, a5
""", """    mv r8, a5
    mv a15, link, fwd
    li a5, 256
    mv r9, a5
    mv a1, pecsr[0]
""" + _mul_by_c('a1', 'mc1') + f"""    add a2, a1, a15
    li a3, {LOOKBACK}
""")
    rep("""    sub a5, a5, a6
    addi a5, a5, -1
    add a5, a5, a5
    add a5, a5, a5
    add a5, a5, a5
    add a5, a5, a5
    li a6, 0
    rep 16
""", """    sub a5, a5, a6
    addi a5, a5, -1
    add a5, a5, a5
    add a5, a5, a5
""" + _mul_by_c('a5', 'mc2') + """    li a8, 4
""" + _mul_by_c('a8', 'mc3') + """    li a6, 0
    rep a8
""")
    rep("    li a10, 4 || li a11, 0\n", "    addi a10, a15, 0\n    li a11, 0\n")
    # AC: N = 64, and pass C to the PEs
    rep("""    mv a1, acsr[7]
    add a1, a1, a1
    add a1, a1, a1
""", f"""    li a1, {LOOKBACK}
""")
    rep("    li a9, 0 || li a10, 4\n", "    li a9, 0 || li a10, 5\n")
    rep("""    mv a5, acsr[4]
    mv head, a5
""", """    mv a5, acsr[4]
    mv head, a5
    mv a5, acsr[6]
    mv head, a5
""")
    return s


IMG = build(4, source(), chk.lut(), sat=1, qshift=0)


def f32(v): return struct.unpack('<f', struct.pack('<f', v))[0]
def s32(v): v &= 0xFFFFFFFF; return v - (1 << 32) if v & 0x80000000 else v


def read_records(path, k):
    recs, f = [], open(path)
    for _ in range(k):
        h = f.readline().split()
        n, avg, mdx, mdy, bw, nseg = int(h[0]), float(h[1]), int(h[2]), int(h[3]), int(h[4]), int(h[5])
        xs, ys, ws = [], [], []
        for _ in range(n):
            x, y = (int(t) for t in f.readline().split())
            xs.append(s32(x)); ys.append(s32(y)); ws.append((y >> 32) & 0xff)
        assert f.readline().strip() == 'EOR'
        recs.append(dict(n=n, xs=xs, ys=ys, ws=ws, c16=int(0.01 * f32(avg) * 65536), mdy=mdy, bw=bw))
    return recs


RECS = read_records(INPUT, NREADS)
_g = [int(l) for l in open(GOLDEN)]
GOLD, _o = [], 0
for r in RECS:
    GOLD.append(_g[_o:_o + r['n']]); _o += r['n']
assert _o == len(_g), 'golden output length does not match the input'


def task(mem, base, size, r, n_pe):
    assert LOOKBACK % n_pe == 0
    lay = C.Layout(mem, base)
    rec = []
    for k in range(r['n']):
        rec += [r['xs'][k], r['ys'][k], r['ws'][k], (r['ws'][k] << 8) + (k & 255)]
    rec += [0, 0, 0, 0] * (LOOKBACK + 1)
    ra = lay.put(b''.join(struct.pack('<I', v & 0xFFFFFFFF) for v in rec))
    out = lay.alloc(4 * r['n'] + 64)
    desc = lay.alloc(64); status = lay.alloc(32)
    C.descriptor(mem, desc, 4, 0x1000, len(IMG), base, size,
                 [ra, r['n'], r['c16'], r['mdy'], r['bw'], out, LOOKBACK // n_pe], status)
    return desc, status, out


def check(mem, st, k, out):
    r = RECS[k]
    got = [s32(v) >> 8 for v in struct.unpack_from(f'<{r["n"]}I', mem, out)]
    if got != GOLD[k]:
        i = next(i for i, (a, b) in enumerate(zip(got, GOLD[k])) if a != b)
        return [f'read {k} anchor {i}: {got[i]}, golden {GOLD[k][i]} ({sum(a != b for a, b in zip(got, GOLD[k]))} differ)']
    return []


def cells(k): return RECS[k]['n'] * LOOKBACK      # GenDP's count (its simulator prints n * 64 per read)


def gendp_cycles():
    v = [int(l.split()[-1]) for l in open(GSIM) if l.startswith('cycle')]
    assert len(v) == NREADS
    return v


def one(job):
    pe, k = job
    mem = bytearray(1 << 24); mem[0x1000:0x1000 + len(IMG)] = IMG
    desc, status, out = task(mem, 0x100000, (1 << 24) - 0x100000, RECS[k], pe)
    sc = [f'lat {LAT} {LAT} 0 1', 'csr 8 1', f'csr 18 {desc:x}', 'run 400000000']
    rc, o, res = rtl_run.run(mem, pe, sc, [(0, 1 << 24)], timeout=7200)
    m = res[0]
    st = struct.unpack_from('<8I', m, status)
    bad = [f'rc={rc} status={st[0]} {o[-200:]}'] if rc != 0 or st[0] not in (0, 1) else check(m, st, k, out)
    return pe, k, st[4] | st[5] << 32, cells(k), bad


if __name__ == '__main__':
    ctx = int(os.environ.get('GMT_CTX', '1'))
    for pe in PES:
        rtl_run.simbin(pe, ctx)
    jobs = sorted([(pe, k) for pe in PES for k in range(NREADS)], key=lambda j: -RECS[j[1]]['n'])
    with Pool(int(os.environ.get('GMT_JOBS', '24'))) as p:
        res = p.map(one, jobs, chunksize=1)
    nbad = sum(1 for r in res if r[4])
    g = gendp_cycles(); gc = sum(g); gcells = sum(cells(k) for k in range(NREADS))
    print(f"First {NREADS} reads of GenDP's Chain data ({sum(r['n'] for r in RECS)} anchors), GenDP-MT ({_ROOT}, {ctx} context) "
          f"running a kernel that computes GenDP's Chain; every anchor's score checked against GenDP's golden output. "
          f"L2 latency {LAT}. Reads with a wrong result or failure: {nbad}")
    for r in res:
        if r[4]: print('  BAD', r[:4], r[4][:2])
    print('\n| design | PEs | reads | cells | cycles (one array, reads in sequence) | cells/cycle/PE | cycles/anchor |')
    print('|---|---|---|---|---|---|---|')
    na = sum(r['n'] for r in RECS)
    print(f'| GenDP (its simulator) | 64 (one array) | {NREADS} | {gcells} | {gc} | {gcells / gc / 64:.3f} | {gc / na:.1f} |')
    for pe in PES:
        cyc = sum(r[2] for r in res if r[0] == pe)
        print(f"| GenDP-MT (RTL, GenDP's Chain) | {pe} | {NREADS} | {gcells} | {cyc} | {gcells / cyc / pe:.3f} | {cyc / na:.1f} |")
    print(f'\nGenDP runs Chain on its whole 64-PE array, one read at a time, so its chip time is {gc} cycles.')
