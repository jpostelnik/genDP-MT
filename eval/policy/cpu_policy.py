#!/usr/bin/env python3
"""Policy Evaluation CPU baseline on the problems of report section 8 (same generator as the design's sw/eval.py policy_run:
numpy RandomState(S + D), idx = randint(0, S, (S, D)), w = 0.9 / D, R = rand(S)). Writes each problem to a text file, builds
cpu_policy.c (gcc -O3 -march=native -fopenmp), runs it with 1, 4, 16 and 32 threads (K sweeps, best of 7), and checks its
final V: float32 against a float64 reference after the same K sweeps (sum of V within 1e-3 relative); fixed point exactly
against a Python model of the same integer arithmetic (16 fraction bits, weights and rewards truncated, product sum >> 16).
Accelerator columns: GenDP-MT 64-PE and GenDP chip lower-bound cycles per sweep (gendpmt_policy.md N_PE=64, RUN 0038-0041;
policy/gendp_bound_chip.txt, RUN 0103) converted at an assumed 2 GHz.
usage: python3 cpu_policy.py   (output: cpu_policy.md)
"""
import os, re, subprocess, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
PROBS = [(256, 4), (512, 4), (1024, 4), (1024, 8)]
K = 20000
subprocess.run('gcc -O3 -march=native -fopenmp cpu_policy.c -o cpu_policy', shell=True, check=True)
mt = {}
sec = open('../gendpmt_policy.md').read().split('## N_PE=64')[1].split('## N_PE=')[0]
for fmt, S, D, c in re.findall(r'^\| (F16|I32) \| (\d+) \| (\d+) \| (\d+) \|', sec, re.M):
    mt[(fmt, int(S), int(D))] = int(c)
out = ['| problem | CPU threads | float32 ns/sweep | fixed32 ns/sweep | reference check |', '|---|---|---|---|---|']
best = {}
for S, D in PROBS:
    r = np.random.RandomState(S + D)
    idx = r.randint(0, S, size=(S, D)); R = r.rand(S)
    fn = f'policy_S{S}_D{D}.txt'
    with open(fn, 'w') as f:
        f.write(f'{S} {D}\n')
        for s in range(S):
            f.write(f'{R[s]:.9g} ' + ' '.join(map(str, idx[s])) + f' {0.9 / D:.9g}\n')
    V = np.zeros(S)
    for _ in range(K): V = R + (0.9 / D) * V[idx].sum(1)
    Ri = (R.astype(np.float32) * np.float32(65536)).astype(np.int64); wi = int(np.float32(np.float32(0.9 / D) * np.float32(65536)))
    Vi = np.zeros(S, dtype=np.int64)
    for _ in range(K): Vi = Ri + ((wi * Vi[idx]).sum(1) >> 16)
    vsum_i = Vi.sum() / 65536.0
    for T in (1, 4, 16, 32):
        o = subprocess.run(['./cpu_policy', fn, str(T), str(K)], capture_output=True, text=True, check=True).stdout
        nf, ni, sf, si = map(float, re.search(r'float32 ([\d.]+) ns/sweep\s+fixed32 ([\d.]+) ns/sweep\s+sumV_float ([\d.-]+) sumV_fixed ([\d.-]+)', o).groups())
        ok = abs(sf - V.sum()) <= 1e-3 * abs(V.sum()) and abs(si - vsum_i) <= 1e-5
        out.append(f'| {S} states, {D} nonzeros/row | {T} | {nf:.0f} | {ni:.0f} | {"OK" if ok else "MISMATCH"} (float sum V {sf:.3f} vs {V.sum():.3f}; fixed {si:.6f} vs {vsum_i:.6f}) |')
        best[(S, D)] = min(best.get((S, D), (1e30, 1e30))[0], nf), min(best.get((S, D), (1e30, 1e30))[1], ni)
out += ['', 'Best CPU time vs accelerators (ns per sweep; accelerators at an assumed 2 GHz):', '',
        '| problem | CPU best float32 | CPU best fixed32 | GenDP-MT 64 PEs (F16 / I32 as measured) | GenDP chip lower bound |', '|---|---|---|---|---|']
gb = {}
for l in open('gendp_bound_chip.txt'):
    m = re.match(r'(I32|F16)\s+(\d+)\s+(\d+)\s*\|\s*(\d+)', l)
    if m: gb[(int(m.group(2)), int(m.group(3)))] = int(m.group(4))
for S, D in PROBS:
    m_ = [f'{fmt} {mt[(fmt, S, D)] / 2:.0f}' for fmt in ('F16', 'I32') if (fmt, S, D) in mt]
    out.append(f'| {S} states, {D} nonzeros/row | {best[(S, D)][0]:.0f} | {best[(S, D)][1]:.0f} | {", ".join(m_) or "-"} | '
               + (f'{gb[(S, D)] / 2:.0f} |' if (S, D) in gb else 'n/a (does not fit) |'))
open('cpu_policy.md', 'w').write('\n'.join(out) + '\n'); print('\n'.join(out))
