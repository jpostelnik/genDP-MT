#!/usr/bin/env python3
"""GenDP's PairHMM workload on GenDP-MT with a kernel that computes EXACTLY what GenDP's PairHMM computes.

GenDP's PairHMM (reproduced bit-exactly by phmm_gendp_model.py, 0 differences from GenDP's golden output, RUN 0141):
  fixed point, log2, 16 fraction bits; logsum(a, b) = max(a, b) + T[min(16, |a - b| >> 16)] (GenDP's 17-entry table)
  per read row r: mm, mx, my from GenDP's input file; prior = QUAL2PROB[q] if the bases match or either is N, else QUAL2ERR[q]
  cell: m = logsum(prior + m(r-1,h-1) + mm, logsum(prior + x(r-1,h-1) + GM, prior + y(r-1,h-1) + GM))
        x = logsum(m(r-1,h) + mx, x(r-1,h) + XX);  y = logsum(m(r,h-1) + my, y(r,h-1) + XX)
  init: row 0: m = x = 0, y = init(hl); column 0: m = x = y = 0.   result = logsum(m(rl,hl), x(rl,hl))
GenDP's check (scripts/phmm_check_correctness.py) requires the result line to be identical; this script does the same.

GenDP-MT mapping: the design's own PairHMM structure (sw/kernels/pairhmm.py): a read row per PE per pass, the haplotype
streamed {symbol, m, x, y of the row above}, the loop FIFO between passes, I32. GenDP-MT's LOGSUM instruction reads a 16-bit
table entry at index min(|d| >> lshift, 127) with a 4-bit lshift, so lshift = 15 and entry i holds GenDP's entry i >> 1; and GenDP's entries reach 65,536, so every entry is stored minus OFF = 32,769 and every m, x, y is stored minus
OFF; the constants carry the offset back (mm, mx, my, XX + OFF; GM + 2 OFF), so no extra instruction is needed per cell.
usage: python3 phmm_gendp_kernel.py   (env GMT_PES="4 16 64", GMT_K=1024, GMT_JOBS=3, GMT_LAT=200)
"""
import os, sys, struct, re
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import phmm_gendp_model as Mdl
_ROOT = os.environ.get('GMT_ROOT', '/mnt/r/code/570/570_gendb_addition')   # design checkout (default: the evaluated commit)
sys.path.insert(0, f'{_ROOT}/sw'); os.chdir(f'{_ROOT}/sw')
import eval as E, gmt_cases as C, rtl_run
from gmt_asm import build

PES = [int(x) for x in os.environ.get('GMT_PES', '4 16 64').split()]
K = int(os.environ.get('GMT_K', '1024'))
LAT = int(os.environ.get('GMT_LAT', '200'))
OFF = 32769
NEG = -(1 << 28)


def w(v): return v & 0xFFFFFFFF


