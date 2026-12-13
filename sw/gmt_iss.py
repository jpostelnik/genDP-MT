#!/usr/bin/env python3
"""GenDP-MT instruction-set simulator (spec 13.4): sequential semantics, decodes the binary image.
Runs one task. Flags control/compute races on RF, SPM, and queues (6.6), one-pop violations in control
bundles, uninitialized SPM reads, and compute bundle rules (5.5).
Engines are stepped round robin; a program with no race gives the same result in any order.

Races are tracked per window, from one CSET to the next CSET or CWAIT, which is what orders the two
engines. Each side records what it touched and checks the other's record, so the verdict does not
depend on the order in which this simulator happened to step the engines.

Each PE keeps a rolling hash of compute results, and an image of the control events. RTL built with
GMT_TRACE prints the same values, and sw/test_trace.py compares them at every block end (spec 14.1)."""
import struct
from collections import deque
import numpy as np

f16 = np.float16
M16, M32 = 0xFFFF, 0xFFFFFFFF
I32, I16, F16, I8 = 0, 1, 2, 3
ADD, SUB, MUL, CARRY, BORROW, MAX, MIN, LSH16, RSH16, COPY, MATCH, LOG2, LOGSUM, CMPGT, CMPEQ, NOP = range(16)
ACC, HMAX, PACK, ABS = 17, 18, 19, 20
A_ZERO, A_SIN, A_SP0, A_SP1, A_SQ, A_SGW, A_SGV, A_SLAST, A_ACC0, A_ACC1, A_PEID, A_SW0, A_SW1 = range(32, 45)
USES_A = {ADD: 2, SUB: 2, MUL: 2, CARRY: 2, BORROW: 2, MAX: 2, MIN: 2, MATCH: 2, LSH16: 1, RSH16: 1, COPY: 1,
          LOG2: 1, LOGSUM: 1, ABS: 1, CMPGT: 4, CMPEQ: 4, NOP: 0}
USES_B = {ADD: 2, SUB: 2, CARRY: 2, BORROW: 2, MAX: 2, MIN: 2, LSH16: 1, RSH16: 1, COPY: 1, ABS: 1, NOP: 0, ACC: 0}


class IssFault(Exception):
    pass


def s8(x):
    x &= 0xFF
    return x - 256 if x & 0x80 else x


def bytes4(x):
    """I8x4 lanes of a word, lane 0 first."""
    return [(x >> (8 * k)) & 0xFF for k in range(4)]


def join4(v):
    return sum((b & 0xFF) << (8 * k) for k, b in enumerate(v))


def s16(x):
    x &= M16
    return x - 65536 if x & 0x8000 else x


def s32(x):
    x &= M32
    return x - (1 << 32) if x & 0x80000000 else x


def h2f(b):
    return np.frombuffer(struct.pack('<H', b & M16), dtype=f16)[0]


def f2h(v):
    return struct.unpack('<H', f16(v).tobytes())[0]


def canon(b):
    return 0x7E00 if (b & 0x7C00) == 0x7C00 and (b & 0x3FF) else b


def fop(op, a, b, fl):
    with np.errstate(all='ignore'):
        x, y = h2f(a), h2f(b)
        na, nb = np.isnan(x), np.isnan(y)
        if op in (ADD, SUB, MUL):
            if ((a & 0x7E00) == 0x7C00 and a & 0x3FF) or ((b & 0x7E00) == 0x7C00 and b & 0x3FF):
                fl[0] = 1
            r = f16(x + y) if op == ADD else (f16(x - y) if op == SUB else f16(x * y))
            if np.isnan(r) and not na and not nb:
                fl[0] = 1
            if np.isinf(r) and not np.isinf(x) and not np.isinf(y):
                fl[1] = 1
            if np.isfinite(x) and np.isfinite(y):
                # sums and products of binary16 values are exact in double, so tininess is before rounding
                e = float(x) + float(y) if op == ADD else (float(x) - float(y) if op == SUB else float(x) * float(y))
                if e != 0 and abs(e) < 2.0 ** -14 and float(r) != e:
                    fl[2] = 1
            return canon(f2h(r))
        if op in (MAX, MIN):
            if na and nb:
                fl[0] = 1
                return 0x7E00
            if na:
                return b & M16
            if nb:
                return a & M16
            if x == y:
                pos = (a if not (a & 0x8000) else b) & M16
                neg = (a if (a & 0x8000) else b) & M16
                return pos if op == MAX else neg
            return (a if (x > y) == (op == MAX) else b) & M16
    raise IssFault(f'fop {op}')


