#!/usr/bin/env python3
"""Nussinov and Policy Evaluation (evaluation_report.md sections 4 and 8) on the batched design (rtl/batched): 8 independent
tasks per case, run on one joined 64-PE array (one task at a time: GenDP-MT as first evaluated, same build), on 4 x 16 and on
8 x 8 (one task per array at a time). One thread context per array. Every result checked against the design's golden model.

Timing as in batched/gendp_workloads_batched.py: each task's own run counter (setup excluded), chip time = sum / number of arrays.
  Nussinov: the sizes of evaluation_report.md Table 4.1 (random n = 64, 128, 254, 256; real RNAs tRNA_76, 5S_rRNA_120,
            RNaseP_bact_a_350; random: 8 different sequences of length n; real: the same RNA 8 times, cycles depend only on n,
            RUN 0111). I16 kernel, L = 3, as the design's sweep. Reported: add-max operations per cycle per PE for the chip,
            n(n^2-1)/6 per RNA.
  Policy:   the problems of Table 8.1 (I32 512 x 4, F16 256 x 4, F16 1024 x 4, F16 1024 x 8), 8 problems per case (seeds S+D+i),
            run for 4 and 8 sweeps; cycles per sweep per problem on the chip from the 8-sweep run (see the printed note).
usage: GMT_ROOT=<rtl/batched checkout> python3 new_kernels_batched.py nussinov|policy   (env GMT_LATS="1 200", GMT_JOBS,
       GMT_MODES="joined 4x16 8x8", GMT_CASES="<case indices>", GMT_RAW=1 prints every task's run counter)
"""
import os, sys, struct, re
from multiprocessing import Pool
import numpy as np
ROOT = os.environ.get('GMT_ROOT', '/mnt/r/code/570/wt_batched')
sys.path.insert(0, f'{ROOT}/sw'); os.chdir(f'{ROOT}/sw')
os.environ.setdefault('GMT_CTX', '1')
import random
import gmt_cases as C, rtl_run
from test_mt import check

KIND = sys.argv[1]
PE, MEMSZ, WIN, NT = 64, 1 << 24, 0x100000, 8
LATS = [int(v) for v in os.environ.get('GMT_LATS', '1 200').split()]
MODES = os.environ.get('GMT_MODES', 'joined 4x16 8x8').split()
SEQ = '/mnt/r/code/570/eval/nussinov/seqs'
NUS = [('random, n = 64', 64), ('random, n = 128', 128), ('random, n = 254', 254), ('random, n = 256', 256),
       ('tRNA_76 (real RNA), n = 76', 'rfam_tRNA_76'), ('5S_rRNA_120 (real RNA), n = 120', 'rfam_5S_rRNA_120'),
       ('RNaseP_bact_a_350 (real RNA), n = 350', 'rfam_RNaseP_bact_a_350')]
POL = [('I32', 512, 4), ('F16', 256, 4), ('F16', 1024, 4), ('F16', 1024, 8)]
SL = {'joined': 64, '4x16': 16, '8x8': 8}
VAR = {'joined': ('', ''), '4x16': ('', ''), '8x8': ('s8', '-DGMT_N_SLICE=8')}


def seqs(case):
    name, v = case
    if isinstance(v, int):
        rng = random.Random(v)
        return [''.join(rng.choice('ACGU') for _ in range(v)) for _ in range(NT)]
    s = open(f'{SEQ}/{v}.txt').read().strip()
    return [s] * NT


def build_tasks(mem, case, n_pe, sweeps):
    ts = []
    if KIND == 'nussinov':
        img = C.image_nussinov('I16'); mem[0x1000:0x1000 + len(img)] = img
        for i, s in enumerate(seqs(case)):
            ts.append(C.nussinov_task(mem, 0x100000 + i * WIN, WIN, s, 3, n_pe, 0x1000, len(img), 'I16'))
    else:
        fmt, S, D = case
        img = C.image_policy(fmt); mem[0x1000:0x1000 + len(img)] = img
        for i in range(NT):
            r = np.random.RandomState(S + D + i)
            idx = r.randint(0, S, size=(S, D))
            ts.append(C.policy_setup(mem, 0x100000 + i * WIN, WIN, fmt, idx, np.full((S, D), 0.9 / D), r.rand(S), 0, sweeps,
                                     n_pe, 0x1000, len(img)))
    return ts


