#!/usr/bin/env python3
"""Ablation variant of the design's Nussinov kernel: I32, ONE row per PE (compute unit 0 + SPM bank 0 only).

Generated from the design's own kernel (570_gendb_addition/sw/kernels/nussinov.py, source('I32')) by exact text
substitutions, each asserted to match exactly once. The design repo is NOT modified.

Why I32: in I16 a stream word carries a row PAIR and each PE packs its two rows into one word, so 1 row per PE
doesn't fit that format. In I32 a word is one value and each PE already emits its rows as separate words, so
dropping the second row is a single change. Ablation ladder: I16 2-row (default) -> I32 2-row (lanes off)
-> I32 1-row (this: second compute unit + second SPM bank off).

Changes (2 rows per PE -> 1 row per PE, strip height R = 2*N_PE -> N_PE):
  compute: one slot; r4/ACC/r9 for the one row; one SOUT; store block writes SP0 only
  PE ctrl: E0 = p - N + 1 (was 2p - 2N + 1); PP = p, NP1 = N - 1 (I32 doubled them); forward N-1-p symbols and
           keep one (was 2(N-1-p), keep two); per-column constants for one row
  AC:      R = N_PE (was add a15, a4, a4)
  host:    symbols padded to a multiple of N_PE (was 2*N_PE)
"""
import os, sys, struct
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw')
import gmt_cases as C
from kernels import nussinov as nus


def _sub(s, old, new):
    assert s.count(old) == 1, f'expected exactly one match for {old!r}, found {s.count(old)}'
    return s.replace(old, new)


def source_1row():
    orig = nus.column32

    def column32_1row(par, base, blk):
        t = orig(par, base, blk)
        lim1, d1, c1 = f'r{base + 1}', f'r{base + 3}', f'r{base + 5}'
        t = _sub(t, '    addi a13, E0, 1\n', '')
        t = _sub(t, nus.row_consts('a13', lim1, d1, c1, 'r1' + par), '')
        return t

    nus.column32 = column32_1row
    try:
        s = nus.source('I32')
    finally:
        nus.column32 = orig
    comp = """
.comp
blk_e: {I32 FWD} r2 = COPY(SIN)
    {I32} r4 = MIN(MATCH(r0,r2), r16)
    {I32} ZERO = ADD(MAX(SLAST,ZERO), r4)
    {I32 LOOP FWD} ZERO = MAX(ADD(SIN,SP0), ACC)
    {I32} r7 = HMAX(ACC)
    {I32} r9 = CMPGT(r18,ZERO,r7,r20)
    {I32 END} SOUT = COPY(r9)

blk_o: {I32 FWD} r2 = COPY(SIN)
    {I32} r4 = MIN(MATCH(r0,r2), r22)
    {I32} ZERO = ADD(MAX(SLAST,ZERO), r4)
    {I32 LOOP FWD} ZERO = MAX(ADD(SIN,SP0), ACC)
    {I32} r7 = HMAX(ACC)
    {I32} r9 = CMPGT(r24,ZERO,r7,r26)
    {I32 END} SOUT = COPY(r9)

init: {I32 END} SLAST = COPY(r9)
store: {I32 END} SP0 = COPY(r9)

"""
    a, b = s.index('.comp'), s.index('.ctrl')
    s = s[:a] + comp.lstrip('\n') + s[b:]
    s = _sub(s, 'add a8, PP, PP || add a9, NP1, NP1', 'addi a8, PP, 0 || addi a9, NP1, 0')
    s = _sub(s, 'sub a8, NP1, PP\n    add a8, a8, a8\n    add PP, PP, PP || add NP1, NP1, NP1\n    addi NP1, NP1, 1',
             'sub a8, NP1, PP\n    nop\n    nop\n    nop')
    s = _sub(s, '    mv r1, link\n    mv r0, link', '    mv r0, link')
    s = _sub(s, 'add a15, a4, a4', 'addi a15, a4, 0')
    return s


def image_1row():
    return C.build(5, source_1row(), nus.lut(C.nus_pairs(1)), sat=1)


def task_1row(mem, base, size, seq, L, n_pe, img_addr, img_len, flags=0, waymask=0, spm=0):
    """C.nussinov_task with the strip height R = n_pe (one row per PE) instead of 2 * n_pe; I32."""
    lay = C.Layout(mem, base)
    n = len(seq)
    R = n_pe
    npad = -(-n // R) * R
    syms = [C.SYMS[c] for c in seq] + [4] * (npad - n)
    sa = lay.put(b''.join(struct.pack('<I', s | s << 16) for s in syms))
    col = lay.alloc(4 * (n * (n + 1) // 2 + 16 * n + 8) + 64)
    desc = lay.alloc(64)
    status = lay.alloc(32)
    args = [sa, n, L, col, (spm >> 16) or 512 // int(os.environ.get('GMT_CTX', '2'))]
    C.descriptor(mem, desc, 5, img_addr, img_len, base, size, args, status, flags, waymask, spm)
    return dict(kind='nussinov', desc=desc, status=status, col=col, n=n, L=L, seq=seq, fmt='I32')


if __name__ == '__main__':
    print(source_1row())