SRC = f"""
.comp
col: {{I32 FWD}} r16 = COPY(SIN)
    {{I32}} r17 = COPY(SIN) || r9 = CMPEQ(r0,r16,r1,r2)
    {{I32}} r18 = COPY(SIN) || r9 = CMPEQ(r16,r8,r1,r9)
    {{I32}} r19 = COPY(SIN) || r20 = ADD(ADD(r10,r3), r9)
    {{I32}} r21 = ADD(ADD(r11,r4), r9) || r22 = ADD(ADD(r12,r4), r9)
    {{I32}} r23 = ABS(SUB(r21,r22)) || r24 = ADD(r17,r5)
    {{I32}} r21 = ADD(LOGSUM(r23), MAX(r21,r22)) || r25 = ADD(r18,r6)
    {{I32}} r23 = ABS(SUB(r20,r21)) || r29 = ABS(SUB(r24,r25))
    {{I32}} r28 = ADD(LOGSUM(r23), MAX(r20,r21))
    {{I32}} r24 = ADD(LOGSUM(r29), MAX(r24,r25))
    {{I32}} r26 = ADD(r13,r7) || r27 = ADD(r14,r6)
    {{I32}} r30 = ABS(SUB(r26,r27))
    {{I32}} r26 = ADD(LOGSUM(r30), MAX(r26,r27))
    {{I32}} SOUT = COPY(r28) || r10 = COPY(r17)
    {{I32}} SOUT = COPY(r24) || r11 = COPY(r18)
    {{I32}} SOUT = COPY(r26) || r12 = COPY(r19)
    {{I32 END}} r13 = COPY(r28) || r14 = COPY(r26)
fin: {{I32}} r23 = ABS(SUB(r13,r24))
    {{I32}} r15 = ADD(LOGSUM(r23), MAX(r13,r24))
    {{I32 END}} r15 = ADD(r15,r31)
red: {{I32 END}} SOUT = MAX(SIN,r15)

.ctrl
init:
    mv a0, link, fwd
    mv a1, link, fwd
    mv a4, link, fwd
    mv a8, link, fwd
    mv r4, a8
    mv a8, link, fwd
    mv r6, a8
    mv a6, link, fwd
    mv a7, link, fwd
    mv a8, link, fwd
    mv r31, a8
    mv a8, link, fwd
    mv r8, a8
    mv a2, pecsr[0]
    mv a3, pecsr[1]
    add a8, a2, a2
    add a8, a8, a8
    add a8, a8, a8
    add a9, a8, a8
    add a8, a8, a9
    add a0, a0, a8
    add a5, a3, a3
    add a5, a5, a5
    add a5, a5, a5
    add a9, a5, a5
    add a5, a5, a9
    halt
pass:
    li a8, 6
    mv sqcfg[0], a0
    mv sqcfg[1], a8
    mv r0, sq
    mv r1, sq
    mv r2, sq
    mv r3, sq
    mv r5, sq
    mv r7, sq
    mv r10, a6
    mv r11, a6
    mv r12, a6
    mv r13, a6
    mv r14, a6
    li a8, 0
    bne a2, a8, not_top
    mv r12, a7
not_top:
    addi a10, a1, 0
    li a11, 0 || li a12, 0
    li a13, 0 || li a14, 0
    cset col
    cwait
    bne a2, a4, not_last
    li a10, 1
    cset fin
    cwait
    jmp done
not_last:
    li a8, 0
    lui a8, 0xf000
    mv r15, a8
done:
    add a0, a0, a5 || add a2, a2, a3
    halt
reduce:
    li a10, 1
    cset red
    cwait
    halt

.ac
    mv a0, acsr[1]
    mv a1, acsr[3]
    add a2, a0, a0
    add a2, a2, a2
    mv a4, acsr[5]
    pestart init
    li a9, 0 || li a10, 9
    ts
    mv a5, acsr[2]
    mv head, a5
    mv head, a0
    mv a5, acsr[4]
    mv head, a5
    mv a5, mem[a4+0]
    mv head, a5
    mv a5, mem[a4+4]
    mv head, a5
    mv a5, mem[a4+8]
    mv head, a5
    mv a5, mem[a4+12]
    mv head, a5
    addi a4, a4, 16
    mv a5, mem[a4+0]
    mv head, a5
    mv a5, mem[a4+4]
    mv head, a5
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
    bne a5, a1, not_last_ac
    li a9, 0 || addi a10, a2, 0
    ts
not_last_ac:
    pewait
    addi a3, a3, 1
    blt a3, a1, pass_lp
    sync
    li a4, 0
    mv acsr[8], a4
    pestart reduce
    li a5, 0
    lui a5, 0xf000
    li a9, 0 || li a10, 0
    mv head, a5
    mv a6, tail
    pewait
    mv acsr[9], a6
    li a5, 0
    mv acsr[11], a5
    halt
"""


def lut():
    t = [0] * 256
    for i in range(128):
        t[128 + i] = (Mdl.LS[min(i >> 1, 16)] - OFF) & 0xFFFF     # index |d| >> 15; GenDP's index is |d| >> 16 = i >> 1
    return t


IMG = build(2, SRC, lut(), sat=1, lshift=15)          # the shift field is 4 bits (rtl/gmt_pkg.sv: lshift[3:0]), so 15, not 16


def read_records(k):
    return Mdl.records('/mnt/r/code/570/GenDP/gendp-datasets/phmm_large_app_100000_cut.txt', k)


RECS = read_records(K)
GOLD = [int(l) for _, l in zip(range(K), open('/mnt/r/code/570/GenDP/gendp-datasets/phmm_large_output_100000.txt'))]


