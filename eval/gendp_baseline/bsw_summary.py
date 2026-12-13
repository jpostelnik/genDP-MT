#!/usr/bin/env python3
"""GenDP BSW summary: cycles, cells, mismatches, cells/cycle/PE and MCUPS/mm2 with GenDP's own formula.
usage: bsw_summary.py sim_result.txt cells correctness.txt
Same formula as setup_gendp.sh / GenDP's scripts/bsw_throughput.py: cycles summed minus 37 per 4-pair batch
(5 setup + 32 instruction-load), MCUPS/mm2 = 16 arrays x cells x 2 GHz / time / 5.4 mm2 x 7.8 (7 nm)."""
import sys
lines = [l for l in open(sys.argv[1]) if l.startswith("cycle")]
cyc = sum(int(l.split()[-1]) - 37 for l in lines)
cells = int(sys.argv[2]); t = cyc / (1024**3)
bad = len(open(sys.argv[3]).read().strip().splitlines())
print(f"pairs={4*len(lines)} batches={len(lines)} cells={cells} cycles={cyc} mismatches={bad}")
print(f"cycles/batch={cyc/len(lines):.0f}  cells/cycle per 4-PE array={cells/cyc:.3f}  per PE={cells/cyc/4:.3f}")
print(f"MCUPS/mm2 (7nm-normalized, paper formula, x16 arrays) = {16*cells*2/t/(1024**2)/5.4*7.8:.0f}")
