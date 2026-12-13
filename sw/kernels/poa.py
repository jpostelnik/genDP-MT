"""POA reference program (spec 11.3): local affine alignment of a sequence to a DAG, on I32. A sequence
position per PE, graph nodes streamed in topological order, the loop FIFO between passes.

Stream, per node v, three words: {base}, {H}, {F} of the row above.

Each cell's H, E, F and the H received from above go to a ring in SPM, four words per cell, so a node
can reach predecessors up to the ring's size back. Predecessor lists arrive through the SQ read queue
as a count, then that many distances v - u. The control engine walks them with branches, then starts
the cell block. Each cell's move word leaves through the SQ write queue, one row per PE per pass.
A dependency beyond the ring runs on the host, as in GenDP.

Move word: code | diagonal distance << 8 | E distance << 16. Codes in sw/golden.py.

ARGs: 0 stream image (3 V words), 1 V, 2 sequence symbols (one word each), 3 passes, 4 predecessor
lists, 5 their length in words, 6 parameter block: move table, gap open, gap extend, ring mask.
RESULT0: best H. RESULT1: its position, row << 16 | node.
"""
NEG = -(1 << 24)


def source():
    hi = (NEG >> 16) & 0xffff
    return f"""
.comp
cell: {{I32 FWD}} r4 = COPY(SIN)
    {{I32}} r5 = COPY(SIN)
    {{I32}} r6 = COPY(SIN) || r7 = MATCH(r0,r4)
    {{I32}} r8 = MAX(SUB(r5,r20), SUB(r6,r21)) || r9 = ADD(r1,r7)
    {{I32}} r10 = MAX(MAX(r9,r2), MAX(r8,ZERO))
    {{I32}} SP0 = COPY(r10) || SOUT = COPY(r10)
    {{I32}} SP0 = COPY(r2) || SOUT = COPY(r8)
    {{I32}} SP0 = COPY(r8) || r12 = CMPEQ(r10,r8,r24,ZERO)
    {{I32}} SP0 = COPY(r5) || r12 = CMPEQ(r10,r2,r23,r12)
    {{I32}} r12 = CMPEQ(r10,r9,r22,r12)
    {{I32}} r12 = CMPGT(r10,ZERO,r12,ZERO)
    {{I32}} r13 = ADD(MUL(r14,r25), r12)
    {{I32}} r16 = ADD(MUL(r15,r26), r13)
    {{I32 END}} SQ = COPY(r16)

.ctrl
# a0 ring slot, a1 node, a2 V, a3 best H, a4 ring mask, a5 this row's symbol, a13 gap open, a15 gap extend
# r17 lists, r18 their length, r19 this row's moves, r27 best position, r28 row << 16, r29 N << 16,
# r30 move table stride, r31 symbol stride
init:
    mv a5, link, fwd
    mv a2, link, fwd
    mv a6, link, fwd
    mv r17, a6
    mv a6, link, fwd
    mv r18, a6
    mv a6, link, fwd
    mv r19, a6
    mv a13, link, fwd
    mv a15, link, fwd
    mv a4, link, fwd
    mv r20, a13
    mv r21, a15
    li a6, 1
    mv r22, a6
    li a6, 2
    mv r23, a6
    li a6, 3
    mv r24, a6
    li a6, 256
    mv r25, a6
    li a6, 0
    lui a6, 1
    mv r26, a6
    mv r27, a6
    # per-PE offsets: symbol 4 p, move row V * 4 p, row tag p << 16
    mv a6, pecsr[0]
    add a7, a6, a6
    add a7, a7, a7
    add a5, a5, a7
    add a7, a2, a2
    add a7, a7, a7
    li a8, 0 || li a9, 0
    li a10, 0
    li a11, 0
    lui a11, 1
    mv a3, r19
off_lp:
    bge a8, a6, off_done
    add a3, a3, a7 || add a9, a9, a11
    addi a8, a8, 1
    jmp off_lp
off_done:
    mv r19, a3
    mv r28, a9
    mv a6, pecsr[1]
    add a8, a6, a6
    add a8, a8, a8
    mv r31, a8
    li a8, 0 || li a9, 0
    li a3, 0
str_lp:
    bge a8, a6, str_done
    add a3, a3, a7 || add a9, a9, a11
    addi a8, a8, 1
    jmp str_lp
str_done:
    mv r30, a3
    mv r29, a9
    li a3, -1
    li a6, 0
    mv r27, a6
    halt
pass:
    li a6, 1
    mv sqcfg[0], a5
    mv sqcfg[1], a6
    mv r0, sq
    mv a6, r17
    mv sqcfg[0], a6
    mv a6, r18
    mv sqcfg[1], a6
    mv a6, r19
    mv sqcfg[2], a6
    mv sqcfg[3], a2
    li a0, 0 || li a1, 0
col:
    mv a11, sq
    li a6, 0 || li a7, 0
    li a8, 0 || li a9, 0
    lui a8, {hi:#x}
pred:
    li a10, 0
    bge a10, a11, pdone
    mv a12, sq
    addi a14, a12, 0
    add a12, a12, a12
    add a12, a12, a12
    sub a12, a0, a12
    and a12, a12, a4
    mv a10, spm[a12+3]
    bge a6, a10, keep_d
    addi a6, a10, 0 || addi a7, a14, 0
keep_d:
    mv a10, spm[a12+0]
    sub a10, a10, a13
    mv a12, spm[a12+1]
    sub a12, a12, a15
    bge a10, a12, e_max
    addi a10, a12, 0
e_max:
    bge a8, a10, keep_e
    addi a8, a10, 0 || addi a9, a14, 0
keep_e:
    addi a11, a11, -1
    jmp pred
pdone:
    mv r1, a6
    mv r2, a8
    mv r14, a7
    mv r15, a9
    addi a12, a0, 0 || li a10, 1
    li a14, 1
    cset cell
    cwait
    mv a10, r10
    bge a3, a10, keep_h
    addi a3, a10, 0
    mv a14, r28
    add a14, a14, a1
    mv r27, a14
keep_h:
    addi a0, a0, 4
    and a0, a0, a4
    addi a1, a1, 1
    blt a1, a2, col
    # next row of this PE
    mv a6, r31
    add a5, a5, a6
    mv a6, r19
    mv a7, r30
    add a6, a6, a7
    mv r19, a6
    mv a6, r28
    mv a7, r29
    add a6, a6, a7
    mv r28, a6
    halt
report:
    mv a6, pecsr[0]
    add a6, a6, a6
    rep a6
    mv a7, link, fwd
    mv link, a3
    mv a7, r27
    mv link, a7
    halt

.ac
    mv a0, acsr[1]
    mv a1, acsr[3]
    li a15, 1
    blt a0, a15, bad
    blt a1, a15, bad
    add a2, a0, a0
    add a2, a2, a0
    mv a4, acsr[6]
    pestart init
    li a9, 0 || li a10, 8
    ts
    mv a5, acsr[2]
    mv head, a5
    mv head, a0
    mv a5, acsr[4]
    mv head, a5
    mv a5, acsr[5]
    mv head, a5
    mv a5, mem[a4+0]
    mv head, a5
    mv a5, mem[a4+4]
    mv head, a5
    mv a5, mem[a4+8]
    mv head, a5
    mv a5, mem[a4+12]
    mv head, a5
    pewait
    sync
    li a3, 0
pass_lp:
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
    bne a5, a1, not_last_ac
    li a9, 0 || addi a10, a2, 0
    ts
not_last_ac:
    pewait
    addi a3, a3, 1
    blt a3, a1, pass_lp
    sync
    li a4, 0
    mv acsr[8], a4
    pestart report
    mv a11, acsr[7]
    li a12, 0
    li a13, -1 || li a14, 0
rep_lp:
    mv a6, tail
    mv a7, tail
    bge a13, a6, keep_r
    addi a13, a6, 0 || addi a14, a7, 0
keep_r:
    addi a12, a12, 1
    blt a12, a11, rep_lp
    pewait
    sync
    mv acsr[9], a13
    mv acsr[10], a14
    li a5, 0
    mv acsr[11], a5
    halt
bad:
    li a14, 3
    mv acsr[11], a14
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
