#!/usr/bin/env python3
"""Policy Evaluation on a whole GenDP chip (16 arrays x 4 PEs): ANALYSIS, not simulated. Extends gendp_bound.py.
Each array must still receive all of V (S words, through its first PE, 1 word/cycle) but only 1/16 of the rows' nonzeros:
  lower bound per sweep = S + S*D/16 (packed: one {index, weight} word per nonzero) .. S + 2*S*D/16 (separate words).
Only for problems whose V fits GenDP's 512-word SPM. Compared with GenDP-MT at 64 PEs (../gendpmt_policy.md, L2 latency 200).
Output: gendp_bound_chip.txt
"""
import re
mt, cur = {}, None
for line in open('../gendpmt_policy.md'):
    m = re.match(r'## N_PE=(\d+)', line)
    if m: cur = int(m[1]); continue
    f = [x.strip() for x in line.split('|')]
    if len(f) > 7 and f[1] in ('F16', 'I32'): mt[(f[1], int(f[2]), int(f[3]), cur)] = int(f[4])
out = ['# fmt  S  D | GenDP chip lower bound (packed..separate) | GenDP-MT 64 PEs | GenDP-MT / GenDP bound (packed)']
for fmt, S, D in (('I32', 512, 4), ('F16', 256, 4)):
    lo, hi = S + S // 16 + S * D // 16, S + S // 16 + 2 * S * D // 16   # all of V, 1/16 of R and of the nonzeros
    m64 = mt[(fmt, S, D, 64)]
    out.append(f'{fmt} {S} {D} | {lo}..{hi} | {m64} | {m64 / lo:.2f}x the cycles')
open('gendp_bound_chip.txt', 'w').write('\n'.join(out) + '\n')
print('\n'.join(out))
