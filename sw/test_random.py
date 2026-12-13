#!/usr/bin/env python3
"""Random legal programs on the ISS and the RTL (spec 14.1, RTL vs ISS).

Reference programs use a fraction of the ISA and a few fixed bundle shapes. This generates compute
blocks from the full Section 5.4 and 5.5 tables, in all formats, with garbage in unused operand
fields, plus control and AC instructions the reference programs never touch. Block-end results, CSET
snapshots, FP flags, and all memory the task wrote must match between the two.
"""
import argparse, os, random, re, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import gmt_cases as C
import golden as G
import gmt_iss as I
import rtl_run
from gmt_asm import Assembler, pack_image

MEMSZ = 1 << 21
BASE, SIZE = 0x10000, 0x100000
ZERO, SIN, SP0, SP1, SQ, SGW, SGV, SLAST, ACC0, ACC1, PEID, SW0, SW1 = range(32, 45)
A_OPS = {I.I32: [I.ADD, I.SUB, I.MUL, I.CARRY, I.BORROW, I.MAX, I.MIN, I.LSH16, I.RSH16, I.COPY, I.MATCH, I.LOG2, I.LOGSUM, I.CMPGT,
                 I.CMPEQ, I.NOP, I.ABS],
         I.I16: [I.ADD, I.SUB, I.MUL, I.CARRY, I.BORROW, I.MAX, I.MIN, I.LSH16, I.RSH16, I.COPY, I.MATCH, I.CMPGT, I.CMPEQ, I.NOP, I.ABS],
         I.F16: [I.ADD, I.SUB, I.MUL, I.MAX, I.MIN, I.LSH16, I.RSH16, I.COPY, I.CMPGT, I.CMPEQ, I.NOP, I.ABS]}
A_OPS[I.I8] = A_OPS[I.I16]
FMTS = (I.I32, I.I16, I.F16, I.I8)
B_OPS = {f: [I.ADD, I.SUB, I.MAX, I.MIN, I.LSH16, I.RSH16, I.COPY, I.NOP, I.ACC, I.ABS] + ([I.CARRY, I.BORROW] if f != I.F16 else [])
         for f in FMTS}
C_OPS = {f: [I.ADD, I.SUB, I.MAX, I.MIN, I.LSH16, I.RSH16, I.COPY, I.ABS, I.HMAX, I.PACK] + ([I.CARRY, I.BORROW] if f != I.F16 else [])
         for f in FMTS}


def gen_bundle(rng, mode, budget, loop, last):
    """mode: 0 none, 1 SQ, 2 gather. budget: dict of remaining SOUT words. Returns the 128-bit word."""
    fwd = 0
    taken = set()
    has_sin = False
    wrote_sout = False
    slots = []
    for u in (0, 1):
        if u == 1 and rng.random() < 0.25:
            ins = [rng.randrange(64) for _ in range(6)]
            slots.append(rng.getrandbits(2) << 57 | rng.randrange(32) << 52 | rng.randrange(32) << 47 | I.NOP << 42 |
                         sum(ins[i] << (36 - 6 * i) for i in range(6)) | rng.randrange(64))
            continue
        fmt = rng.choice(FMTS)
        op0, op1, op2 = rng.choice(A_OPS[fmt]), rng.choice(B_OPS[fmt]), rng.choice(C_OPS[fmt])
        pool = list(range(16)) * 2 + [ZERO, SP0, SP1, SLAST, ACC0, ACC1, PEID]
        pool += [SQ] * 2 if mode == 1 else [SGW, SGV] if mode == 2 else []
        if not wrote_sout:
            pool += [SIN, SIN]
        ins = [rng.randrange(64) for _ in range(6)]
        for i in range(I.USES_A.get(op0, 0)):
            ins[i] = rng.choice(pool)
        for i in range(I.USES_B.get(op1, 0)):
            ins[4 + i] = rng.choice(pool)
        reads = ins[:I.USES_A.get(op0, 0)] + ins[4:4 + I.USES_B.get(op1, 0)]
        has_sin = has_sin or SIN in reads
        outs = list(range(16)) * 3 + [ZERO, ZERO, SP0, SP1, SLAST, SW0, SW1] + ([SQ] if mode != 2 else [])
        if budget['sout'] > 0 and not has_sin and not loop:
            outs += [SIN]
        out = rng.choice([o for o in outs if o == ZERO or o not in taken])
        if out != ZERO:
            taken.add(out)
        if out == SIN:
            wrote_sout = True
            budget['sout'] -= 1
        slots.append(fmt << 57 | op0 << 52 | op1 << 47 | op2 << 42 | sum(ins[i] << (36 - 6 * i) for i in range(6)) | out)
    if has_sin:
        fwd = 1
    return slots[0] | slots[1] << 59 | (1 if loop else 0) << 118 | fwd << 119 | (1 if last else 0) << 120


