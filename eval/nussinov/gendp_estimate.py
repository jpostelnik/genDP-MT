#!/usr/bin/env python3
"""GenDP Nussinov estimate: the equation described in report section 2.

  cycles ~= sum over strips [ sum_{j=i_top}^{n-1} (c * L_j + T_tail) + T_gap ],   L_j = max(0, j - i_bot) + (P - 1)
  work    = n(n^2 - 1)/6 add-max operations;  throughput per PE = work / (cycles * P)

c = 2 is measured on GenDP's simulator (gendp_microbench_runs.txt). T_tail = 16 and T_gap = 256 are ASSUMED.
Cross-check (not presented): the step-by-step cycle model in model.py gives cycle counts within 0.1-2.2% of this
equation for P = 4, c = 2 (model_equations.md).
Output: gendp_estimate.txt
"""
from model_equations import eq_cycles

C = 2
rows = []
for n in (64, 76, 120, 128, 254, 256, 350, 500):
    for P in (4, 16):
        cyc = eq_cycles(n, P, C)
        rows.append(f"{n:5d} {P:3d} {C:2d} {cyc:10d} {n * (n * n - 1) / 6 / cyc / P:8.3f}")
with open("gendp_estimate.txt", "w") as f:
    f.write("# GenDP Nussinov estimate (equation), T_tail=16 T_gap=256 assumed, c=2 measured\n")
    f.write("#    n   P  c     cycles  ops/cycle/PE\n" + "\n".join(rows) + "\n")
print(open("gendp_estimate.txt").read())
