#!/usr/bin/env python3
"""Guards for failures that only cycle counts show: results stay correct, so functional tests pass.

HS prefetch (spec 8.6): Nussinov must barely slow down at L2 latency 200. Prefetch was dead once,
through a compare that was unsigned, and the slowdown was more than 2x.

Write path (spec 8.5): a Policy Evaluation sweep in steady state must not depend on L2 latency, since
its reads hit. The WCB could tip into a state where each store left as a burst of one word, and stay
there: about 12x per sweep, past a latency threshold, and only when AXI backed up.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import eval as E
import perf

LIMIT = 1.25

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pe', type=int, default=4)
    ap.add_argument('--n', type=int, default=128)
    a = ap.parse_args()
    perf.PE = a.pe
    fast = perf.nus(a.n, lat=1)
    slow = perf.nus(a.n, lat=200)
    ratio = slow / fast
    print(f'{"ok  " if ratio <= LIMIT else "FAIL"} slowdown at L2 latency 200: {ratio:.2f}x, limit {LIMIT}x')
    E.variant()
    S = 64 * a.pe

    def sweep(lat):
        return (E.policy_run('F16', S, 8, 8, lat=lat, pe=a.pe)[0] - E.policy_run('F16', S, 8, 4, lat=lat, pe=a.pe)[0]) / 4
    p_fast, p_slow = sweep(100), sweep(800)
    pr = p_slow / p_fast
    print(f'{"ok  " if pr <= LIMIT else "FAIL"} Policy sweep at L2 latency 800 vs 100: {p_slow:.0f} and {p_fast:.0f} cycles, {pr:.2f}x, limit {LIMIT}x')
    sys.exit(0 if ratio <= LIMIT and pr <= LIMIT else 1)