def slot(fmt, op0, op1, op2, ins, out):
    ins = list(ins) + [ZERO] * (6 - len(ins))
    return fmt << 57 | op0 << 52 | op1 << 47 | op2 << 42 | sum(ins[i] << (36 - 6 * i) for i in range(6)) | out


NOPS = slot(I.I32, I.NOP, I.NOP, I.NOP, [], ZERO)


def bundle(s0, s1=NOPS, end=0, loop=0):
    return s0 | s1 << 59 | loop << 118 | end << 120


# Two SPM writes to one bank retire through WB2, a cycle after WB. The next bundle must not reach WB
# in that cycle, also when the first bundle stalls (I16x2 MATCH takes 2 cycles for its lookups).
# The last bundle reads back the second write: SP1 does not advance with stride1 = 0.
_W2 = slot(I.I32, I.COPY, I.NOP, I.COPY, [3], SP1)             # second write: SP1, bank 0
_RB = bundle(slot(I.I32, I.COPY, I.NOP, I.COPY, [SP1], 5), end=1)
DIRECTED = {
    'wb2_hold_sw0': [bundle(slot(I.I16, I.MATCH, I.NOP, I.COPY, [1, 2], SP0), _W2),
                     bundle(slot(I.I32, I.COPY, I.NOP, I.COPY, [4], SW0)), _RB],
    'wb2_hold_sp0': [bundle(slot(I.I16, I.MATCH, I.NOP, I.COPY, [1, 2], SP0), _W2),
                     bundle(slot(I.I32, I.COPY, I.NOP, I.COPY, [4], SP0)), _RB],
    'wb2_nohold':   [bundle(slot(I.I32, I.ADD, I.NOP, I.COPY, [1, 2], SP0), _W2),
                     bundle(slot(I.I32, I.COPY, I.NOP, I.COPY, [4], SW0)), _RB],
    'wb2_log2':     [bundle(slot(I.I32, I.LOG2, I.NOP, I.COPY, [1], SP0), _W2),
                     bundle(slot(I.I32, I.COPY, I.NOP, I.COPY, [4], SW0)),
                     bundle(slot(I.I32, I.COPY, I.NOP, I.COPY, [2], SW0)), _RB],
}

