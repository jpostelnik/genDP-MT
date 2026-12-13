#!/usr/bin/env python3
"""Closed-form version of the Nussinov cycle model (model.py ArrayModel), checked against the model's own output.

Equation (P PEs, c cycles per value, rows handled in strips of P, bottom strip first):
  strip s covers rows i_top..i_bot = i_top+P-1
  for each column j >= i_top, the last PE sees  L_j = max(0, j - i_bot) + (P - 1)  values
      (values from memory for rows below the strip, plus the P-1 values made by the PEs before it)
  and spends  c * L_j + T_TAIL  cycles on that column.
  cycles ~= sum over strips [ sum_{j=i_top}^{n-1} (c * L_j + T_TAIL)  + STRIP_GAP ]
  work    = n(n^2 - 1)/6 add-max operations
  throughput per PE = work / (cycles * P)
Reads the model's exact cycle counts from sweep_cpw.txt and sweep_cpw2_rfam_lengths.txt.
"""
T_TAIL, STRIP_GAP = 16, 256

def eq_cycles(n, P, c):
    n_pad = -(-n // P) * P
    total = 0
    for i_top in range(n_pad - P, -1, -P):
        i_bot = i_top + P - 1
        total += sum(c * (max(0, j - i_bot) + P - 1) + T_TAIL for j in range(i_top, n)) + STRIP_GAP
    return total

def model_rows(path):
    rows, cpw = [], 2
    for line in open(path):
        if line.startswith("== cpw="): cpw = int(line.split("=")[-1]); continue
        f = line.split()
        if len(f) == 6 and f[0].isdigit(): rows.append((int(f[0]), int(f[1]), cpw, int(f[2])))
    return rows

if __name__ == "__main__":
    print("| n | P | c | model cycles | equation cycles | equation / model | model ops/cycle/PE | equation ops/cycle/PE |")
    print("|---|---|---|---|---|---|---|---|")
    for path in ("sweep_cpw.txt", "sweep_cpw2_rfam_lengths.txt"):
        for n, P, c, cyc in model_rows(path):
            e = eq_cycles(n, P, c); w = n * (n * n - 1) / 6
            print(f"| {n} | {P} | {c} | {cyc} | {e} | {e / cyc:.3f} | {w / cyc / P:.3f} | {w / e / P:.3f} |")