def isat(v, bits, sat):
    lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    if sat:
        return max(lo, min(hi, v))
    return ((v - lo) & ((1 << bits) - 1)) + lo


def iop(op, a, b, bits, km):
    sat = km['sat']
    if op == ADD:
        return isat(a + b, bits, sat)
    if op == SUB:
        return isat(a - b, bits, sat)
    if op == MUL:
        p = a * b
        q = km['q']
        if q > 0:
            p = (p + (1 << (q - 1))) >> q
        return isat(p, bits, sat)
    if op == MAX:
        return max(a, b)
    if op == MIN:
        return min(a, b)
    if op == ABS:
        return isat(abs(a), bits, sat)
    raise IssFault(f'iop {op}')


def alu(op, fmt, a, b, c, d, km, fl):
    """Word operation, spec 5.4."""
    if op == COPY:
        return a & M32
    if op == NOP:
        return 0
    if op == LSH16:
        return (a << 16) & M32
    if op == RSH16:
        return (a & M32) >> 16
    l0a, l1a, l0b, l1b = a & M16, (a >> 16) & M16, b & M16, (b >> 16) & M16
    if op in (CARRY, BORROW):
        f = (lambda p, q, w: (p + q) >> w) if op == CARRY else (lambda p, q, w: 1 if p < q else 0)
        if fmt == I32:
            return f(a & M32, b & M32, 32)
        if fmt == I8:
            return join4(f(p, q, 8) for p, q in zip(bytes4(a), bytes4(b)))
        return f(l0a, l0b, 16) | f(l1a, l1b, 16) << 16
    if op in (CMPGT, CMPEQ):
        def cmp_(x, y):
            if fmt == F16:
                fx, fy = h2f(x), h2f(y)
                if np.isnan(fx) or np.isnan(fy):
                    fl[0] = 1
                    return False
                return bool(fx > fy) if op == CMPGT else bool(fx == fy)
            return s16(x) > s16(y) if op == CMPGT else (x & M16) == (y & M16)
        if fmt == I32:
            t = s32(a) > s32(b) if op == CMPGT else (a & M32) == (b & M32)
            return (c if t else d) & M32
        if fmt == I8:
            return join4((p if (s8(x) > s8(y) if op == CMPGT else x == y) else q)
                         for x, y, p, q in zip(bytes4(a), bytes4(b), bytes4(c), bytes4(d)))
        r0 = (c if cmp_(l0a, l0b) else d) & M16
        r1 = ((c >> 16) if cmp_(l1a, l1b) else (d >> 16)) & M16
        return r0 | r1 << 16
    if op == ABS and fmt == F16:
        return a & 0x7FFF7FFF
    if fmt == I32:
        return iop(op, s32(a), s32(b), 32, km) & M32
    if fmt == I16:
        return (iop(op, s16(l0a), s16(l0b), 16, km) & M16) | (iop(op, s16(l1a), s16(l1b), 16, km) & M16) << 16
    if fmt == I8:
        return join4(iop(op, s8(x), s8(y), 8, km) for x, y in zip(bytes4(a), bytes4(b)))
    return fop(op, l0a, l0b, fl) | fop(op, l1a, l1b, fl) << 16


def hmax(fmt, y, fl):
    """HMAX, spec 5.4: every lane = the largest lane of y."""
    l0, l1 = y & M16, y >> 16 & M16
    if fmt == I32:
        return y & M32
    if fmt == I16:
        m = max(s16(l0), s16(l1)) & M16
        return m | m << 16
    if fmt == I8:
        return join4([max(s8(b) for b in bytes4(y))] * 4)
    m = fop(MAX, l0, l1, fl)
    return m | m << 16


class Mem:
    def __init__(self, size=1 << 24):
        self.b = bytearray(size)

    def r32(self, a):
        return struct.unpack_from('<I', self.b, a)[0]

    def w32(self, a, v):
        struct.pack_into('<I', self.b, a, v & M32)

    def w16(self, a, v):
        struct.pack_into('<H', self.b, a, v & M16)