# Operand timing with E1 split. Multiplier inputs are read in E1a, other operands in E1b; a result
# reaches either through the WB bypass. The producer is an I16x2 MATCH (2 cycles in E1b) where a
# hold matters. r5 goes out through the write queue, and every result is in the block-end hash.
_MATCH6 = slot(I.I16, I.MATCH, I.NOP, I.COPY, [1, 2], 6)       # r6, holds E1b for 2 cycles
_ADD6 = slot(I.I16, I.ADD, I.NOP, I.COPY, [1, 2], 6)           # r6, no hold
_SKIP = bundle(NOPS, loop=1)                                   # REPCNT 0: skipped, an issue bubble
DIRECTED.update({
    # reader right behind a held producer: E1a waits while the producer is in E1b
    'ew_next':     [bundle(_MATCH6), bundle(slot(I.I32, I.ADD, I.NOP, I.COPY, [6, 3], 5)),
                    bundle(NOPS, end=1)],
    # an issue bubble, then the reader enters an empty E1a while the producer still holds E1b
    'ew_bubble':   [bundle(_MATCH6), _SKIP, bundle(slot(I.I32, I.ADD, I.NOP, I.COPY, [6, 3], 5)),
                    bundle(NOPS, end=1)],
    # the reader holds E1b (I16x2 MATCH) while its producer leaves WB: lane 1 uses the refreshed r6
    'ew_refresh':  [bundle(_ADD6), bundle(slot(I.I16, I.MATCH, I.NOP, I.COPY, [6, 3], 5)),
                    bundle(NOPS, end=1)],
    # multiplier inputs need the result in E1a: 3 cycles, with and without a hold
    'mul_next':    [bundle(_ADD6), bundle(slot(I.I16, I.MUL, I.NOP, I.COPY, [6, 4], 5)),
                    bundle(NOPS, end=1)],
    'mul_bubble':  [bundle(_MATCH6), _SKIP, bundle(slot(I.I16, I.MUL, I.NOP, I.COPY, [3, 6], 5)),
                    bundle(NOPS, end=1)],
    # ACC0 as an operand, read in E1b; ACCR changes at the end of E2
    'acc_next':    [bundle(slot(I.I32, I.ADD, I.NOP, I.COPY, [1, 2], ZERO)),
                    bundle(slot(I.I32, I.ADD, I.NOP, I.COPY, [ACC0, 3], 5)), bundle(NOPS, end=1)],
    'acc_bubble':  [bundle(slot(I.I16, I.MATCH, I.NOP, I.COPY, [1, 2], ZERO)), _SKIP,
                    bundle(slot(I.I16, I.ADD, I.NOP, I.COPY, [ACC0, 3], 5)), bundle(NOPS, end=1)],
    'acc_mul':     [bundle(slot(I.I32, I.ADD, I.NOP, I.COPY, [1, 2], ZERO)),
                    bundle(slot(I.I32, I.MUL, I.NOP, I.COPY, [ACC0, 4], 5)), bundle(NOPS, end=1)],
})
# I8x4 MATCH holds E1b for 4 lookups. The same shapes as above, and the two CUs holding for
# different lengths in one bundle (CU1's I16x2 MATCH finishes first and re-reads lane 1 until CU0's
# last lane), with the LUT shared with control-engine reads in the kspm-style case below.
_MATCH8 = slot(I.I8, I.MATCH, I.NOP, I.COPY, [1, 2], 6)        # r6, holds E1b for 4 cycles
_ADD8 = slot(I.I8, I.ADD, I.NOP, I.COPY, [1, 2], 6)            # r6, no hold
DIRECTED.update({
    'wb2_hold8':   [bundle(slot(I.I8, I.MATCH, I.NOP, I.COPY, [1, 2], SP0), _W2),
                    bundle(slot(I.I32, I.COPY, I.NOP, I.COPY, [4], SW0)), _RB],
    'ew_next8':    [bundle(_MATCH8), bundle(slot(I.I8, I.ADD, I.NOP, I.COPY, [6, 3], 5)),
                    bundle(NOPS, end=1)],
    'ew_refresh8': [bundle(_ADD8), bundle(slot(I.I8, I.MATCH, I.NOP, I.COPY, [6, 3], 5)),
                    bundle(NOPS, end=1)],
    'mul8_bubble': [bundle(_MATCH8), _SKIP, bundle(slot(I.I8, I.MUL, I.NOP, I.COPY, [3, 6], 5)),
                    bundle(NOPS, end=1)],
    'match_8_16':  [bundle(slot(I.I8, I.MATCH, I.NOP, I.COPY, [1, 2], 5),
                           slot(I.I16, I.MATCH, I.NOP, I.COPY, [3, 4], 6)),
                    bundle(slot(I.I8, I.MATCH, I.ACC, I.ADD, [5, 6], 7),
                           slot(I.I8, I.ADD, I.ADD, I.HMAX, [6, 5, 0, 0, 5, 6], 8)),
                    bundle(NOPS, end=1)],
})
# The control engine uses SPM while the block reads it: the control engine wins a bank over
# compute reads, so the block loses cycles but no data. A LOOP bundle reads SP0 (walking 16 up)
# and SP1 (120) 60 times per pass; the control engine writes 210-249 and 410-449 and reads
# 210-249 back meanwhile, then hands its last read to r9, which goes out with the results.
DIRECTED['kspm'] = [bundle(slot(I.I32, I.ADD, I.NOP, I.COPY, [SP0, SP1], 5),
                           slot(I.I32, I.MAX, I.NOP, I.COPY, [SP1, 1], 6), loop=1),
                    bundle(slot(I.I32, I.ADD, I.NOP, I.COPY, [SP0, 3], 7), end=1)]
