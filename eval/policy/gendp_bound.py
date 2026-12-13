#!/usr/bin/env python3
"""Policy Evaluation on plain GenDP: ANALYSIS (nothing run on GenDP's simulator).
One sweep: V_new(s) = R(s) + sum_{k<D} w[s][k] * V[col[s][k]]   (S states, D nonzeros per row, S*D MACs)
Same mapping as the new design (spec 11.6): every PE keeps all of V in its scratchpad, rows split across PEs.
GenDP facts used (checked in GenDP's code / paper earlier, see ../README.md):
  - data enters an array only at PE0, at most 1 word per cycle (main controller -> PE0)
  - scratchpad (SPM) = 512 x 32-bit words per PE  -> V fits only for S <= ~500 (32-bit values; no 16-bit lanes)
  - no F16 (integer arrays: I32 / 4xI8; FP32 only on the single FP array)
Lower bound on cycles per sweep for ONE 4-PE array: bring in V (S words) + per nonzero a column index and a weight
  separate words: S + 2*S*D      packed into one word (needs extra unpack moves): S + S*D
Rows can't be kept on chip between sweeps (S*D*2 words >> 512-word SPM already holding V), so they stream every sweep.
Compared with the new design's RTL, 4 PEs (../gendpmt_policy.md, design's own eval.py policy, 200-cycle memory latency).
Output: gendp_bound.txt
"""
import re
mt = {}
cur = None
for line in open("../gendpmt_policy.md"):
    m = re.match(r"## N_PE=(\d+)", line)
    if m: cur = int(m[1]); continue
    f = [x.strip() for x in line.split("|")]
    if len(f) > 7 and f[1] in ("F16", "I32"): mt[(f[1], int(f[2]), int(f[3]), cur)] = int(f[4])
out = ["# fmt  S  D | GenDP 4-PE array lower bound (packed..separate) | fits GenDP? | GenDP-MT 4 PEs | GenDP-MT 16 PEs | ratio (4 PEs)"]
for fmt, S, D in (("I32", 512, 4), ("F16", 256, 4), ("F16", 1024, 4), ("F16", 1024, 8)):
    lo, hi = 2 * S + S * D, 2 * S + 2 * S * D   # V and R (S words each) + nonzeros; R cannot stay in an SPM full of V
    fits = S <= 512
    m4, m16 = mt[(fmt, S, D, 4)], mt[(fmt, S, D, 16)]
    note = ("yes" if fmt == "I32" else "only as 32-bit (no F16)") if fits else "NO: V (S words) > 512-word scratchpad"
    ratio = f"{lo / m4:.1f}-{hi / m4:.1f}x" if fits else "-"
    out.append(f"{fmt} {S} {D} | {lo}..{hi} | {note} | {m4} | {m16} | {ratio}")
open("gendp_bound.txt", "w").write("\n".join(out) + "\n")
print("\n".join(out))