class Slot:
    def __init__(self, v):
        self.fmt = v >> 57 & 3
        self.op0, self.op1, self.op2 = v >> 52 & 31, v >> 47 & 31, v >> 42 & 31
        self.ins = [v >> (36 - 6 * i) & 63 for i in range(6)]
        self.out = v & 63

    def reads(self):
        if self.op2 == NOP:
            return []
        r = self.ins[:USES_A.get(self.op0, 0)]
        n = USES_B.get(self.op1, 0)
        return r + self.ins[4:4 + n]


class PE:
    def __init__(self, sim, p):
        self.sim, self.p = sim, p
        self.rf = [0] * 32
        self.arf = [0] * 16
        self.spm = {}
        self.pc = 0
        self.halted = True
        self.rep = 0
        self.active = False
        self.link = deque()
        self.accr = [0, 0]
        self.slast = 0
        self.rd = None           # (addr, left)
        self.wr_addr = self.wr_left = 0
        self.rd_base = self.wr_base = 0
        self.pack = 0
        self.pk = None
        self.win = {k: set() for k in ('c_rf_r', 'c_rf_w', 'b_rf_r', 'b_rf_w', 'c_sp_r', 'c_sp_w', 'b_sp_r', 'b_sp_w', 'c_q', 'b_q')}
        self.th = 0
        self.trace = []
        self.bundles = 0

    def win_reset(self):
        for s in self.win.values():
            s.clear()

    def touch(self, who, kind, rw, key):
        """who: 'c' or 'b'. kind: rf or sp. A read meets the other side's writes, a write meets everything."""
        o = 'b' if who == 'c' else 'c'
        w = self.win
        hit = key in w[f'{o}_{kind}_w'] or (rw == 'w' and key in w[f'{o}_{kind}_r'])
        if hit:
            self.sim.warn(f'race: {kind} {key} PE{self.p}')
        w[f'{who}_{kind}_{rw}'].add(key)

    def touch_q(self, who, q):
        o = 'b' if who == 'c' else 'c'
        if q in self.win[f'{o}_q']:
            self.sim.warn(f'race: queue {q} PE{self.p}')
        self.win[f'{who}_q'].add(q)

    def flat(self, a):
        s = self.sim.spm_size
        if a < 0 or a >= 2 * s:
            raise IssFault(f'WINDOW PE{self.p} SPM {a}')
        return a

    def sq_pop_ok(self):
        return self.rd is not None and self.rd[1] > 0

    def sq_pop(self):
        a, n = self.rd
        v = self.sim.mem.r32(a)
        self.rd = (a + 4, n - 1)
        return v

    def sq_push(self, v):
        m = self.sim.mem
        if self.wr_left == 0:
            return
        if self.pack:
            if self.pk is None and self.wr_left == 1:
                m.w16(self.wr_addr, v)
                self.wr_left = 0
            elif self.pk is None:
                self.pk = v & M16
                self.wr_left -= 1
            else:
                m.w32(self.wr_addr, self.pk | (v & M16) << 16)
                self.wr_addr += 4
                self.wr_left -= 1
                self.pk = None
        else:
            m.w32(self.wr_addr, v)
            self.wr_addr += 4
            self.wr_left -= 1

    def link_out(self, v):
        self.sim.link(self.p + 1).append(v & M32)

    # ---- compute engine
    def comp_step(self):
        if not self.active:
            return False
        sim = self.sim
        w = sim.comp[self.cpc]
        s = [Slot(w & ((1 << 59) - 1)), Slot(w >> 59 & ((1 << 59) - 1))]
        loop, fwd, end = w >> 118 & 1, w >> 119 & 1, w >> 120 & 1
        if loop and self.repcnt == 0:
            self.advance(end)
            return True
        reads = s[0].reads() + s[1].reads()
        if A_SQ in reads and (A_SGW in reads or A_SGV in reads):
            raise IssFault(f'ILLEGAL_COMP SQ with gather PE{self.p}')
        if A_SIN in reads and not self.link:
            return False
        names = (A_SQ, A_SGW, A_SGV)
        if any(a in reads for a in names) and not self.sq_pop_ok():
            return False
        self.bundles += 1
        for a in reads:
            if a < 32:
                self.touch('b', 'rf', 'r', a)
        if A_SIN in reads:
            self.touch_q('b', 'link-in')
        if A_SQ in reads or A_SGW in reads or A_SGV in reads:
            self.touch_q('b', 'sq-read')
        pop = {}
        if A_SIN in reads:
            pop[A_SIN] = self.link.popleft()
        old_slast = self.slast
        if A_SQ in reads:
            pop[A_SQ] = self.sq_pop()
        if A_SGW in reads or A_SGV in reads:
            e = self.sq_pop()
            gf = next(x.fmt for x in s if A_SGW in x.reads() or A_SGV in x.reads())
            col, wt = e & M16, e >> 16 & M16
            if gf == I32:
                pop[A_SGW] = s32(wt << 16) >> 16 & M32
                pop[A_SGV] = self.spm_read(self.gbase + col, 'b')
            elif gf == I8:
                word = self.spm_read(self.gbase + (col >> 2), 'b')
                pop[A_SGW] = wt & 0xFF
                pop[A_SGV] = bytes4(word)[col & 3]
            else:
                word = self.spm_read(self.gbase + (col >> 1), 'b')
                pop[A_SGW] = wt
                pop[A_SGV] = (word >> 16 if col & 1 else word) & M16
        if A_SP0 in reads:
            pop[A_SP0] = self.spm_read(self.agu[0], 'b')
        if A_SP1 in reads:
            pop[A_SP1] = self.spm_read(self.agu[1], 'b')

        def rd(a):
            if a < 32:
                return self.rf[a]
            if a in pop:
                return pop[a]
            return {A_ZERO: 0, A_SLAST: old_slast, A_ACC0: self.accr[0], A_ACC1: self.accr[1], A_PEID: self.p}[a]

        km = sim.km
        fl = [0, 0, 0]
        z = [None, None]
        for u in (0, 1):
            x = s[u]
            if x.op2 == NOP:
                continue
            i = x.ins
            if x.op0 == MUL:
                if x.fmt == F16:
                    a, b = rd(i[0]), rd(i[1])
                    xv = fop(MUL, a & M16, b & M16, fl) | fop(MUL, a >> 16 & M16, b >> 16 & M16, fl) << 16
                else:
                    xv = alu(MUL, x.fmt, rd(i[0]), rd(i[1]), 0, 0, km, fl)
            elif x.op0 == MATCH:
                a, b = rd(i[0]), rd(i[1])
                if x.fmt == I32:
                    xv = s32(s16(sim.lut[8 * (a & 7) + (b & 7)])) & M32
                elif x.fmt == I8:
                    xv = join4(sim.lut[8 * (p & 7) + (q & 7)] for p, q in zip(bytes4(a), bytes4(b)))
                else:
                    xv = (sim.lut[8 * (a & 7) + (b & 7)] & M16) | (sim.lut[8 * (a >> 16 & 7) + (b >> 16 & 7)] & M16) << 16
            elif x.op0 == LOG2:
                a = rd(i[0]) & M32
                e = a.bit_length() - 1 if a else 0
                f = (a >> (e - 1)) & 1 if e > 0 else 0
                xv = s16(sim.lut[64 + (e * 2 + f)]) & M32
            elif x.op0 == LOGSUM:
                a = s32(rd(i[0]))
                xv = s16(sim.lut[128 + (0 if a < 0 else min(a >> km['ls'], 127))]) & M32
            elif x.op0 == NOP:
                xv = 0
            else:
                n = USES_A[x.op0]
                ops = [rd(i[k]) if k < n else 0 for k in range(4)]
                xv = alu(x.op0, x.fmt, ops[0], ops[1], ops[2], ops[3], km, fl)
            if x.op1 == ACC:
                yv = self.accr[u]
            elif x.op1 == NOP:
                yv = 0
            else:
                n = USES_B[x.op1]
                yv = alu(x.op1, x.fmt, rd(i[4]), rd(i[5]) if n > 1 else 0, 0, 0, km, fl)
            if x.op2 == HMAX:
                zv = hmax(x.fmt, yv, fl)
            elif x.op2 == PACK:
                zv = (xv & M16) | (yv & M16) << 16
            else:
                zv = alu(x.op2, x.fmt, xv, yv, 0, 0, km, fl)
            z[u] = zv & M32
        for k in range(3):
            sim.flags[k] |= fl[k]
        if loop and A_SIN in pop:
            self.slast = pop[A_SIN]
        if fwd and A_SIN in pop:
            self.link_out(pop[A_SIN])
            self.touch_q('b', 'link-out')
        st = [self.agu[0], self.agu[1]]
        for u in (0, 1):
            if z[u] is None:
                continue
            self.accr[u] = z[u]
            o = s[u].out
            self.th = ((self.th * 31 + z[u]) * 31 + o) & M32
            if o < 32:
                self.touch('b', 'rf', 'w', o)
                self.rf[o] = z[u]
            elif o == A_SIN:
                self.touch_q('b', 'link-out')
                self.link_out(z[u])
            elif o in (A_SP0, A_SP1):
                self.spm_write(st[o - A_SP0], z[u], 3, 'b')
            elif o == A_SQ:
                self.touch_q('b', 'sq-write')
                self.sq_push(z[u])
            elif o == A_SLAST:
                self.slast = z[u]
            elif o in (A_SW0, A_SW1):
                wp = self.wptr[o - A_SW0]
                lane = wp >> 16 & 1
                self.spm_write(wp & M16, (z[u] & M16) * 0x10001, 2 if lane else 1, 'b')
        wrs = [s[u].out for u in (0, 1) if z[u] is not None]
        for k, a in ((0, A_SP0), (1, A_SP1)):
            if a in reads or a in wrs:
                self.agu[k] = (self.agu[k] + self.stride[k]) & M16
        if loop:
            self.lrem = (self.lrem or self.repcnt) - 1
            if self.lrem == 0:
                if end:
                    self.trace.append(('T', self.th))
                self.advance(end)
        else:
            if end:
                self.trace.append(('T', self.th))
            self.advance(end)
        return True

    def advance(self, end):
        if end:
            self.blk -= 1
            if self.blk > 0:
                self.cpc = self.spc
            else:
                self.active = False
        else:
            self.cpc += 1

    def spm_read(self, a, who='c'):
        self.flat(a)
        self.touch(who, 'sp', 'r', a)
        if a not in self.spm:
            self.sim.warn(f'uninitialized SPM read PE{self.p} word {a}')
            return 0
        return self.spm[a]

    def spm_write(self, a, v, mask, who='c'):
        self.flat(a)
        self.touch(who, 'sp', 'w', a)
        o = self.spm.get(a, 0)
        if mask == 3:
            n = v
        elif mask == 1:
            n = (o & 0xFFFF0000) | (v & M16)
        else:
            n = (o & M16) | (v & 0xFFFF0000)
        self.spm[a] = n & M32


