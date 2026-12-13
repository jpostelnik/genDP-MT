#!/usr/bin/env python3
"""Spec 14.1: the RTL FP16 units against NumPy float16, on a sample dumped by tb/f16/tb_f16.cpp."""
import sys
import numpy as np
r = np.fromfile(sys.argv[1], dtype=np.uint16).reshape(-1, 5)
a, b = r[:, 0].view(np.float16), r[:, 1].view(np.float16)
bad = 0
with np.errstate(all='ignore'):
    for col, f in ((2, a + b), (3, a - b), (4, a * b)):
        got = r[:, col]
        want = f.view(np.uint16).copy()
        want[np.isnan(f)] = 0x7E00
        bad += int((got != want).sum())
print(f'numpy cross-check: {len(r)} pairs x 3 ops, {bad} mismatches')
sys.exit(1 if bad else 0)
