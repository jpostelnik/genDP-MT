#!/usr/bin/env python3
"""Nussinov cycles on the GenDP-MT RTL (Verilator), using the design's own sw/eval.py helper.

Same as the design's `eval.py` Nussinov runs (I16, random ACGU sequence seeded by n, L=3), but swept over
n and N_PE so it lines up with the plain-GenDP model in sweep_cpw.txt.
usage: python3 gendpmt_rtl_sweep.py   (from anywhere)
"""
import os, sys, time
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw')
os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E

print('| n | N_PE | L2 latency | cycles | MACs | MACs/cycle | MACs/cycle/PE | util (of 4/PE) | wall s |')
print('|---|---|---|---|---|---|---|---|---|')
for pe in [int(x) for x in os.environ.get("GMT_PES", "4 16").split()]:   # GMT_PES="64" to run other sizes
    for n in (64, 128, 256, 510):
        for lat in (1, 200):
            t0 = time.time()
            c, ctr = E.nussinov_run(n, lat, pe)
            m = E.macs(n)
            print(f'| {n} | {pe} | {lat} | {c} | {m} | {m/c:.2f} | {m/c/pe:.2f} | {100*m/(c*4*pe):.1f}% | {time.time()-t0:.0f} |', flush=True)