class Ctrl:
    """One control engine, PE or AC."""

    def __init__(self, sim, code, pe=None):
        self.sim, self.code, self.pe = sim, code, pe
        self.arf = pe.arf if pe else [0] * 16
        self.pc = 0
        self.rep = 0

    @property
    def halted(self):
        return self.pe.halted if self.pe else self.sim.ac_halted

    def step(self):
        if self.halted:
            return False
        sim, pe, arf = self.sim, self.pe, self.arf
        w = self.code[self.pc]
        slots = [w & M32, w >> 32]
        # availability pass: nothing changes unless the whole bundle can run
        vals = [None, None]
        for k, x in enumerate(slots):
            op = x >> 27
            if op == 5:
                ok, v = self.src(x, peek=True)
                if not ok or not self.dst_ok(x):
                    return False
                vals[k] = v
        op0 = slots[0] >> 27
        if not self.special_ok(op0, slots[0]):
            return False
        self.check_bundle(slots)
        pre = list(arf)
        wr = {}
        nextpc = self.pc + 1
        for k, x in enumerate(slots):
            op = x >> 27
            rd, rs1, rs2 = x >> 23 & 15, x >> 19 & 15, x >> 15 & 15
            i15 = x & 0x7FFF
            i15 = i15 - 0x8000 if i15 & 0x4000 else i15
            i16 = x & 0xFFFF
            if op == 0:
                wr[rd] = pre[rs1] + pre[rs2]
            elif op == 1:
                wr[rd] = pre[rs1] - pre[rs2]
            elif op == 2:
                wr[rd] = pre[rs1] + i15
            elif op == 3:
                wr[rd] = i16 << 16 | pre[rd] & M16
            elif op == 4:
                wr[rd] = i16 - 65536 if i16 & 0x8000 else i16
            elif op == 5:
                self.mv(x, pre, wr)
            elif op == 6:
                c = i16 if rd == 0 and i16 else pre[rd]
                if c == 0:
                    nextpc = self.pc + 2
                else:
                    self.rep = c + 1
            elif op in (8, 9, 10, 11):
                a, b = s32(pre[rs1]), s32(pre[rs2])
                if (op == 8 and a != b) or (op == 9 and a == b) or (op == 10 and a >= b) or (op == 11 and a < b):
                    nextpc = self.pc + i15
            elif op == 12:
                nextpc = self.pc + i15
            elif op == 13:
                self.do_cset(i16, pre)
            elif op == 15:
                if pe:
                    pe.halted = True
                else:
                    sim.ac_halted = True
            elif op == 14:
                pass
            elif op == 7:
                pe.win_reset()
            elif op == 17 or op == 18 or op == 20:
                pass
            elif op == 19:
                sim.pestart(i16)
            elif op == 21:
                sim.hsq.append(dict(hdr=(i16 & 1), hw=pre[5], addr=pre[6] & M32, cnt=pre[7] & M32))
                sim.ac_event(i16 & 1, pre[5], pre[6], pre[7])
            elif op == 22:
                sim.tsq.append(dict(addr=pre[8] & M32, cnt=pre[9] & M32, skip=pre[10] & M32))
                sim.ac_event(2, pre[8], pre[9], pre[10])
            elif op == 23:
                wr[rd] = pre[rs1] & pre[rs2]
            elif op == 24:
                wr[rd] = (pre[rs1] & M32) >> (i15 & 31)
            else:
                raise IssFault(f'ILLEGAL_CTRL op {op} pc {self.pc}')
        for r, v in wr.items():
            arf[r] = v & M32
        if self.rep > 1 and op0 != 6:
            self.rep -= 1
            if self.rep > 1:
                nextpc = self.pc
            else:
                self.rep = 0
        self.pc = nextpc
        return True

    def check_bundle(self, slots):
        """Spec 6.1 limits, as the RTL enforces them: a violation is ILLEGAL_CTRL."""
        mv = [x for x in slots if x >> 27 == 5]
        if len(mv) < 2:
            return
        src = [x >> 19 & 15 for x in mv]
        dst = [x >> 23 & 15 for x in mv]
        if src[0] == src[1] and src[0] in (4, 5, 10, 11):
            raise IssFault(f'ILLEGAL_CTRL two pops of locator {src[0]} pc {self.pc}')
        if dst[0] == dst[1] and dst[0] in (4, 5, 9, 11, 12):
            raise IssFault(f'ILLEGAL_CTRL two pushes to locator {dst[0]} pc {self.pc}')
        if (src[0] == 0 and src[1] == 0) or (dst[0] == 0 and dst[1] == 0):
            raise IssFault(f'ILLEGAL_CTRL two RF accesses pc {self.pc}')
        if 2 in (src[0], dst[0]) and 2 in (src[1], dst[1]):
            raise IssFault(f'ILLEGAL_CTRL two SPM accesses pc {self.pc}')

    def special_ok(self, op, x):
        sim, pe = self.sim, self.pe
        if op == 7:
            return not pe.active
        if op == 13:
            return not pe.active
        if op == 17:
            return sim.hs_idle() and sim.ts_idle()
        if op == 19:
            return all(p.halted for p in sim.pes)
        if op == 20:
            return all(p.halted and not p.active for p in sim.pes)
        return True

    def do_cset(self, pc, pre):
        pe = self.pe
        pe.win_reset()
        h = 0
        for r in range(8, 16):
            h = (h * 31 + (pre[r] & M32)) & M32
        pe.trace.append(('C', (h * 31 + pc) & M32))
        pe.cpc = pe.spc = pc
        pe.active = True
        pe.wptr = [pre[8], pre[9]]
        pe.blk = pre[10] or 1
        pe.repcnt = pre[11]
        pe.lrem = 0
        pe.agu = [pre[12] & M16, pre[13] & M16]
        pe.stride = [s16(pre[14]), s16(pre[14] >> 16)]
        pe.gbase = pre[15] & M16

    def addr(self, x, pre=None):
        pre = pre or self.arf
        off = x & 31
        off = off - 32 if off & 16 else off
        return (pre[x >> 15 & 15] + off) & M32

    def src(self, x, peek=False, pre=None):
        sim, pe = self.sim, self.pe
        loc = x >> 19 & 15
        rreg = x >> 9 & 63
        areg = x >> 15 & 15
        dst = x >> 23 & 15
        if loc == 0:
            if not peek:
                pe.touch('c', 'rf', 'r', rreg)
            return True, pe.rf[rreg]
        if loc == 1:
            i = (rreg & 15) if dst in (2, 3, 12) else areg
            return True, (pre or self.arf)[i]
        if loc == 2:
            return True, pe.spm_read(self.addr(x, pre), 'c') if not peek else 0
        if loc == 3:
            return True, s16(sim.lut[self.addr(x, pre)]) & M32
        if loc == 4:
            return (True, pe.link[0]) if pe.link else (False, 0)
        if loc == 5:
            return (pe.sq_pop_ok(), 0)
        if loc == 7:
            return True, pe.p if rreg == 0 else sim.n_pe
        if loc == 10:
            ok = sim.ts_idle() and bool(sim.link(sim.n_pe))
            return (ok, sim.link(sim.n_pe)[0] if ok else 0)
        if loc == 11:
            return (bool(sim.loopq), sim.loopq[0] if sim.loopq else 0)
        if loc == 12:
            return True, sim.mem.r32(self.addr(x, pre))
        if loc == 13:
            return True, sim.acsr_read(rreg)
        raise IssFault(f'ILLEGAL_CTRL src {loc}')

    def dst_ok(self, x):
        loc = x >> 23 & 15
        if loc == 9:
            return self.sim.hs_idle()
        return True

    def mv(self, x, pre, wr):
        sim, pe = self.sim, self.pe
        dst, srcl = x >> 23 & 15, x >> 19 & 15
        areg, rreg = x >> 15 & 15, x >> 9 & 63
        inc, half, fwd = x >> 8 & 1, x >> 6 & 3, x >> 5 & 1
        if srcl == 4:
            pe.touch_q('c', 'link-in')
            v = pe.link.popleft()
            if fwd:
                pe.touch_q('c', 'link-out')
                pe.link_out(v)
        elif srcl == 5:
            pe.touch_q('c', 'sq-read')
            v = pe.sq_pop()
        elif srcl == 10:
            v = sim.link(sim.n_pe).popleft()
        elif srcl == 11:
            v = sim.loopq.popleft()
        else:
            v = self.src(x, pre=pre)[1]
        if inc:
            wr[areg] = pre[areg] + 1
        if dst == 0:
            pe.touch('c', 'rf', 'w', rreg)
            pe.rf[rreg] = v & M32
        elif dst == 1:
            wr[(rreg & 15) if srcl in (2, 3, 12) else areg] = v
        elif dst == 2:
            mask = 3 if half == 0 else half
            pe.spm_write(self.addr(x, pre), (v & M32) if half == 0 else (v & M16) * 0x10001, mask, 'c')
        elif dst == 3:
            sim.lut[self.addr(x, pre)] = v & M16
        elif dst == 4:
            pe.touch_q('c', 'link-out')
            pe.link_out(v)
        elif dst == 5:
            pe.touch_q('c', 'sq-write')
            pe.sq_push(v & M32)
        elif dst == 6:
            if rreg == 0:
                pe.rd_base = v
            elif rreg == 1:
                pe.rd = (pe.rd_base, v)
            elif rreg == 2:
                pe.wr_base = v
            elif rreg == 3:
                pe.wr_addr, pe.wr_left, pe.pk = pe.wr_base, v, None
            elif rreg == 4:
                pe.pack = v & 1
        elif dst == 9:
            sim.link(0).append(v & M32)
        elif dst == 11:
            sim.loopq.append(v & M32)
        elif dst == 12:
            a = self.addr(x, pre)
            if half == 0:
                sim.mem.w32(a, v)
            else:
                sim.mem.w16(a + 2 * (half - 1), v)
        elif dst == 13:
            sim.acsr_write(rreg, v & M32)
        else:
            raise IssFault(f'ILLEGAL_CTRL dst {dst}')


