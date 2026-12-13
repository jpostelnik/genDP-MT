#!/usr/bin/env python3
"""Ungapped lengths of every Rfam seed sequence, and how many fit each design's Nussinov size limit.
usage: rfam_lengths.py Rfam.seed.gz   -> prints a summary, writes rfam_seed_lengths.tsv (family, id, name, length)
Also writes a few real sequences (U for T) to ../seqs/rfam_<n>.txt for the CPU / RTL runs.
"""
import gzip, sys, collections, statistics as st
fam = acc = None; seqs = collections.OrderedDict(); rows = []
def flush():
    for name, s in seqs.items():
        u = ''.join(c for c in s.upper() if c.isalpha()).replace('T', 'U')
        rows.append((acc, fam, name, u))
for line in gzip.open(sys.argv[1], 'rt', errors='replace'):
    if line.startswith('# STOCKHOLM'): seqs = collections.OrderedDict()
    elif line.startswith('#=GF AC'): acc = line.split()[2]
    elif line.startswith('#=GF ID'): fam = line.split()[2]
    elif line.startswith('//'): flush(); seqs = collections.OrderedDict()
    elif line.strip() and not line.startswith('#'):
        n, s = line.split()[:2]; seqs[n] = seqs.get(n, '') + s
L = [len(u) for *_, u in rows]
famL = collections.defaultdict(list)
for a, f, n, u in rows: famL[(a, f)].append(len(u))
fmed = [st.median(v) for v in famL.values()]
with open('rfam_seed_lengths.tsv', 'w') as f:
    f.write('accession\tfamily\tsequence\tlength\n')
    for a, fm, n, u in rows: f.write(f'{a}\t{fm}\t{n}\t{len(u)}\n')
def frac(xs, lim): return 100 * sum(x <= lim for x in xs) / len(xs)
print(f'{len(rows)} seed sequences in {len(famL)} families')
print(f'sequence length: median {st.median(L)}, p90 {sorted(L)[int(.9*len(L))]}, p99 {sorted(L)[int(.99*len(L))]}, max {max(L)}')
print(f'family median length: median {st.median(fmed)}, p90 {sorted(fmed)[int(.9*len(fmed))]}, max {max(fmed)}')
for lim, who in ((128, 'GenDP SPM dependency range in the paper (128)'), (500, 'plain GenDP row store (~500)'), (1022, 'GenDP-MT limit (1022)')):
    print(f'<= {lim:>5}  {who}: {frac(L, lim):5.1f}% of sequences, {frac(fmed, lim):5.1f}% of families')
# a few real sequences for timing runs: closest to each target length, from well-known families if possible
want = {'tRNA': 76, '5S_rRNA': 120, 'RNaseP_bact_a': 350, 'SSU_rRNA_bacteria': 1500}
for fm, tgt in want.items():
    c = [(abs(len(u) - tgt), n, u) for a, f, n, u in rows if f == fm and set(u) <= set('ACGU')]
    if c:
        _, n, u = min(c)
        open(f'../seqs/rfam_{fm}_{len(u)}.txt', 'w').write(u + '\n')
        print(f'wrote ../seqs/rfam_{fm}_{len(u)}.txt  ({n})')
    else:
        print(f'no clean sequence for {fm}')
