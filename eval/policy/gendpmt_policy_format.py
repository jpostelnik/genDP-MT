#!/usr/bin/env python3
"""Policy Evaluation ablation step: number format at the SAME problem size (design's own policy_run: random sparse
matrix seeded by S+D, weights 0.9/D, 8 vs 4 sweeps -> steady-state cycles per sweep = (c8 - c4) / 4; results golden-exact,
policy_run asserts it). Formats: F16 and I16 (2 values per 32-bit word) vs I32 (1 per word).
usage: python3 gendpmt_policy_format.py  (env GMT_PES="16 64", GMT_LATS="1 200", GMT_SD="256x4 256x8 512x4 512x8")
"""
import os, sys
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw'); os.chdir('/mnt/r/code/570/570_gendb_addition/sw')
import eval as E
PES = [int(x) for x in os.environ.get('GMT_PES', '16 64').split()]
LATS = [int(x) for x in os.environ.get('GMT_LATS', '1 200').split()]
SD = [tuple(int(v) for v in x.split('x')) for x in os.environ.get('GMT_SD', '256x4 256x8 512x4 512x8').split()]
print('| N_PE | L2 lat | states | D | format | cycles/sweep | vs F16 | nonzeros/cycle |')
print('|---|---|---|---|---|---|---|---|')
for pe in PES:
    for lat in LATS:
        for S, D in SD:
            base = None
            for fmt in ('F16', 'I16', 'I32'):
                try:
                    a, _ = E.policy_run(fmt, S, D, 4, lat=lat, pe=pe); b, _ = E.policy_run(fmt, S, D, 8, lat=lat, pe=pe)
                except AssertionError as e:
                    print(f'| {pe} | {lat} | {S} | {D} | {fmt} | FAILED {str(e)[:60]} | | |', flush=True); continue
                cps = (b - a) / 4
                base = base or cps
                print(f'| {pe} | {lat} | {S} | {D} | {fmt} | {cps:.0f} | {base / cps:.2f}x | {S * D / cps:.2f} |', flush=True)