class Sim:
    def __init__(self, mem, image, args, n_pe=16, spm_size=256):
        self.mem = mem
        self.n_pe = n_pe
        self.spm_size = spm_size
        self.args = args
        self.warnings = {}
        self.ac_trace = []
        h = struct.unpack_from('<8I', image, 0)
        assert h[0] == 0x474D5449
        km = h[1] >> 16
        self.km = dict(sat=km & 1, q=km >> 1 & 31, ls=km >> 6 & 15)
        n_ac, n_ct, n_co, n_lu = h[2:6]
        o = 32
        ac = [struct.unpack_from('<Q', image, o + 8 * i)[0] for i in range(n_ac)]
        o += -(-8 * n_ac // 16) * 16
        ct = [struct.unpack_from('<Q', image, o + 8 * i)[0] for i in range(n_ct)]
        o += -(-8 * n_ct // 16) * 16
        self.comp = [int.from_bytes(image[o + 16 * i:o + 16 * i + 16], 'little') for i in range(n_co)]
        o += 16 * n_co
        self.lut = [struct.unpack_from('<H', image, o + 2 * i)[0] for i in range(n_lu)] + [0] * (256 - n_lu)
        self.pes = [PE(self, p) for p in range(n_pe)]
        self.ctrls = [Ctrl(self, ct, pe) for pe in self.pes]
        self.ac = Ctrl(self, ac)
        self.ac_halted = False
        self.tail = deque()
        self.loopq = deque()
        self.hsq, self.tsq = deque(), deque()
        self.flags = [0, 0, 0]
        self.res = [0, 0, 0]
        self.linkcfg = 0
        self.steps = 0

    def warn(self, m):
        self.warnings[m] = self.warnings.get(m, 0) + 1

    def ac_event(self, a, b, c, d):
        """An HS or TS enqueue, hashed the way RTL with GMT_TRACE prints it."""
        h = 0
        for v in (a, b, c, d):
            h = (h * 31 + (v & M32)) & M32
        self.ac_trace.append(h)

    def link(self, i):
        return self.pes[i].link if i < self.n_pe else self.tail

    def hs_idle(self):
        return not self.hsq

    def ts_idle(self):
        return not self.tsq

    def pestart(self, pc):
        for c, p in zip(self.ctrls, self.pes):
            c.pc = pc
            c.rep = 0
            p.halted = False

    def acsr_read(self, r):
        if r < 7:
            return self.args[r]
        if r == 7:
            return self.n_pe
        if r == 8:
            return self.linkcfg
        if r == 12:
            return self.flags[0] | self.flags[1] << 1 | self.flags[2] << 2
        return 0

    def acsr_write(self, r, v):
        if r == 8:
            self.linkcfg = v & 3
        if 9 <= r <= 11:
            self.res[r - 9] = v

    def hs_step(self):
        if not self.hsq:
            return False
        d = self.hsq[0]
        if d['hdr']:
            self.link(0).append(d['hw'] & M32)
            d['hdr'] = 0
        else:
            n = d['cnt']
            for i in range(n):
                self.link(0).append(self.mem.r32(d['addr'] + 4 * i))
            self.hsq.popleft()
        return True

    def ts_step(self):
        if not self.tsq:
            return False
        d = self.tsq[0]
        t = self.tail
        moved = False
        while t and (d['skip'] or d['cnt']):
            v = t.popleft()
            moved = True
            if d['skip']:
                d['skip'] -= 1
            else:
                self.mem.w32(d['addr'], v)
                d['addr'] += 4
                d['cnt'] -= 1
        if not d['skip'] and not d['cnt']:
            self.tsq.popleft()
            moved = True
        return moved

    def run(self, max_steps=200000000):
        while not self.ac_halted:
            prog = False
            for _ in range(8):
                if self.ac.step():
                    prog = True
                else:
                    break
            prog |= self.hs_step()
            if self.linkcfg & 2 and self.tail:
                self.loopq.extend(self.tail)
                self.tail.clear()
                prog = True
            if self.linkcfg & 1 and self.loopq:
                self.link(0).extend(self.loopq)
                self.loopq.clear()
                prog = True
            for c, p in zip(self.ctrls, self.pes):
                for _ in range(64):
                    if not c.step():
                        break
                    prog = True
                for _ in range(64):
                    if not p.comp_step():
                        break
                    prog = True
            prog |= self.ts_step()
            self.steps += 1
            if not prog:
                raise IssFault('deadlock: no engine can step (ac pc %d)' % self.ac.pc)
            if self.steps > max_steps:
                raise IssFault('step limit')
        return self.res
