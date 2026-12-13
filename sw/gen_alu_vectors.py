#!/usr/bin/env python3
"""ALU, multiplier, and FP16 flag vectors for tb/icarus/tb_alu.sv (spec 14.1: ALUs per format).

Values come from the ISS functions, and FP16 flags from exact rational arithmetic, so the flags have
an oracle that does not share the RTL's rounding logic. One line per vector, hex fields:
kind op fmt sat q a b c d r flags. kind 0 ALU A, 1 ALU B, 2 ALU C, 3 integer MUL, 4 FP16 MUL.
"""
import random, struct, sys
from fractions import Fraction
import numpy as np
import gmt_iss as I

F16 = I.F16
SPECIAL = [0x0000, 0x8000, 0x0001, 0x8001, 0x03FF, 0x83FF, 0x0400, 0x8400, 0x3C00, 0xBC00, 0x7BFF, 0xFBFF, 0x7C00, 0xFC00,
           0x7E00, 0xFE00, 0x7C01, 0x7D00, 0xFC01, 0x3555, 0x0200, 0x2000, 0x1000]
INTS = [0, 1, -1, 0x7FFF, -0x8000, 0x7FFFFFFF, -0x80000000, 0xFFFF, 0x10000, 2, -2]
BYTES = [0x00, 0x01, 0xFF, 0x7F, 0x80, 0x81, 0xFE, 0x02, 0x40, 0xC0]


def f16_val(b):
    """Exact value of a finite binary16."""
    s = -1 if b & 0x8000 else 1
    e, f = b >> 10 & 31, b & 1023
    return s * (Fraction(f, 1024) * Fraction(1, 2 ** 14) if e == 0 else (1 + Fraction(f, 1024)) * Fraction(2) ** (e - 15))


def f_nan(b):
    return (b & 0x7C00) == 0x7C00 and (b & 0x3FF) != 0


def f_snan(b):
    return f_nan(b) and not b & 0x200


def f_inf(b):
    return (b & 0x7FFF) == 0x7C00


def flags_arith(op, a, b):
    """{UF, OF, NV} of ADD, SUB, MUL on one lane: 754 rules, tininess before rounding."""
    if f_nan(a) or f_nan(b):
        return 1 if f_snan(a) or f_snan(b) else 0
    if f_inf(a) or f_inf(b):
        if op == I.MUL:
            return 1 if (a & 0x7FFF) == 0 or (b & 0x7FFF) == 0 else 0
        bb = b ^ 0x8000 if op == I.SUB else b
        return 1 if f_inf(a) and f_inf(bb) and (a ^ bb) & 0x8000 else 0
    x, y = f16_val(a), f16_val(b)
    e = x * y if op == I.MUL else (x + y if op == I.ADD else x - y)
    fl = [0, 0, 0]
    r = I.fop(op, a, b, fl)
    if (r & 0x7FFF) == 0x7C00:
        return 2
    if e != 0 and abs(e) < Fraction(1, 2 ** 14) and f16_val(r) != e:
        return 4
    return 0


def word(rng, fmt):
    if fmt == F16:
        lane = lambda: rng.choice(SPECIAL) if rng.random() < 0.5 else rng.getrandbits(16)
        return lane() | lane() << 16
    if fmt == I.I8 and rng.random() < 0.5:
        return I.join4(rng.choice(BYTES) if rng.random() < 0.5 else rng.getrandbits(8) for _ in range(4))
    if rng.random() < 0.5:
        return rng.choice(INTS) & 0xFFFFFFFF
    return rng.getrandbits(32)


def alu_line(rng, pos):
    if pos == 0:
        ops = [I.ADD, I.SUB, I.CARRY, I.BORROW, I.MAX, I.MIN, I.LSH16, I.RSH16, I.COPY, I.CMPGT, I.CMPEQ, I.ABS]
    elif pos == 1:
        ops = [I.ADD, I.SUB, I.CARRY, I.BORROW, I.MAX, I.MIN, I.LSH16, I.RSH16, I.COPY, I.ABS]
    else:
        ops = [I.ADD, I.SUB, I.CARRY, I.BORROW, I.MAX, I.MIN, I.LSH16, I.RSH16, I.COPY, I.ABS, I.HMAX, I.PACK]
    op = rng.choice(ops)
    fmt = rng.choice([I.I32, I.I16, F16, I.I8])
    if fmt == F16 and op in (I.CARRY, I.BORROW):
        fmt = I.I16
    sat = rng.getrandbits(1)
    a, b, c, d = word(rng, fmt), word(rng, fmt), word(rng, fmt), word(rng, fmt)
    if rng.random() < 0.15:
        b = a                                        # equal operands: ties, zero differences
    fl = [0, 0, 0]
    km = dict(sat=sat, q=0, ls=0)
    if op == I.HMAX:
        r = I.hmax(fmt, b, fl)
    elif op == I.PACK:
        r = (a & 0xFFFF) | (b & 0xFFFF) << 16
    else:
        r = I.alu(op, fmt, a, b, c, d, km, fl) & 0xFFFFFFFF
    flag = fl[0]
    if fmt == F16 and op in (I.ADD, I.SUB):
        flag = flags_arith(op, a & 0xFFFF, b & 0xFFFF) | flags_arith(op, a >> 16, b >> 16)
    return f'{pos:x} {op:x} {fmt:x} {sat:x} 0 {a:x} {b:x} {c:x} {d:x} {r:x} {flag:x}'


def mul_line(rng):
    fmt = rng.choice([I.I32, I.I16, I.I8])
    sat, q = rng.getrandbits(1), rng.choice([0, 1, 4, 7, 8, 15, 16, 31])
    a, b = word(rng, fmt), word(rng, fmt)
    r = I.alu(I.MUL, fmt, a, b, 0, 0, dict(sat=sat, q=q, ls=0), [0, 0, 0]) & 0xFFFFFFFF
    return f'3 2 {fmt:x} {sat:x} {q:x} {a:x} {b:x} 0 0 {r:x} 0'


def fmul_line(rng):
    a, b = word(rng, F16) & 0xFFFF, word(rng, F16) & 0xFFFF
    fl = [0, 0, 0]
    r = I.fop(I.MUL, a, b, fl)
    return f'4 2 2 0 0 {a:x} {b:x} 0 0 {r:x} {flags_arith(I.MUL, a, b):x}'


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    rng = random.Random(1)
    with np.errstate(all='ignore'):
        for _ in range(n):
            for p in (0, 1, 2):
                print(alu_line(rng, p))
            print(mul_line(rng))
            print(fmul_line(rng))


if __name__ == '__main__':
    main()
