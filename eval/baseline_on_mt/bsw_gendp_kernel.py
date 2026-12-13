#!/usr/bin/env python3
"""GenDP's BSW workload on GenDP-MT with a kernel that computes EXACTLY what GenDP's BSW computes.

GenDP's BSW (kernel/bwa-mem/ksw.cpp ksw_extend2_new + accelerator(), the computation its simulator runs and checks):
  rows i = target (input field 2), columns j = query (field 1); band w = qlen (so every cell of a row is computed);
  S = +1 match, -4 mismatch, -1 if either base is N; gap open 6, extend 1 (goe = 7);
  row -1:  H(-1,-1) = h0, H(-1,0) = max(h0 - 7, 0), H(-1,j) = H(-1,j-1) - 1 while H(-1,j-1) > 1, then 0;  E(-1,j) = 0
  col -1:  H(i,-1) = max(h0 - (7 + i), 0)
  cell:    Hd = H(i-1,j-1) > 0 ? H(i-1,j-1) + S : 0
           H  = max(Hd, E(i-1,j), F(i,j-1))           E, F >= 0 (F(i,-1) = 0)
           t  = max(Hd - 7, 0);  E(i,j) = max(E(i-1,j) - 1, t);  F(i,j) = max(F(i,j-1) - 1, t)
  outputs: score = max(h0, every H)                      (GenDP's check compares this, field 0)
           gscore = max over rows of H(i, qlen-1)        (and this, field 4)
GenDP's check (scripts/bsw_check_correctness.py) compares fields 0 and 4 with the golden file; this script does the same.

GenDP-MT mapping (same as the design's own BSW kernel, sw/kernels/bsw.py): one target row per PE per pass, the query
streamed through the chain, the loop FIFO between passes, two pairs per PE (one per 16-bit lane, I16). Stream per column j:
{query symbol, last-column mask, H(i-1,j), E(i-1,j)}; per row (SQ): {target symbol, H(i-1,-1)}. Padding (rows or columns
beyond a pair's length) uses symbol 5, scored -1000, which can never raise the best score nor the last-column score.
Last-column mask: lane bit = 1 only at that pair's j = qlen-1, so gscore uses the right column per lane.
Results: RESULT0 = score (lane per pair), RESULT1 = gscore.

usage: python3 bsw_gendp_kernel.py   (env GMT_PES="4 16 64", GMT_K=2048, GMT_JOBS=3, GMT_LAT=200)
"""
import os, sys, struct, subprocess
from multiprocessing import Pool
_ROOT = os.environ.get('GMT_ROOT', '/mnt/r/code/570/570_gendb_addition')   # design checkout (default: the evaluated commit)
sys.path.insert(0, f'{_ROOT}/sw'); os.chdir(f'{_ROOT}/sw')
import eval as E, gmt_cases as C, rtl_run
from gmt_asm import build