KSPM_MID = """    li a7, 210
    rep 40
    mv spm[a7++], a7
    li a7, 410
    rep 40
    mv spm[a7++], a7
    li a7, 210
    rep 40
    mv a9, spm[a7++]"""
CTRL_SPM = {'kspm': (KSPM_MID, '    mv r9, a9')}
# Blocks with a skipped bundle need REPCNT 0; kspm needs a long loop.
DIRECTED_REP = {k: 0 for k in DIRECTED if k.endswith('_bubble')}
DIRECTED_REP['kspm'] = 60


def make_task(seed, n_pe, n_ctx, pad=False, shape=None):
    """shape: a fixed compute block from DIRECTED, in place of random bundles."""
    rng = random.Random(seed)
    nb = rng.randrange(3, 28)
    blk = rng.choice([1, 2, 3])
    rep = rng.choice([0, 1, 2, 3])
    budget = dict(sout=2 if n_pe <= 4 else 1)
    comp = []
    for i in range(nb):
        loop = rng.random() < 0.2
        comp.append(gen_bundle(rng, rng.choice([0, 0, 1, 2]), budget, loop, i == nb - 1))
    stride = '1\n    lui a14, 1'
    if shape:
        comp, budget['sout'] = DIRECTED[shape], 2 if n_pe <= 4 else 1
        stride = '1'   # stride1 = 0: every SP1 access is the word at AGU1
        rep = DIRECTED_REP.get(shape, rep)
    ctrl_mid, ctrl_post = CTRL_SPM.get(shape, ('', ''))
    # SOUT words each PE adds. Downstream PEs forward them after the block, or the links would fill.
    extra = ((2 if n_pe <= 4 else 1) - budget['sout']) * blk
    km = dict(sat=rng.getrandbits(1), qshift=rng.choice([0, 1, 8, 15, 31]), lshift=rng.randrange(16))
    wptr = [rng.randrange(0, 200) | rng.getrandbits(1) << 16, rng.randrange(256, 500) | rng.getrandbits(1) << 16]
    agu0, agu1 = rng.choice([(16, 300), (16, 120), (280, 300)])
    if shape:
        agu0, agu1 = 16, 120   # SP0, SP1, and SW0 all in bank 0
    pack = rng.getrandbits(1)
    src = f""".ctrl
go: mv a0, link, fwd
    mv a1, link, fwd
    mv a2, link, fwd
    mv a3, link, fwd
    mv a4, pecsr[0]
    mv a5, pecsr[1]
    # this PE's areas: gather stream is shared, output row is per PE
    add a6, a4, a4
    add a6, a6, a6
    add a6, a6, a6
    add a6, a6, a6
    add a6, a6, a6
    add a6, a6, a6
    add a6, a6, a6
    add a6, a6, a6
    add a2, a2, a6
    li a7, 0
    rep 256
    mv spm[a7++], a7
    li a7, 256
    rep 256
    mv spm[a7++], a0
    # LUT round trip, lane writes, and SRLI, AND, SUB on values from the stream
    li a7, 5
    mv a8, lut[a7+1]
    srli a8, a8, 1
    mv lut[a7+2], a8
    mv a9, lut[a7+2]
    sub a9, a9, a4
    li a7, 40
    mv spm[a7+3], a9, half=0
    mv spm[a7+4], a9, half=1
    li a8, 255
    and a9, a9, a8
    mv r0, a9
    mv a8, r0
    li a7, 0
    mv r1, a0
    mv r2, a1
    mv r3, a4
    mv r4, a5
    mv sqcfg[0], a3
    li a8, 800
    mv sqcfg[1], a8
    mv sqcfg[2], a2
    li a8, {pack}
    mv sqcfg[4], a8
    li a8, 180
    mv sqcfg[3], a8
    li a8, {wptr[0] & 0xffff}
    lui a8, {wptr[0] >> 16}
    li a9, {wptr[1] & 0xffff}
    lui a9, {wptr[1] >> 16}
    li a10, {blk} || li a11, {rep}
    li a12, {agu0} || li a13, {agu1}
    li a14, {stride}
    li a15, 0
    cset 0
{ctrl_mid}
    cwait
{ctrl_post}
    # the extra words upstream PEs added stay in this link until forwarded
    li a6, 0 || li a7, 0
ex_lp:
    bge a7, a4, ex_done
    addi a6, a6, {extra}
    addi a7, a7, 1
    jmp ex_lp
ex_done:
    rep a6
    mv a7, link, fwd
    # registers out through the write queue
    mv a7, r0
    mv sq, a7
    mv a7, r5
    mv sq, a7
    mv a7, r9
    mv sq, a7
    mv a7, r15
    mv sq, a7
    {'mv sq, a7' if pad else 'nop'}
    halt
.ac
    mv a0, acsr[0]
    li a1, 3
    rep a1
    addi a1, a1, 1
    mv loop, a0
    mv a2, acsr[1]
    mv loop, a2
    mv a3, loop
    mv a4, loop
    add a5, a3, a4
    mv a6, acsr[6]
    mv mem[a6+0], a5
    mv mem[a6+4], a5, half=0
    mv mem[a6+8], a5, half=1
    mv a7, mem[a6+0]
    mv mem[a6+12], a7
    pestart go
    mv a2, acsr[0]
    mv a3, acsr[1]
    li a9, 0
    mv a10, acsr[5]
    ts
    mv head, a2
    mv head, a3
    mv a4, acsr[2]
    mv head, a4
    mv a4, acsr[3]
    mv head, a4
    mv a6, acsr[4]
    li a7, 500
    hs
    pewait
    mv acsr[9], a1
    li a5, 0
    mv acsr[11], a5
    halt
"""
    ac, ct, _ = Assembler().assemble(src)
    lut = [rng.getrandbits(16) for _ in range(256)]
    img = pack_image(300, ac, ct, comp, lut, **km)
    return rng, img


