#!/usr/bin/env python3
"""How busy is GenDP-MT's array when ONE thread (context) runs one kernel alone? (design repo at its checked-out commit)

Uses the design's own task builders (sw/eval.py kernel_task: same task sizes as its ctx/kernels evals) and its
hardware performance counters for context 0 (spec register table, lines ~1348-1352):
  RUN    = cycles the context owns the array
  STALL  = cycles it owns the array with NO bundle issued   -> idle % = STALL / cycles
  BUNDLES= compute bundles issued, summed over all PEs      -> compute util % = BUNDLES / (cycles x N_PE)
Cycles = the task's own cycle count from its status block (what the design's evals use).

Then, for every pair of kernels, an UPPER BOUND on the gain from running them on two contexts vs one after
another, assuming the second thread could fill every idle cycle of the first perfectly:
  serial = Ta + Tb ; best parallel >= max(Ta, Tb, busyA + busyB), busy = cycles - idle
  bound  = (Ta + Tb) / max(Ta, Tb, busyA + busyB)
Measured two-context gains (the design's ctx eval) should be <= these bounds.

usage: python3 gendpmt_util.py            (env GMT_PES="16 64", GMT_LATS="1 50 200 800")
"""
import os, sys, random, struct, itertools
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw'); os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E, rtl_run

KINDS = ('nussinov', 'policy F16', 'policy I32', 'bsw', 'pairhmm', 'chain', 'poa')
PES = [int(x) for x in os.environ.get('GMT_PES', '16 64').split()]
LATS = [int(x) for x in os.environ.get('GMT_LATS', '1 50 200 800').split()]

for pe in PES:
    for lat in LATS:
        print(f'\n## N_PE = {pe}, L2 latency = {lat} cycles, one context\n')
        print('| kernel | cycles | idle (no bundle issued) | compute util | switches |')
        print('|---|---|---|---|---|')
        res = {}
        for k in KINDS:
            rng = random.Random(4)
            mem = bytearray(E.MEMSZ)
            t, img = E.kernel_task(k, mem, rng, pe)
            sc = [f'lat {lat} {lat} 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000'] + E.perf_reads()
            rc, out, r = rtl_run.run(mem, pe, sc, [(t['status'], 32)], timeout=6000)
            st = struct.unpack('<8I', r[t['status']])
            if rc != 0 or st[0] not in (0, 1):
                print(f'| {k} | FAILED rc={rc} status={st[0]} | | | |', flush=True); continue
            c = E.counters(out); cyc = st[4]
            res[k] = (cyc, c['stall'])
            print(f'| {k} | {cyc} | {100 * c["stall"] / cyc:.1f}% | {100 * c["bundles"] / (cyc * pe):.1f}% | {c["switches"]} |', flush=True)
        print(f'\nUpper bound on two-context gain, N_PE = {pe}, L2 latency = {lat} (row kernel + column kernel):\n')
        ks = [k for k in KINDS if k in res]
        print('| | ' + ' | '.join(ks) + ' |'); print('|---' * (len(ks) + 1) + '|')
        for a in ks:
            row = []
            for b in ks:
                (ta, ia), (tb, ib) = res[a], res[b]
                row.append(f'{(ta + tb) / max(ta, tb, (ta - ia) + (tb - ib)):.3f}')
            print(f'| {a} | ' + ' | '.join(row) + ' |', flush=True)