D = '/mnt/r/code/570/GenDP/gendp-datasets'
PES = [int(x) for x in os.environ.get('GMT_PES', '4 16 64').split()]
K = int(os.environ.get('GMT_K', '2048'))
LAT = int(os.environ.get('GMT_LAT', '200'))
GO, GE = 6, 1
GOE = GO + GE
PAD = 5
NEG = 0x8AD08AD0     # -30000 in both lanes
SRC = """
.comp
blk: {I16 FWD} r2 = COPY(SIN) || r3 = COPY(r22)
    {I16 FWD} r14 = COPY(SIN)
    {I16} r22 = COPY(SIN) || r6 = MATCH(r1,r2)
    {I16} r4 = COPY(SIN) || r15 = ADD(r3,r6)
    {I16} r16 = CMPGT(r3,ZERO,r15,ZERO)
    {I16} r5 = MAX(MAX(r16,r4), r7) || r17 = MAX(SUB(r16,r20), ZERO)
    {I16} SOUT = COPY(r5) || r18 = CMPGT(r14,ZERO,r5,r19)
    {I16} SOUT = MAX(SUB(r4,r21), r17) || r7 = MAX(SUB(r7,r21), r17)
    {I16 END} r12 = MAX(r12,r5) || r13 = MAX(r13,r18)
red: {I16 END} SOUT = MAX(SIN,r12)
red2: {I16 END} SOUT = MAX(SIN,r13)

.ctrl
init:
    mv a0, link, fwd
    mv a1, link, fwd
    mv a2, link, fwd
    mv a3, link, fwd
    mv a8, link, fwd
    mv r20, a2
    mv r21, a3
    mv r12, a8
    li a7, 0xffff
    lui a7, 0xffff
    mv r13, a7
    li a7, 0x8ad0
    lui a7, 0x8ad0
    mv r19, a7
    mv a4, pecsr[0]
    mv a5, pecsr[1]
    add a4, a4, a4
    add a4, a4, a4
    add a4, a4, a4
    add a0, a0, a4
    add a5, a5, a5
    add a5, a5, a5
    add a5, a5, a5
    halt
pass:
    li a6, 2
    mv sqcfg[0], a0
    mv sqcfg[1], a6
    mv r1, sq
    mv r22, sq
    add a0, a0, a5
    li a6, 0
    mv r7, a6
    addi a10, a1, 0
    li a11, 0 || li a12, 0
    li a13, 0 || li a14, 0
    cset blk
    cwait
    halt
reduce:
    li a10, 1
    cset red
    cwait
    halt
reduce2:
    li a10, 1
    cset red2
    cwait
    halt

.ac
    mv a0, acsr[1]
    mv a1, acsr[3]
    add a2, a0, a0
    add a2, a2, a2
    pestart init
    li a9, 0 || li a10, 5
    ts
    mv a4, acsr[2]
    mv head, a4
    mv head, a0
    mv a4, acsr[4]
    mv head, a4
    mv a4, acsr[5]
    mv head, a4
    mv a4, acsr[6]
    mv head, a4
    pewait
    sync
    li a3, 0
pass_lp:
    li a4, 0
    li a5, 0
    beq a3, a5, first
    li a4, 1
first:
    addi a5, a3, 1
    beq a5, a1, last
    addi a4, a4, 2
last:
    mv acsr[8], a4
    pestart pass
    li a5, 0
    bne a3, a5, not_first
    mv a6, acsr[0]
    addi a7, a2, 0
    hs
not_first:
    addi a5, a3, 1
    bne a5, a1, not_last
    li a9, 0 || addi a10, a2, 0
    ts
not_last:
    pewait
    addi a3, a3, 1
    blt a3, a1, pass_lp
    sync
    li a4, 0
    mv acsr[8], a4
    pestart reduce
    li a9, 0 || li a10, 0
    li a5, 0
    mv head, a5
    mv a6, tail
    pewait
    mv acsr[9], a6
    sync
    pestart reduce2
    li a9, 0 || li a10, 0
    li a5, 0xffff
    lui a5, 0xffff
    mv head, a5
    mv a6, tail
    pewait
    mv acsr[10], a6
    li a5, 0
    mv acsr[11], a5
    halt
"""


def lut():
    t = [0] * 256
    for a in range(6):
        for b in range(6):
            if a == PAD or b == PAD: s = -1000
            elif a == 4 or b == 4: s = -1
            else: s = 1 if a == b else -4
            t[8 * a + b] = s & 0xFFFF
    return t


IMG = build(1, SRC, lut(), sat=1)
SYM = {'A': 0, 'C': 1, 'G': 2, 'T': 3}


def load_pairs(k):
    out = []
    with open(f'{D}/bsw_147_1m_8bit_input_character.txt') as f:
        for line in f:
            if len(out) == k: break
            q, t, h0 = line.strip().split(',')[:3]
            out.append(([SYM.get(c, 4) for c in q], [SYM.get(c, 4) for c in t], int(h0)))
    gold = [list(map(int, l.split(',')[:6])) for _, l in zip(range(k), open(f'{D}/bsw_147_1m_8bit_output.txt'))]
    return out, gold


PAIRS, GOLD = load_pairs(K)


def row_m1(h0, n):
    """H(-1, j) for j = 0..n-1 (eh[j+1].h in ksw.cpp)."""
    eh = [0] * (n + 1)
    eh[0] = h0
    if n >= 1: eh[1] = h0 - GOE if h0 > GOE else 0
    j = 2
    while j <= n and eh[j - 1] > GE:
        eh[j] = eh[j - 1] - GE; j += 1
    return eh[1:n + 1]