def build_mem(rng, img, tail_words):
    mem = bytearray(MEMSZ)
    ia = 0x1000
    mem[ia:ia + len(img)] = img
    lay = C.Layout(mem, BASE)
    stream = [rng.getrandbits(32) for _ in range(500)]
    sa = lay.put(b''.join(struct.pack('<I', v) for v in stream))
    gather = [rng.getrandbits(16) << 16 | rng.randrange(512) for _ in range(800)]
    ga = lay.put(b''.join(struct.pack('<I', v) for v in gather))
    out = lay.alloc(256 * 16 + 1024)
    misc = lay.alloc(64)
    desc = lay.alloc(64)
    st = lay.alloc(32)
    args = [rng.getrandbits(31), rng.getrandbits(31), out, ga, sa, tail_words, misc]
    C.descriptor(mem, desc, 300, ia, len(img), BASE, SIZE, args, st)
    return mem, dict(desc=desc, status=st, out=out, misc=misc, span=(BASE, lay.cur))


def compare(seed, n_pe, shape=None):
    n_ctx = 2
    rng, img = make_task(seed, n_pe, n_ctx, shape=shape)
    state = rng.getstate()
    # first pass on the ISS finds how many words reach the tail, which the TS must discard, and
    # whether PACK16 ends on an odd value: spec 5.9 holds it for a partner, so the program adds one
    mem, t = build_mem(rng, img, 1 << 30)
    m = I.Mem(MEMSZ)
    m.b[:] = mem
    args = list(struct.unpack_from('<7I', mem, t['desc'] + 0x20))
    sim = I.Sim(m, img, args, n_pe=n_pe, spm_size=256)
    sim.run()
    while sim.ts_step():
        pass
    tail = (1 << 30) - sim.tsq[0]['skip']
    if any(p.pk is not None for p in sim.pes):
        rng, img = make_task(seed, n_pe, n_ctx, pad=True, shape=shape)
        state = rng.getstate()
    rng.setstate(state)
    mem, t = build_mem(rng, img, tail)
    m = I.Mem(MEMSZ)
    m.b[:] = mem
    args = list(struct.unpack_from('<7I', mem, t['desc'] + 0x20))
    sim = I.Sim(m, img, args, n_pe=n_pe, spm_size=256)
    res = sim.run()
    while sim.ts_step():
        pass
    lo, hi = t['span']
    rc, out, r = rtl_run.run(mem, n_pe, ['lat 12 60 8 5', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 400000'], [(lo, hi - lo)], trace=True)
    probs = []
    if rc:
        probs.append(f'rc {rc} {out[-150:].strip()}')
    else:
        rm = r[lo]
        st = struct.unpack_from('<8I', rm, t['status'] - lo)
        if st[0] != 0:
            probs.append(f'code {st[0]} detail {st[7]}')
        fl = sim.flags[0] | sim.flags[1] << 1 | sim.flags[2] << 2
        if st[3] != fl:
            probs.append(f'FP flags RTL {st[3]:03b} ISS {fl:03b}')
        if st[1] != res[0] & 0xFFFFFFFF:
            probs.append(f'RESULT0 {st[1]:#x} want {res[0]:#x}')
        got = {}
        for k, p, c, h in re.findall(r'^([TC]) (\d+) (\d+) (\w+)$', out, re.M):
            got.setdefault(int(p), []).append((k, int(h, 16)))
        for pe in sim.pes:
            if got.get(pe.p, []) != pe.trace and sorted(got.get(pe.p, [])) != sorted(pe.trace):
                w = [x for x in pe.trace if x[0] == 'T']
                h = [x for x in got.get(pe.p, []) if x[0] == 'T']
                i = next((i for i, (a, b) in enumerate(zip(w, h)) if a != b), min(len(w), len(h)))
                probs.append(f'PE{pe.p} trace differs at block end {i} of {len(w)}')
                break
        want = bytes(m.b[lo:hi])
        o = t['status'] - lo
        rm = bytearray(rm)
        wm = bytearray(want)
        rm[o:o + 32] = wm[o:o + 32]
        if bytes(rm) != bytes(wm):
            i = next(i for i in range(len(rm)) if rm[i] != wm[i])
            probs.append(f'memory differs at {lo + i:#x}, {sum(a != b for a, b in zip(rm, wm))} bytes')
    if sim.warnings:
        probs.append(f'ISS {list(sim.warnings)[:2]}')
    return probs


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pe', type=int, default=4)
    ap.add_argument('--n', type=int, default=200)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--directed', action='store_true', help='the fixed DIRECTED blocks, each over --n seeds')
    a = ap.parse_args()
    fails = 0
    if a.directed:
        for name in DIRECTED:
            bad = [s for s in range(a.seed, a.seed + a.n) if compare(s, a.pe, name)]
            fails += len(bad)
            print(f'{name}: {a.n} seeds, failures {len(bad)}' + (f', first seed {bad[0]}' if bad else ''))
        sys.exit(1 if fails else 0)
    for s in range(a.seed, a.seed + a.n):
        try:
            p = compare(s, a.pe)
        except I.IssFault as e:
            p = [f'ISS fault {e}']
        if p:
            fails += 1
            if fails <= 12:
                print('FAIL seed', s, p[:3])
    print(f'random programs: {a.n}, failures {fails}')
    sys.exit(1 if fails else 0)
