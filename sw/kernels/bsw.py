"""BSW reference programs (spec 11.1, 11.4): affine-gap Smith-Waterman. I16x2 runs two tables per PE, one
per lane; I32 runs one. Row per PE, query streamed, loop FIFO between passes. Local alignment, full band.

Stream, per column j, three words: {sym}, {H(i-1, j)}, {F(i-1, j)}. Each PE reads its row symbols
through the SQ, so the head can stay on the loop FIFO between passes.

ARGs: 0 stream image (3 m words), 1 m, 2 ref words (N_PE * passes, padded with symbol 4), 3 passes,
4 gap open, 5 gap extend, both as a word with the value in both lanes.
RESULT0: best score, lane per table.
"""
NEG = {'I16': 0x8AD08AD0, 'I32': 0xFFFF8AD0}    # -30000, in both lanes for I16


def source(fmt='I16'):
    f = fmt
    neg = NEG[fmt]
    return f"""
.comp
blk: {{{f} FWD}} r2 = COPY(SIN)
    {{{f}}} r3 = COPY(SIN)
    {{{f}}} r4 = COPY(SIN) || r6 = MATCH(r1,r2)
    {{{f}}} r7 = MAX(SUB(r5,r20), SUB(r7,r21)) || r8 = MAX(SUB(r3,r20), SUB(r4,r21))
    {{{f}}} r9 = MAX(ADD(r10,r6), r7) || r11 = MAX(r8,ZERO)
    {{{f}}} r5 = MAX(r9,r11) || r10 = COPY(r3)
    {{{f}}} SOUT = COPY(r5) || r12 = MAX(r12,r5)
    {{{f} END}} SOUT = COPY(r8)
red: {{{f} END}} SOUT = MAX(SIN,r12)

.ctrl
init:
    mv a0, link, fwd
    mv a1, link, fwd
    mv a2, link, fwd
    mv a3, link, fwd
    mv r20, a2
    mv r21, a3
    mv a4, pecsr[0]
    mv a5, pecsr[1]
    add a4, a4, a4
    add a4, a4, a4
    add a0, a0, a4
    add a5, a5, a5
    add a5, a5, a5
    li a6, 0
    mv r12, a6
    li a7, {neg & 0xffff:#x}
    lui a7, {neg >> 16:#x}
    halt
pass:
    li a6, 1
    mv sqcfg[0], a0
    mv sqcfg[1], a6
    mv r1, sq
    add a0, a0, a5
    li a6, 0
    mv r5, a6
    mv r10, a6
    mv r7, a7
    addi a10, a1, 0
    li a11, 0 || li a12, 0
    li a13, 0 || li a14, 0
    cset blk
    cwait
    halt
reduce:
    li a10, 1
    cset red
    cwait
    halt

.ac
    mv a0, acsr[1]
    mv a1, acsr[3]
    add a2, a0, a0
    add a2, a2, a0
    pestart init
    li a9, 0 || li a10, 4
    ts
    mv a4, acsr[2]
    mv head, a4
    mv head, a0
    mv a4, acsr[4]
    mv head, a4
    mv a4, acsr[5]
    mv head, a4
    pewait
    sync
    li a3, 0
pass_lp:
    # LINKCFG: head from the loop FIFO after pass 0, tail to it except on the last pass
    li a4, 0
    li a5, 0
    beq a3, a5, first
    li a4, 1
first:
    addi a5, a3, 1
    beq a5, a1, last
    addi a4, a4, 2
last:
    mv acsr[8], a4
    pestart pass
    li a5, 0
    bne a3, a5, not_first
    mv a6, acsr[0]
    addi a7, a2, 0
    hs
not_first:
    addi a5, a3, 1
    bne a5, a1, not_last
    li a9, 0 || addi a10, a2, 0
    ts
not_last:
    pewait
    addi a3, a3, 1
    blt a3, a1, pass_lp
    sync
    li a4, 0
    mv acsr[8], a4
    pestart reduce
    li a9, 0 || li a10, 0
    li a5, 0
    mv head, a5
    mv a6, tail
    pewait
    mv acsr[9], a6
    mv acsr[11], a5
    halt
"""


def lut(match=2, mismatch=-3, nsym=-3):
    t = [0] * 256
    for a in range(5):
        for b in range(5):
            s = match if a == b and a < 4 else mismatch
            if a == 4 or b == 4:
                s = nsym
            t[8 * a + b] = s & 0xFFFF
    return t
