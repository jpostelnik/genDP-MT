#!/usr/bin/env python3
"""Python model of GenDP's PairHMM, exactly as GenDP's simulator computes it, checked against GenDP's golden output.
Sources (read from GenDP's code, not retyped): quality tables QUAL2PROB_TABLE / QUAL2ERROR_DIV3_TABLE and logSumTable
(gendp/compute_unit_32.cpp, gendp/alu_32.cpp), match_score_phmm (compute_unit_32.h), XX/GM (phmm.h), the cell recurrence
(kernel/PairHMM/src/pairhmm_scalarimpl.h accelerator()), the row-0 value init = Upper_LOG2_accurate(2^127 / hl) computed by
GenDP's own C function (gendp_phmm_init, built from the same lines of phmm.cpp). Input: GenDP's simulator input file.
usage: python3 phmm_gendp_model.py N   (checks the first N records)
"""
import re, sys, subprocess, os
G = '/mnt/r/code/570/GenDP/gendp'
src = open(f'{G}/compute_unit_32.cpp').read()
Q2P = {int(i): int(v) for i, v in re.findall(r'QUAL2PROB_TABLE\[(\d+)\] = (-?\d+);', src)}
Q2E = {int(i): int(v) for i, v in re.findall(r'QUAL2ERROR_DIV3_TABLE\[(\d+)\] = (-?\d+);', src)}
LS = {int(i): int(v, 2) for i, v in re.findall(r'logSumTable\[(\d+)\] = 0b([01]+);', open(f'{G}/alu_32.cpp').read())}
hdr = open(f'{G}/compute_unit_32.h').read()
MS = [[int(x) for x in row.split(',')] for row in re.findall(r'\{([-\d, ]+)\}', hdr[hdr.index('match_score_phmm'):][:400])][:5]
XX = int(re.search(r'PHMM_CONSTANT_XX (-?\d+)', open(f'{G}/phmm.h').read()).group(1))
GM = int(re.search(r'PHMM_CONSTANT_GM (-?\d+)', open(f'{G}/phmm.h').read()).group(1))
INIT_BIN = '/mnt/r/code/570/eval/baseline_on_mt/gendp_phmm_init'


def init_of(hl):
    return int(subprocess.run([INIT_BIN, str(hl)], capture_output=True, text=True).stdout)


def logsum(a, b):
    d = a - b
    sh = ((-d) >> 16) if d < 0 else (d >> 16)
    return max(a, b) + LS[min(sh, 16)]


def records(path, n):
    L = open(path).read().split('\n'); i = 0; out = []
    while len(out) < n and i < len(L) and L[i].startswith('>'):
        rl, hl = map(int, L[i][1:].split()); i += 1
        rlp = int(L[i].split()[0]); i += 1
        rows = [list(map(int, L[i + k].split())) for k in range(rlp)]; i += rlp
        hap = [int(L[i + k]) for k in range(hl)]; i += hl
        out.append((rl, hl, rows[:rl], hap))
    return out


def gendp_phmm(rl, hl, rows, hap, init):
    m = [[0] * (hl + 1) for _ in range(rl + 1)]
    x = [[0] * (hl + 1) for _ in range(rl + 1)]
    y = [[0] * (hl + 1) for _ in range(rl + 1)]
    for h in range(hl + 1): y[0][h] = init
    for r in range(1, rl + 1):
        mm, mx, my, rb, q = rows[r - 1]
        for h in range(1, hl + 1):
            hb = hap[h - 1]
            prior = Q2P[q] if MS[rb][hb] == 1 else Q2E[q]
            tm = prior + m[r - 1][h - 1] + mm
            tx = prior + x[r - 1][h - 1] + GM
            ty = prior + y[r - 1][h - 1] + GM
            m[r][h] = logsum(tm, logsum(tx, ty))
            x[r][h] = logsum(m[r - 1][h] + mx, x[r - 1][h] + XX)
            y[r][h] = logsum(m[r][h - 1] + my, y[r][h - 1] + XX)
    return logsum(m[rl][hl], x[rl][hl])


if __name__ == '__main__':
    n = int(sys.argv[1])
    recs = records('/mnt/r/code/570/GenDP/gendp-datasets/phmm_large_app_100000_cut.txt', n)
    gold = [int(l) for _, l in zip(range(n), open('/mnt/r/code/570/GenDP/gendp-datasets/phmm_large_output_100000.txt'))]
    bad = sum(1 for (rl, hl, rows, hap), g in zip(recs, gold) if gendp_phmm(rl, hl, rows, hap, init_of(hl)) != g)
    print(f'{len(recs)} records: {bad} differ from GenDP golden output; tables: {len(Q2P)} prob, {len(Q2E)} err, {len(LS)} logsum; XX {XX} GM {GM}')