def task(mem, base, size, pa, pb, n_pe):
    """Two GenDP pairs, one per lane."""
    lay = C.Layout(mem, base)
    pp = [pa, pb]
    m = max(len(p[0]) for p in pp)                 # columns = query
    nrow = max(len(p[1]) for p in pp)              # rows = target
    passes = -(-nrow // n_pe); rows = passes * n_pe
    lanes = lambda f: f(0) | f(1) << 16
    rw = []
    for i in range(rows):
        sym = lanes(lambda L: pp[L][1][i] if i < len(pp[L][1]) else PAD)
        hd = lanes(lambda L: (pp[L][2] if i == 0 else max(pp[L][2] - (GOE + GE * (i - 1)), 0)) & 0xFFFF)
        rw += [sym, hd]
    ra = lay.put(b''.join(struct.pack('<I', x) for x in rw))
    hm1 = [row_m1(p[2], m) for p in pp]
    st = []
    for j in range(m):
        st += [lanes(lambda L: pp[L][0][j] if j < len(pp[L][0]) else PAD),
               lanes(lambda L: 1 if j == len(pp[L][0]) - 1 else 0),
               lanes(lambda L: hm1[L][j] if j < len(pp[L][0]) else 0),
               0]
    sa = lay.put(b''.join(struct.pack('<I', x) for x in st))
    desc = lay.alloc(64); status = lay.alloc(32)
    C.descriptor(mem, desc, 1, 0x1000, len(IMG), base, size,
                 [sa, m, ra, passes, GOE * 0x10001, GE * 0x10001, lanes(lambda L: pp[L][2])], status)
    return desc, status


def s16(x): return x - 0x10000 if x & 0x8000 else x


def one(job):
    pe, k = job
    mem = bytearray(E.MEMSZ); mem[0x1000:0x1000 + len(IMG)] = IMG
    desc, status = task(mem, 0x100000, 0x600000, PAIRS[2 * k], PAIRS[2 * k + 1], pe)
    sc = [f'lat {LAT} {LAT} 0 1', 'csr 8 1', f'csr 18 {desc:x}', 'run 40000000']
    rc, out, res = rtl_run.run(mem, pe, sc, [(status, 32)], timeout=600)
    st = struct.unpack('<8I', res[status])
    bad = []
    if rc != 0 or st[0] not in (0, 1):
        bad.append(f'rc={rc} status={st[0]}')
    else:
        for L in (0, 1):
            sc_, gs = s16(st[1] >> 16 * L & 0xFFFF), s16(st[2] >> 16 * L & 0xFFFF)
            g = GOLD[2 * k + L]
            if (sc_, gs) != (g[0], g[4]): bad.append(f'pair {2 * k + L}: score {sc_} gscore {gs}, golden {g[0]} {g[4]}')
    cells = sum(len(p[0]) * len(p[1]) for p in (PAIRS[2 * k], PAIRS[2 * k + 1]))
    return pe, k, st[4], cells, bad


if __name__ == '__main__':
    for pe in PES:
        rtl_run.simbin(pe)
    jobs = [(pe, k) for pe in PES for k in range(K // 2)]
    with Pool(int(os.environ.get('GMT_JOBS', '3'))) as p:
        res = p.map(one, jobs, chunksize=4)
    nbad = sum(1 for r in res if r[4])
    gl = [l for l in open('/mnt/r/code/570/eval/gendp_baseline/bsw_51200_sim_result.txt') if l.startswith('cycle')][:K // 4]
    gcyc = sum(int(l.split()[-1]) - 37 for l in gl)
    kt = subprocess.run(f'cd /mnt/r/code/570/GenDP/gendp/kernel/bwa-mem && ./ksw-test -i {D}/bsw_147_1m_8bit_input_character.txt -o /dev/null -x -n {K}',
                        shell=True, capture_output=True, text=True, env={**os.environ, 'ASAN_OPTIONS': 'max_malloc_fill_size=0:detect_leaks=0'})
    gcells = int([l for l in (kt.stdout + kt.stderr).splitlines() if l.startswith('Update')][0].split()[1])
    print(f'First {K} pairs of GenDP BSW data, GenDP-MT running a kernel that computes GenDP\'s BSW (score and gscore checked against '
          f'GenDP\'s golden file, fields 0 and 4, as GenDP\'s own check does). L2 latency {LAT}. Tasks with a wrong result or failure: {nbad}')
    for r in res:
        if r[4]: print('  BAD', r[:4], r[4][:2])
    print('\n| design | PEs | pairs | cells (no padding) | cycles (one array, tasks in sequence) | cells/cycle/PE | cycles/pair |')
    print('|---|---|---|---|---|---|---|')
    print(f'| GenDP (its simulator) | 4 (one array) | {K} | {gcells} | {gcyc} | {gcells / gcyc / 4:.3f} | {gcyc / K:.0f} |')
    for pe in PES:
        rr = [r for r in res if r[0] == pe]
        cyc = sum(r[2] for r in rr); cells = sum(r[3] for r in rr)
        print(f'| GenDP-MT (RTL, GenDP\'s BSW) | {pe} | {K} | {cells} | {cyc} | {cells / cyc / pe:.3f} | {cyc / K:.0f} |')
    print(f'\nWhole chip, same {K} pairs: GenDP = 16 arrays in parallel -> ~{gcyc / 16:.0f} cycles; '
          f'GenDP-MT 64 PEs = one array -> {sum(r[2] for r in res if r[0] == 64) if 64 in PES else "n/a"} cycles.')
