#!/usr/bin/env python3
"""GenDP's POA workload on GenDP-MT with a kernel that computes EXACTLY what GenDP's POA computes.

GenDP's POA cell (reproduced exactly by poa_gendp_model.py: every golden move and best score/position of the checked
tasks match): gap state per cell (0 = match, 1..16 = gap length, 17 = start border), gap open 12 / extend 6, predecessor
argmax with strict ">" in GenDP's list order, local alignment (diagonal starts at 0), traceback move (x, y) per cell, best
cell = first maximum in row-by-row order. GenDP's check (scripts/poa_check_correctness.py) compares every cell's move with
the golden file; this script compares every move AND the best score and its (x, y) position.

GenDP-MT mapping: the design's own POA structure (sw/kernels/poa.py): a sequence position (row) per PE, graph nodes streamed
{base, H, gap} from the row above, the loop FIFO between passes, each cell's {H - gap penalty, gap, H above} kept in a
scratchpad ring so later nodes can reach their predecessors, the control engine walking each node's predecessor list, the
move word (y << 16 | x) written out per cell. The column -1 border (H 0, gap 17) is the ring slot just before column 0.
GenDP never runs a record with an edge longer than 127 nodes on the accelerator (align_lpo_po2.cpp, MAX_LONG_DEPENDENCY):
such records are not in its simulator input, so the 128-cell ring always reaches every predecessor.
Records: GenDP's simulator inputs gendp-datasets/poa/input/input_N, minus each task's last record (GenDP's simulator skips
it, poa.cpp:285). GenDP cycles: eval/gendp_baseline/poa_sim_results/sim_result_N.txt.
usage: python3 poa_gendp_kernel.py   (env GMT_PES="4 16 64", GMT_TASKS="1 2 3 4", GMT_JOBS=3, GMT_LAT=200)
"""
import os, sys, re, struct
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import poa_gendp_model as Mdl
_ROOT = os.environ.get('GMT_ROOT', '/mnt/r/code/570/570_gendb_addition')   # design checkout (default: the evaluated commit)
sys.path.insert(0, f'{_ROOT}/sw'); os.chdir(f'{_ROOT}/sw')
import eval as E, gmt_cases as C, rtl_run
from gmt_asm import build

PES = [int(x) for x in os.environ.get('GMT_PES', '4 16 64').split()]
TASKS = [int(x) for x in os.environ.get('GMT_TASKS', '1 2 3 4').split()]
LAT = int(os.environ.get('GMT_LAT', '200'))
MIN = -999999
LO, HI = MIN & 0xFFFF, (MIN >> 16) & 0xFFFF
PAD = 5                                     # sequence symbol for padding rows: scores -1000 against everything

