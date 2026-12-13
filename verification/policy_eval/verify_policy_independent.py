#!/usr/bin/env python3
"""Verification of the policy evaluation golden models (floating point and fixed point) via hand worked examples, 
analytical solutions, and the iterative approach.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
from pathlib import Path
import random
import struct
import sys

import numpy as np


def load_golden(repo: Path):
    sys.path.insert(0, str(repo / 'sw'))
    import golden
    return golden


def solve_bellman(indices, weights, rewards):
    #Solve (I - W)V=R from the Bellman equations using linear algebra
    count, degree = indices.shape
    a = np.eye(count, dtype=np.float64)
    for s in range(count):
        for d in range(degree):
            a[s, int(indices[s, d])] -= float(weights[s, d])
    return np.linalg.solve(a, np.asarray(rewards, dtype=np.float64))


def fp16_bits(value):
    return int.from_bytes(np.float16(value).tobytes(), 'little')


def fp16_from_bits(bits):
    return np.frombuffer(struct.pack('<H', bits), dtype=np.float16)[0]


def independent_f16(indices, weights, rewards, threshold_bits, max_sweeps):
    n, deg = indices.shape
    old = [np.float16(0)] * n
    half_weights = [[np.float16(weights[s, d]) for d in range(deg)] for s in range(n)]
    half_reward = [np.float16(x) for x in rewards]
    for sweep in range(1, max_sweeps + 1):
        new = []
        for s in range(n):
            acc = half_reward[s]
            for d in range(deg):
                product = np.float16(half_weights[s][d] * old[int(indices[s, d])])
                acc = np.float16(acc + product)
            new.append(acc)
        delta = max((float(np.float16(abs(np.float16(new[s] - old[s]))))
                     for s in range(n)), default=0.0)
        delta_bits = fp16_bits(delta)
        old = new
        if delta_bits < threshold_bits or sweep == max_sweeps:
            return [fp16_bits(x) for x in old], sweep, delta_bits
    raise AssertionError('unreachable')


def clip_signed(x, bits):
    return min((1 << (bits - 1)) - 1, max(-(1 << (bits - 1)), int(x)))


def independent_fixed(indices, weights_q15, rewards_q, threshold, max_sweeps, bits):
    n, deg = indices.shape
    old = [0] * n
    for sweep in range(1, max_sweeps + 1):
        new = []
        delta = 0
        for s in range(n):
            acc = int(rewards_q[s])
            for d in range(deg):
                p = Fraction(int(weights_q15[s, d]) * old[int(indices[s, d])], 1 << 15)
                rounded = (p + Fraction(1, 2)).numerator // (p + Fraction(1, 2)).denominator
                acc = clip_signed(acc + clip_signed(rounded, bits), bits)
            new.append(acc)
            diff = clip_signed(acc - old[s], bits)
            delta = max(delta, clip_signed(abs(diff), bits))
        old = new
        if delta < threshold or sweep == max_sweeps:
            return old, sweep, delta
    raise AssertionError('unreachable')


def random_mdp(rng, n, deg):
    ids = np.array([[rng.randrange(n) for _ in range(deg)] for _ in range(n)], dtype=np.int64)
    gamma = rng.choice([0.0, 0.25, 0.5, 0.75, 0.875])
    weights = np.zeros((n, deg), dtype=np.float64)
    for s in range(n):
        weights[s] = gamma * np.array([1.0 / deg] * deg)
    rewards = np.array([rng.choice([-2.0, -1.0, -0.5, 0.0, 0.25, 1.0, 2.0]) for _ in range(n)])
    return ids, weights, rewards, gamma


def check_float(golden, ids, weights, rewards, threshold_bits, kmax, label):
    expect = independent_f16(ids, weights, rewards, threshold_bits, kmax)
    actual_v, actual_k, actual_delta = golden.policy_f16(ids, weights, rewards, threshold_bits, kmax)
    actual = ([fp16_bits(v) for v in actual_v], actual_k, actual_delta)
    assert actual == expect, f'FP16 mismatch in {label}: actual={actual} expected={expect}'


def check_fixed(golden, ids, wq, rq, threshold, kmax, bits, label):
    expect = independent_fixed(ids, wq, rq, threshold, kmax, bits)
    actual_v, actual_k, actual_delta = golden.policy_fix(ids, wq, rq, threshold, kmax, bits)
    actual = (list(actual_v), actual_k, actual_delta)
    assert actual == expect, f'I{bits} mismatch in {label}: actual={actual} expected={expect}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[2],
                    help='Path to GenDP-MT repository (containing sw/golden.py)')
    args = ap.parse_args()
    golden = load_golden(args.repo.resolve())

    ids = np.array([[1], [0]], dtype=np.int64)
    w = np.array([[0.5], [0.5]])
    r = np.array([1.0, 0.0])
    np.testing.assert_allclose(solve_bellman(ids, w, r), [4 / 3, 2 / 3], atol=1e-14)
    check_float(golden, ids, w, r, 0, 4, 'hand two state FP16')

    expected_after_four = [fp16_bits(1.25), fp16_bits(0.625)]
    assert independent_f16(ids, w, r, 0, 4)[0] == expected_after_four
    for bits, scale in [(16, 256), (32, 65536)]:
        wq = np.array([[16384], [16384]])
        rq = [scale, 0]
        check_fixed(golden, ids, wq, rq, 0, 4, bits, 'hand two state fixed')
        assert independent_fixed(ids, wq, rq, 0, 4, bits)[0] == [int(1.25*scale), int(0.625*scale)]

    ids2 = np.array([[0], [1]], dtype=np.int64)
    w2 = np.zeros((2, 1))
    r2 = np.array([2.0, -1.0])
    np.testing.assert_array_equal(solve_bellman(ids2, w2, r2), r2)
    check_float(golden, ids2, w2, r2, fp16_bits(0.125), 10, 'zero weights')
    for bits, scale in [(16, 256), (32, 65536)]:
        check_fixed(golden, ids2, np.zeros((2, 1), dtype=int),
                    [2*scale, -scale], scale//8, 10, bits, 'zero weights')
    print('Hand derived Bellman and finite sweep examples: PASS (2 scenarios, 3 formats each)')

    rng = random.Random(570)
    math_cases = 0
    math_vs_golden_cases = 0
    worst_f16_error = 0.0
    float_cases = 0
    fixed_cases = 0
    for trial in range(120):
        n = rng.randint(1, 6)
        deg = rng.randint(1, 4)
        ids, w, r, gamma = random_mdp(rng, n, deg)
        exact = solve_bellman(ids, w, r)
        approx = np.zeros(n, dtype=np.float64)
        for _ in range(240):
            nxt = r.copy()
            for s in range(n):
                for d in range(deg):
                    nxt[s] += w[s, d] * approx[ids[s, d]]
            approx = nxt
        np.testing.assert_allclose(approx, exact, rtol=1e-10, atol=1e-10)
        math_cases += 1

        converged, _, _ = golden.policy_f16(ids, w, r, 0, 160)
        err = float(np.max(np.abs(converged.astype(np.float64) - exact)))
        worst_f16_error = max(worst_f16_error, err)
        assert err < 0.25, (
            f'FP16 differs substantially from analytic solution at case {trial}: '
            f'max absolute error {err:.4f}, gamma={gamma}'
        )
        math_vs_golden_cases += 1

        kmax = rng.randint(1, 10)
        theta = rng.choice([0, fp16_bits(0.25), fp16_bits(1.0), fp16_bits(4.0)])
        check_float(golden, ids, w, r, theta, kmax, f'random case {trial}')
        float_cases += 1
        for bits, scale in [(16, 256), (32, 65536)]:
            wq = np.rint(w * 32768).astype(np.int64)
            wq = np.clip(wq, -32768, 32767)
            rq = [int(round(x * scale)) for x in r]
            thr = rng.choice([0, 1, scale // 4, scale])
            check_fixed(golden, ids, wq, rq, thr, kmax, bits, f'random case {trial}')
            fixed_cases += 1

    ids = np.array([[0, 0], [1, 0]], dtype=np.int64)
    wq = np.array([[32767, -16384], [-32768, 32767]], dtype=np.int64)
    for bits in (16, 32):
        limit = (1 << (bits-1))-1
        check_fixed(golden, ids, wq, [limit, -limit], 0, 5, bits, 'saturation stress')
        fixed_cases += 1

    print(f'mathematical checks: {math_cases} PASS')
    print(f'Golden FP16 vs analytic solution: {math_vs_golden_cases} PASS, '
          f'worst absolute error {worst_f16_error:.6g} (limit 0.25)')
    print(f'FP16 bit exact finite sweep checks: {float_cases + 2} PASS')
    print(f'Fixed point finite sweep checks (I16/I32): {fixed_cases + 4} PASS')
    print('ALL POLICY EVALUATION CHECKS PASSED')


if __name__ == '__main__':
    main()
