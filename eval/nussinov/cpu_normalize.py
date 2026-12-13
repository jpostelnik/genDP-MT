#!/usr/bin/env python3
"""Put the Nussinov CPU baselines next to plain GenDP and GenDP-MT on the same scale.

Every input number is read from a raw output file in this folder (no typed-in results):
  cpu_rfam.txt                    CPU, real Rfam sequences (single core, OpenMP 16, batch of 16 pinned folds)
  gendp_estimate.txt              GenDP estimate (equation, gendp_estimate.py; c = 2 measured by gendp_microbench) at the Rfam lengths
  gendpmt_rtl_rfam.md             GenDP-MT RTL (Verilator) on the same sequences
"ops" = add-max steps = n(n^2-1)/6 in all three (checked: cycles x ops/cycle gives this number for both models).

ASSUMPTIONS (change them here; each one is printed in the output):
"""
import re, sys

CLOCK_GHZ = 2.0            # GenDP's assumed clock (its *_throughput.py scripts); the AdaptiveGenDP Nussinov model uses the same
GENDP_ARRAYS = 16          # GenDP: 16 integer arrays x 4 PEs (paper); independent folds -> one fold per array
GENDP_MM2_28NM = 5.4       # GenDP paper, 28 nm
SCALE_7NM = 7.8            # GenDP's own 28 nm -> 7 nm area factor (scripts/*_throughput.py)
CPU_MM2 = 2 * 80.7         # Ryzen 9 5900XT = 2 Zen 3 CCDs (cores + L3, 7 nm), ~80.7 mm^2 each (public die figure,
                           # not measured here); I/O die (12 nm) left out, which favours the CPU
GENDPMT_PES = 16           # GenDP-MT's PE count in the design; area unknown until synthesis

def cpu():
    out = {}
    for line in open("cpu_rfam.txt"):
        m = re.match(r"(single|omp16)\s+seqs/(rfam_\S+)\.txt\s+(\d+)\s+\d+\s+([\d.]+)\s+([\d.]+)", line)
        if m: out.setdefault(m[2], {})[m[1]] = float(m[5]); out[m[2]]["n"] = int(m[3]); continue
        m = re.match(r"batch16\s+seqs/(rfam_\S+)\.txt\s+([\d.]+)", line)
        if m: out.setdefault(m[1], {})["batch16"] = float(m[2])
    return out

def plain_model():
    out = {}
    for line in open("gendp_estimate.txt"):
        f = line.split()
        if line[0] != "#": out[(int(f[0]), int(f[1]))] = float(f[4]) * int(f[1])   # ops/cycle for the whole array
    return out

def gendpmt():
    out = {}
    for line in open("gendpmt_rtl_rfam.md"):
        f = [x.strip() for x in line.split("|")]
        if len(f) > 6 and f[1].startswith("rfam_") and f[3].isdigit():
            out[(f[1][:-4], int(f[3]))] = float(f[5])     # MACs/cycle/PE
    return out

c, p, g = cpu(), plain_model(), gendpmt()
gendp_mm2 = GENDP_MM2_28NM / SCALE_7NM
print(f"Assumptions: clock {CLOCK_GHZ} GHz for both accelerators; plain GenDP = {GENDP_ARRAYS} arrays x 4 PEs, one fold per array, "
      f"{GENDP_MM2_28NM} mm2 at 28 nm = {gendp_mm2:.3f} mm2 7nm-scaled (/{SCALE_7NM}, GenDP's factor); "
      f"CPU = 16 Zen 3 cores, {CPU_MM2:.1f} mm2 (2 CCDs, I/O die excluded); GenDP-MT = {GENDPMT_PES} PEs, area unknown.")
print("Gops/s = billions of add-max steps per second. CPU numbers are measured; accelerator numbers are cycles x clock.\n")
print("| RNA | n | CPU 1 core | CPU 16 threads, 1 fold | CPU 16 cores, 16 folds | GenDP chip (estimate) | GenDP-MT 16 PEs as 4x4 | GenDP-MT 16 PEs as 1x16 | CPU Gops/s/mm2 | GenDP Gops/s/mm2 (estimate) | ratio |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for name in sorted(c, key=lambda k: c[k]["n"]):
    n = c[name]["n"]
    pg = p.get((n, 4)); pg_chip = pg * GENDP_ARRAYS * CLOCK_GHZ if pg else None
    g4, g16 = g.get((name, 4)), g.get((name, 16))
    mt4 = g4 * GENDPMT_PES * CLOCK_GHZ if g4 else None
    mt16 = g16 * GENDPMT_PES * CLOCK_GHZ if g16 else None
    cpu_mm2 = c[name]["batch16"] / CPU_MM2
    pg_mm2 = pg_chip / gendp_mm2 if pg_chip else None
    fmt = lambda x: f"{x:.1f}" if x is not None else "–"
    print(f"| {name[5:]} | {n} | {c[name]['single']:.1f} | {c[name]['omp16']:.1f} | {c[name]['batch16']:.1f} | {fmt(pg_chip)} | "
          f"{fmt(mt4)} | {fmt(mt16)} | {cpu_mm2:.2f} | {fmt(pg_mm2)} | {(f"{pg_mm2 / cpu_mm2:.0f}x" if pg_mm2 else "–")} |")
print("\nNotes: '–' = not run (GenDP estimate limited to n <= 500; GenDP-MT can't take n > 1022).")
print("CPU single-fold times at n = 76-120 are 13-74 us (best of 20), so the small-n CPU numbers are noisy.")
print("Splitting ONE short fold across 16 threads is slower than 1 thread (sync per anti-diagonal); batching independent folds is the fair CPU mode.")