def task(mem, base, size, rec, n_pe):
    rl, hl, rows, hap = rec
    init = Mdl.init_of(hl)
    lay = C.Layout(mem, base)
    st = []
    for h in range(hl):
        st += [hap[h], w(-OFF), w(-OFF), w(init - OFF)]
    sa = lay.put(b''.join(struct.pack('<I', v) for v in st))
    passes = -(-rl // n_pe)
    rr = []
    for i in range(passes * n_pe):
        if i < rl:
            mm, mx, my, rb, q = rows[i]
            pm, pe = Mdl.Q2P[q], Mdl.Q2E[q]
            if rb == 4: pe = pm                       # GenDP: a read N matches everything
            rr += [rb, w(pm), w(pe), w(mm + OFF), w(mx + OFF), w(my + OFF)]
        else:
            rr += [0, 0, 0, 0, 0, 0]
    ra = lay.put(b''.join(struct.pack('<I', v) for v in rr))
    pb = lay.put(b''.join(struct.pack('<I', v) for v in
                          [w(Mdl.GM + 2 * OFF), w(Mdl.XX + OFF), w(-OFF), w(init - OFF), w(2 * OFF), 4]))
    desc = lay.alloc(64); status = lay.alloc(32)
    C.descriptor(mem, desc, 2, 0x1000, len(IMG), base, size, [sa, hl, ra, passes, rl - 1, pb], status)
    return desc, status


def s32(x): return x - (1 << 32) if x & 0x80000000 else x


def one(job):
    pe, k = job
    mem = bytearray(E.MEMSZ); mem[0x1000:0x1000 + len(IMG)] = IMG
    desc, status = task(mem, 0x100000, 0x600000, RECS[k], pe)
    sc = [f'lat {LAT} {LAT} 0 1', 'csr 8 1', f'csr 18 {desc:x}', 'run 40000000']
    rc, out, res = rtl_run.run(mem, pe, sc, [(status, 32)], timeout=600)
    st = struct.unpack('<8I', res[status])
    bad = [f'rc={rc} status={st[0]}'] if rc != 0 or st[0] not in (0, 1) else \
          ([] if s32(st[1]) == GOLD[k] else [f'pair {k}: result {s32(st[1])}, golden {GOLD[k]}'])
    return pe, k, st[4], RECS[k][0] * RECS[k][1], bad


if __name__ == '__main__':
    for pe in PES:
        rtl_run.simbin(pe)
    jobs = [(pe, k) for pe in PES for k in range(K)]
    with Pool(int(os.environ.get('GMT_JOBS', '3'))) as p:
        res = p.map(one, jobs, chunksize=4)
    nbad = sum(1 for r in res if r[4])
    gl = re.findall(r'cells (\d+) cycle (\d+)', open('/mnt/r/code/570/eval/gendp_baseline/phmm_100000_sim_result.txt').read())[:K]
    gcells, gcyc = sum(int(a) for a, _ in gl), sum(int(b) for _, b in gl)
    print(f"First {K} pairs of GenDP PairHMM data, GenDP-MT running a kernel that computes GenDP's PairHMM (result checked against "
          f"GenDP's golden output, exact match, as GenDP's own check does). L2 latency {LAT}. Pairs with a wrong result or failure: {nbad}")
    for r in res:
        if r[4]: print('  BAD', r[:4], r[4][:2])
    print('\n| design | PEs | pairs | cells | cycles (one array, pairs in sequence) | cells/cycle/PE | cycles/pair |')
    print('|---|---|---|---|---|---|---|')
    print(f'| GenDP (its simulator) | 4 (one array) | {K} | {gcells} | {gcyc} | {gcells / gcyc / 4:.3f} | {gcyc / K:.0f} |')
    for pe in PES:
        rr = [r for r in res if r[0] == pe]
        cyc = sum(r[2] for r in rr); cells = sum(r[3] for r in rr)
        print(f"| GenDP-MT (RTL, GenDP's PairHMM) | {pe} | {K} | {cells} | {cyc} | {cells / cyc / pe:.3f} | {cyc / K:.0f} |")
    print(f'\nWhole chip, same {K} pairs: GenDP = 16 arrays in parallel -> ~{gcyc / 16:.0f} cycles; '
          f'GenDP-MT 64 PEs = one array -> {sum(r[2] for r in res if r[0] == 64) if 64 in PES else "n/a"} cycles.')