SRC = f"""
.comp
cell: {{I32 FWD}} r4 = COPY(SIN)
    {{I32}} r5 = COPY(SIN) || r7 = MATCH(r4,r0)
    {{I32}} r6 = COPY(SIN) || r8 = ADD(r1,r7)
    {{I32}} r9 = CMPEQ(r6,ZERO,r20,r21) || r7 = ADD(r13,r24)
    {{I32}} r9 = CMPEQ(r6,r22,ZERO,r9)
    {{I32}} r7 = CMPGT(r23,r13,r7,r13) || r9 = SUB(r5,r9)
    {{I32}} r10 = CMPGT(r9,r25,r9,r25)
    {{I32}} r14 = CMPGT(r9,r25,r24,ZERO)
    {{I32}} r9 = CMPGT(r9,r25,r6,ZERO)
    {{I32}} r6 = ADD(r9,r24) || r3 = MAX(r11,r10)
    {{I32}} r6 = CMPGT(r23,r9,r6,r9)
    {{I32}} r9 = CMPGT(r11,r10,r7,r6)
    {{I32}} r7 = CMPGT(r11,r10,r12,ZERO)
    {{I32}} r14 = CMPGT(r11,r10,ZERO,r14)
    {{I32}} r6 = CMPGT(r2,ZERO,r24,ZERO)
    {{I32}} r9 = CMPGT(r8,r3,ZERO,r9) || r10 = MAX(r8,r3)
    {{I32}} r7 = CMPGT(r8,r3,r2,r7)
    {{I32}} r14 = CMPGT(r8,r3,r6,r14)
    {{I32}} r6 = CMPEQ(r9,ZERO,r20,r21) || SOUT = COPY(r10)
    {{I32}} r6 = CMPEQ(r9,r22,ZERO,r6) || SOUT = COPY(r9)
    {{I32}} SP0 = SUB(r10,r6)
    {{I32}} SP0 = COPY(r9)
    {{I32}} SP0 = COPY(r5)
    {{I32 END}} SQ = ADD(LSH16(r14), r7)

.ctrl
# compute registers: r0 row symbol, r1 best diagonal H, r2 its predecessor index, r11 best left (H - penalty), r12 its index,
# r13 its gap, r10 the cell's H; constants r20 12, r21 6, r22 17, r23 16, r24 1, r25 MIN.
# control: a0 ring slot, a1 node, a2 V, a3 best H, a4 ring mask, a5 this row's symbol address,
# r17 lists, r18 their length, r19 this row's moves, r27 best position, r28 row << 16, r29 N << 16,
# r30 move-row stride, r31 symbol stride
init:
    mv a5, link, fwd
    mv a2, link, fwd
    mv a6, link, fwd
    mv r17, a6
    mv a6, link, fwd
    mv r18, a6
    mv a6, link, fwd
    mv r19, a6
    mv a6, link, fwd
    mv r25, a6
    mv a4, link, fwd
    mv a6, link, fwd
    li a6, 12
    mv r20, a6
    li a6, 6
    mv r21, a6
    li a6, 17
    mv r22, a6
    li a6, 16
    mv r23, a6
    li a6, 1
    mv r24, a6
    mv a6, pecsr[0]
    add a7, a6, a6
    add a7, a7, a7
    add a5, a5, a7
    add a7, a2, a2
    add a7, a7, a7
    li a8, 0 || li a9, 0
    li a11, 0
    lui a11, 1
    mv a3, r19
off_lp:
    bge a8, a6, off_done
    add a3, a3, a7 || add a9, a9, a11
    addi a8, a8, 1
    jmp off_lp
off_done:
    mv r19, a3
    mv r28, a9
    mv a6, pecsr[1]
    add a8, a6, a6
    add a8, a8, a8
    mv r31, a8
    li a8, 0 || li a9, 0
    li a3, 0
str_lp:
    bge a8, a6, str_done
    add a3, a3, a7 || add a9, a9, a11
    addi a8, a8, 1
    jmp str_lp
str_done:
    mv r30, a3
    mv r29, a9
    mv a3, r25
    li a6, 0
    mv r27, a6
    halt
pass:
    li a6, 1
    mv sqcfg[0], a5
    mv sqcfg[1], a6
    mv r0, sq
    mv a6, r17
    mv sqcfg[0], a6
    mv a6, r18
    mv sqcfg[1], a6
    mv a6, r19
    mv sqcfg[2], a6
    mv sqcfg[3], a2
    li a0, 0 || li a1, 0
    li a10, 0
    addi a12, a4, -3
    mv spm[a12+0], a10
    mv spm[a12+2], a10
    li a10, 17
    mv spm[a12+1], a10
col:
    mv a11, sq
    li a6, 0 || li a7, 0
    li a9, 0 || li a13, 0
    li a14, 0
    mv a8, r25
pred:
    bge a14, a11, pdone
    mv a12, sq
    add a12, a12, a12
    add a12, a12, a12
    sub a12, a0, a12
    and a12, a12, a4
    addi a14, a14, 1
    mv a10, spm[a12+0]
    bge a8, a10, keep_l
    addi a8, a10, 0 || addi a9, a14, 0
    mv a13, spm[a12+1]
keep_l:
    mv a10, spm[a12+2]
    bge a6, a10, pred
    addi a6, a10, 0 || addi a7, a14, 0
    jmp pred
pdone:
    mv r1, a6
    mv r2, a7
    mv r11, a8
    mv r12, a9
    mv r13, a13
    addi a12, a0, 0 || li a10, 1
    li a11, 0 || li a14, 1
    cset cell
    cwait
    mv a10, r10
    bge a3, a10, keep_h
    addi a3, a10, 0
    mv a14, r28
    add a14, a14, a1
    mv r27, a14
keep_h:
    addi a0, a0, 4
    and a0, a0, a4
    addi a1, a1, 1
    blt a1, a2, col
    mv a6, r31
    add a5, a5, a6
    mv a6, r19
    mv a7, r30
    add a6, a6, a7
    mv r19, a6
    mv a6, r28
    mv a7, r29
    add a6, a6, a7
    mv r28, a6
    halt
report:
    mv a6, pecsr[0]
    add a6, a6, a6
    rep a6
    mv a7, link, fwd
    mv link, a3
    mv a7, r27
    mv link, a7
    halt

.ac
    mv a0, acsr[1]
    mv a1, acsr[3]
    add a2, a0, a0
    add a2, a2, a0
    mv a4, acsr[6]
    pestart init
    li a9, 0 || li a10, 8
    ts
    mv a5, acsr[2]
    mv head, a5
    mv head, a0
    mv a5, acsr[4]
    mv head, a5
    mv a5, acsr[5]
    mv head, a5
    mv a5, mem[a4+0]
    mv head, a5
    mv a5, mem[a4+4]
    mv head, a5
    mv a5, mem[a4+8]
    mv head, a5
    mv a5, mem[a4+12]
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
    pestart report
    mv a11, acsr[7]
    li a12, 0
    li a13, {LO:#x}
    lui a13, {HI:#x}
    li a14, 0
rep_lp:
    mv a6, tail
    mv a7, tail
    blt a13, a6, take
    bne a13, a6, keep_r
    bge a7, a14, keep_r
take:
    addi a13, a6, 0 || addi a14, a7, 0
keep_r:
    addi a12, a12, 1
    blt a12, a11, rep_lp
    pewait
    sync
    mv acsr[9], a13
    mv acsr[10], a14
    li a5, 0
    mv acsr[11], a5
    halt
"""


