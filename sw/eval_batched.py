#!/usr/bin/env python3
"""Batched array throughput (spec/batched.md Section 6): the same independent items on 1 x N_PE
(MODE joined, N_CTX contexts interleaving, as today) and on N_SLICE x SL_PE (MODE split), at L2
latency 200 with no AXI stalls.

Items are sized as sw/eval.py sizes them for SL_PE PEs, so both modes do the same work: Nussinov
n = 256, Policy 1024 x 8 (F16) and 512 x 4 (I32) for 8 sweeps, BSW and PairHMM reference 4 * SL_PE
against query 256, POA 300 nodes against a sequence of 4 * SL_PE. Chain is left out: its lookback
grows with the chain length, so the two modes would run different work.

Every item is checked against golden in both modes.

Usage: GMT_EVAL_PE=64 sw/eval_batched.py [items, default 8] [kernel ...]
"""
import os, random, re, struct, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import eval as E
import rtl_run
from test_mt import check

PE = E.PE
N_CTX = int(os.environ.get('GMT_CTX', '2'))
N_SLICE = min(4, 8 // N_CTX) if PE >= 16 else 1   # gmt_pkg's default
SL = PE // N_SLICE
MEMSZ = 1 << 24
WIN = 0x100000
KINDS = ('nussinov', 'policy F16', 'policy I32', 'bsw', 'pairhmm', 'poa')


def run(kind, split, n_items):
    n_pe = SL if split else PE
    mem = bytearray(MEMSZ)
    rng = random.Random(4)   # same draws in both modes: the items do not depend on n_pe
    ts = []
    for i in range(n_items):
        t, _ = E.kernel_task(kind, mem, rng, n_pe, base=0x100000 + i * WIN, size=WIN, item_pe=SL)
        ts.append(t)
    sc = ['lat 200 200 0 1'] + (['csr 2c 1'] if split else []) + ['csr 8 1'] + \
         [f'csr 18 {t["desc"]:x}' for t in ts] + ['run 200000000']
    rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)], timeout=14400)
    m = bytearray(res[0])
    cyc = int((re.search(r'run done cycles=(\d+)', out) or [0, 0])[1])
    lat = [struct.unpack_from('<8I', m, t['status'])[4] for t in ts]
    probs = check(m, ts)
    assert rc == 0 and cyc and not probs, (kind, split, rc, probs[:2], out[-300:])
    return cyc, lat


def main():
    n_items = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    kinds = sys.argv[2:] or KINDS
    assert N_SLICE > 1, f'N_PE = {PE} builds one slice'
    print(f'{n_items} independent items at N_PE = {PE}, N_CTX = {N_CTX}, L2 latency 200. '
          f'Items sized for {SL} PEs. Ceiling = {N_SLICE} x (one item on {PE}) / (one item on {SL}).\n')
    rows = []
    for k in kinds:
        t0 = time.time()
        l64 = run(k, False, 1)[0]   # whole run, descriptor and image load included, as the batches are
        l16 = run(k, True, 1)[0]
        c64, _ = run(k, False, n_items)
        c16, _ = run(k, True, n_items)
        rows.append((k, l64, l16, c64, c16, f'{c64 / c16:.2f}x', f'{N_SLICE * l64 / l16:.2f}x'))
        print(f'<!-- {k}: {time.time() - t0:.0f} s -->', flush=True)
    E.table(['Kernel', f'One item, 1 x {PE}', f'One item, {N_SLICE} x {SL}', f'{n_items} items, 1 x {PE}',
             f'{n_items} items, {N_SLICE} x {SL}', 'Throughput gain', 'Ceiling'], rows)


if __name__ == '__main__':
    main()