def one(job):
    ci, mode, lat, sweeps = job
    case = (NUS if KIND == 'nussinov' else POL)[ci]
    os.environ['GMT_VAR'], os.environ['GMT_DEFS'] = VAR[mode]
    mem = bytearray(MEMSZ)
    ts = build_tasks(mem, case, SL[mode], sweeps)
    sc = [f'lat {lat} {lat} 0 1'] + (['csr 2c 1'] if mode != 'joined' else []) + ['csr 8 1'] + \
         [f'csr 18 {t["desc"]:x}' for t in ts] + ['run 400000000']
    rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)], timeout=14400)
    m = bytearray(res[0])
    probs = check(m, ts) if rc == 0 else [f'rc={rc} {out[-200:]}']
    run = [struct.unpack_from('<8I', m, t['status']) for t in ts]
    return job, [st[4] | st[5] << 32 for st in run], probs


if __name__ == '__main__':
    for mode in MODES:
        os.environ['GMT_VAR'], os.environ['GMT_DEFS'] = VAR[mode]
        rtl_run.simbin(PE, 1)
    cases = [int(c) for c in os.environ['GMT_CASES'].split()] if 'GMT_CASES' in os.environ else range(len(NUS if KIND == 'nussinov' else POL))
    sw = (0,) if KIND == 'nussinov' else (4, 8)
    jobs = [(c, mo, la, s) for c in cases for mo in MODES for la in LATS for s in sw]
    with Pool(int(os.environ.get('GMT_JOBS', '24'))) as p:
        res = {j: (cy, pr) for j, cy, pr in p.map(one, jobs, chunksize=1)}
    nbad = sum(1 for v in res.values() if v[1])
    if os.environ.get('GMT_RAW'):
        for j in sorted(res): print('RAW', j, res[j][0], sum(res[j][0]))
    arrays = {'joined': 1, '4x16': 4, '8x8': 8}
    print(f'{KIND} on the batched design ({ROOT}), 1 context per array, {NT} independent tasks per case, modes {MODES}. '
          f'Every result checked against the golden model. Cases with a wrong result or failure: {nbad}')
    for j, v in res.items():
        if v[1]: print('  BAD', j, v[1][:2])
    if KIND == 'nussinov':
        print('\nAdd-max operations per cycle per PE for the whole 64-PE chip (chip cycles = sum of task run counters / arrays).\n')
        print('| input | L2 latency | ' + ' | '.join(f'{m}: chip cycles | {m}: add-max/cycle/PE' for m in MODES) + ' |')
        print('|---|---|' + '---|---|' * len(MODES))
        for c in cases:
            name, v = NUS[c]; n = len(seqs(NUS[c])[0]); ops = NT * n * (n * n - 1) // 6
            for la in LATS:
                cells = []
                for mo in MODES:
                    chip = sum(res[(c, mo, la, 0)][0]) / arrays[mo]
                    cells += [f'{chip:.0f}', f'{ops / chip / PE:.2f}']
                print(f'| {name} | {la} | ' + ' | '.join(cells) + ' |')
    else:
        print('\nCycles per sweep per problem for the whole chip, from the whole 8-sweep run: sum of the 8-sweep task run counters, '
              'divided by the number of arrays, by the number of problems and by 8 (lower is better). Includes the first sweep\'s fill. '
              'The steady-state difference (c8 - c4) / 4 of evaluation_report.md section 8 is not used: with independent arrays the '
              'tasks share the L1 and one task\'s counter varies by up to 4x between runs (GMT_RAW), so the difference is noise. '
              'Also given: (c8 - c4) / 4 for the joined array, steady to 1 %.\n')
        print('| problem | L2 latency | ' + ' | '.join(f'{m}' for m in MODES) + ' | joined, (c8 - c4) / 4 |')
        print('|---|---|' + '---|' * len(MODES) + '---|')
        for c in cases:
            fmt, S, D = POL[c]
            for la in LATS:
                cells = [f'{sum(res[(c, mo, la, 8)][0]) / arrays[mo] / NT / 8:.0f}' for mo in MODES]
                if 'joined' in MODES:
                    cells.append(f"{sum((b - a) / 4 for a, b in zip(res[(c, 'joined', la, 4)][0], res[(c, 'joined', la, 8)][0])) / NT:.0f}")
                print(f'| {fmt}, {S} states, {D} nonzeros/row | {la} | ' + ' | '.join(cells) + ' |')
