#!/usr/bin/env python3
"""I8x4 lanes in the ISS against NumPy int8 (spec 4.1, 4.3, 5.4).

gen_alu_vectors.py takes the ISS as the oracle for the RTL, so an ISS that misreads I8x4 would pass
there. This checks the ISS's I8x4 path against arithmetic written independently: NumPy int8 and
int16 arrays, lane k = bits [8k+7:8k], wrapping by NumPy's own casts and saturating by np.clip.
"""
import random, sys
import numpy as np
import gmt_iss as I


def lanes(w):
    return np.frombuffer(int(w).to_bytes(4, 'little'), dtype=np.int8).astype(np.int64)


def word(v):
    return int.from_bytes(np.asarray(v, dtype=np.int64).astype(np.int8).tobytes(), 'little')


def fit(v, sat):
    v = np.asarray(v, dtype=np.int64)
    return np.clip(v, -128, 127) if sat else v.astype(np.int8).astype(np.int64)


def oracle(op, a, b, c, d, sat, q):
    x, y = lanes(a), lanes(b)
    u, v = x & 0xFF, y & 0xFF
    if op == I.ADD:
        return word(fit(x + y, sat))
    if op == I.SUB:
        return word(fit(x - y, sat))
    if op == I.MUL:
        p = x * y
        if q:
            p = (p + (1 << (q - 1))) >> q          # NumPy >> on int64 is arithmetic
        return word(fit(p, sat))
    if op == I.MAX:
        return word(np.maximum(x, y))
    if op == I.MIN:
        return word(np.minimum(x, y))
    if op == I.ABS:
        return word(fit(np.abs(x), sat))
    if op == I.CARRY:
        return word((u + v) >> 8)
    if op == I.BORROW:
        return word((u < v).astype(np.int64))
    if op in (I.CMPGT, I.CMPEQ):
        t = (x > y) if op == I.CMPGT else (x == y)
        return word(np.where(t, lanes(c), lanes(d)))
    raise ValueError(op)


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200000
    rng = random.Random(7)
    edge = [0x00, 0x01, 0x7F, 0x80, 0x81, 0xFF]
    ops = [I.ADD, I.SUB, I.MUL, I.MAX, I.MIN, I.ABS, I.CARRY, I.BORROW, I.CMPGT, I.CMPEQ]
    bad = 0
    for i in range(n):
        w = [sum((rng.choice(edge) if rng.random() < 0.3 else rng.getrandbits(8)) << (8 * k) for k in range(4))
             for _ in range(4)]
        op, sat, q = rng.choice(ops), rng.getrandbits(1), rng.choice([0, 1, 3, 7, 8, 14, 15, 16, 31])
        got = I.alu(op, I.I8, *w, dict(sat=sat, q=q, ls=0), [0, 0, 0]) & I.M32
        want = oracle(op, *w, sat, q)
        if got != want:
            bad += 1
            if bad <= 8:
                print(f'op {op} sat {sat} q {q} a {w[0]:08x} b {w[1]:08x}: iss {got:08x} numpy {want:08x}')
    # HMAX, MATCH lane order
    for _ in range(n // 10):
        y = rng.getrandbits(32)
        m = int(lanes(y).max())
        if I.hmax(I.I8, y, [0, 0, 0]) != word([m] * 4):
            bad += 1
    print(f'{n} I8x4 ALU vectors + {n // 10} HMAX vs NumPy int8: {bad} mismatches')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