def lut():
    t = [0] * 256
    for a in range(5):
        for b in range(6):
            t[8 * a + b] = (Mdl.S[a][b] if b < 5 else -1000) & 0xFFFF
    return t


IMG = build(3, SRC, lut(), sat=1)


def task(mem, base, size, r, n_pe):
    y, x, preds = r['y'], r['x'], r['preds']
    V, m = len(x), len(y)
    passes = -(-m // n_pe); rows = passes * n_pe
    sz = 512 // int(os.environ.get('GMT_CTX', '2'))
    lay = C.Layout(mem, base)
    st = []
    for b in x:
        st += [b, 0, 17]
    sa = lay.put(b''.join(struct.pack('<I', v) for v in st))
    qa = lay.put(b''.join(struct.pack('<I', y[i] if i < m else PAD) for i in range(rows)))
    pl = []
    for v in range(V):
        pl.append(len(preds[v])); pl += preds[v]
    la = lay.put(b''.join(struct.pack('<I', v) for v in pl))
    mv = lay.alloc(4 * V * rows)
    pb = lay.put(struct.pack('<4I', mv, MIN & 0xFFFFFFFF, 2 * sz - 1, 0))
    desc = lay.alloc(64); status = lay.alloc(32)
    C.descriptor(mem, desc, 3, 0x1000, len(IMG), base, size, [sa, V, qa, passes, la, len(pl), pb], status, 0)
    return desc, status, mv


def check(mem, st, r, mv):
    V, m = len(r['x']), len(r['y'])
    exp, best = Mdl.gendp_poa(r['y'], r['x'], r['preds'])
    bad = 0; first = None
    for i in range(m):
        got = struct.unpack_from(f'<{V}I', mem, mv + 4 * V * i)
        for j in range(V):
            w = (exp[i][j][1] << 16) | exp[i][j][0]
            if got[j] != w:
                bad += 1; first = first or (i, j, hex(got[j]), hex(w))
    pr = [f'{bad} moves differ, first {first}'] if bad else []
    sc = st[1] - (1 << 32) if st[1] & 0x80000000 else st[1]
    pos = (st[2] & 0xFFFF, st[2] >> 16)
    if (pos[0], pos[1], sc) != best or best != r['best']:
        pr.append(f'best {sc} at (x {pos[0]}, y {pos[1]}), GenDP {r["best"]}')
    return pr


def gendp_cycles(n):
    t = open(f'/mnt/r/code/570/eval/gendp_baseline/poa_sim_results/sim_result_{n}.txt').read()
    return ([int(c) for c in re.findall(r'^cycle (\d+)', t, re.M)],
            [(int(a), int(b)) for a, b in re.findall(r'^len_y (\d+) len_x (\d+)', t, re.M)])


RECS = {n: Mdl.records(n) for n in TASKS}
JOBS, GEN = [], []
for n in TASKS:
    gc, gl = gendp_cycles(n)
    for k, r in enumerate(RECS[n][:-1]):                 # GenDP's simulator skips each task's last record
        assert gl[k] == (len(r['y']), len(r['x'])), (n, k, gl[k])
        JOBS.append((n, k)); GEN.append((gc[k], gl[k][0] * gl[k][1]))


def one(job):
    pe, (n, k) = job
    r = RECS[n][k]
    mem = bytearray(E.MEMSZ); mem[0x1000:0x1000 + len(IMG)] = IMG
    desc, status, mv = task(mem, 0x100000, 0x600000, r, pe)
    sc = [f'lat {LAT} {LAT} 0 1', 'csr 8 1', f'csr 18 {desc:x}', 'run 400000000']
    rc, out, res = rtl_run.run(mem, pe, sc, [(status, 32), (0, E.MEMSZ)], timeout=3600)
    st = struct.unpack('<8I', res[status])
    bad = check(bytearray(res[0]), st, r, mv) if rc == 0 and st[0] in (0, 1) else [f'rc={rc} status={st[0]}']
    return pe, n, k, st[4], len(r['y']) * len(r['x']), bad


if __name__ == '__main__':
    for pe in PES:
        rtl_run.simbin(pe)
    with Pool(int(os.environ.get('GMT_JOBS', '3'))) as p:
        res = p.map(one, [(pe, j) for pe in PES for j in JOBS], chunksize=1)
    nbad = sum(1 for r in res if r[5])
    gcyc, gcells = sum(g[0] for g in GEN), sum(g[1] for g in GEN)
    print(f"GenDP POA tasks {TASKS}: {len(JOBS)} alignments (each task's last record skipped, as GenDP's simulator does). "
          f"GenDP-MT running a kernel that computes GenDP's POA; every cell's move and the best score and position checked "
          f"against GenDP's (golden moves reproduced exactly by poa_gendp_model.py). L2 latency {LAT}. "
          f"Alignments with a wrong result or failure: {nbad}")
    for r in res:
        if r[5]: print('  BAD', r[:5], r[5][:2])
    print('\n| design | PEs | alignments | cells | cycles (one array, in sequence) | cells/cycle/PE | cycles/alignment |')
    print('|---|---|---|---|---|---|---|')
    print(f'| GenDP (its simulator) | 4 (one array) | {len(JOBS)} | {gcells} | {gcyc} | {gcells / gcyc / 4:.3f} | {gcyc / len(JOBS):.0f} |')
    for pe in PES:
        rr = [r for r in res if r[0] == pe]
        cyc = sum(r[3] for r in rr); cells = sum(r[4] for r in rr)
        print(f"| GenDP-MT (RTL, GenDP's POA) | {pe} | {len(rr)} | {cells} | {cyc} | {cells / cyc / pe:.3f} | {cyc / len(rr):.0f} |")
    if 64 in PES:
        print(f'\nWhole chip, same alignments: GenDP = 16 arrays in parallel -> ~{gcyc / 16:.0f} cycles (perfect balance); '
              f'GenDP-MT 64 PEs = one array -> {sum(r[3] for r in res if r[0] == 64)} cycles.')
