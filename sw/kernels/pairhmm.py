"""PairHMM reference program (spec 11.2): forward algorithm in fixed-point log2 on I32, values in units of
1/256. Same shape as BSW: a read position per PE, the haplotype streamed, the loop FIFO between passes.

Stream, per column j, four words: {symbol}, {M}, {I}, {D} of the row above.
Sums of probabilities use log2(2^a + 2^b) = max(a,b) + LOGSUM(|a - b|). Quality tables are in the MATCH
region of the LUT: entry q holds log2(1 - e), entry 32 + q holds log2(e / 3).

Pruned scan: a cell below the threshold becomes NEG. The host recomputes tasks it does not trust.

ARGs: 0 stream image (4 m words), 1 m, 2 row records (8 bytes each: symbol, quality), 3 passes, 4 n - 1,
5 parameter block: d0, tmm, tgm, tmo, tgx, prune.
RESULT0: log2 likelihood, in units of 1/256.
"""
NEG = -(1 << 24)
LSHIFT = 4


def source():
    lo, hi = NEG & 0xffff, (NEG >> 16) & 0xffff
    return f"""
.comp
pri: {{I32 END}} r1 = MATCH(r31,r30) || r2 = MATCH(r29,r30)
col: {{I32 FWD}} r16 = COPY(SIN)
    {{I32}} r17 = COPY(SIN) || r20 = ADD(r10,r3)
    {{I32}} r18 = COPY(SIN) || r21 = ADD(r11,r4)
    {{I32}} r19 = COPY(SIN) || r22 = ADD(r12,r4)
    {{I32}} r23 = ABS(SUB(r20,r21)) || r24 = ADD(r17,r5)
    {{I32}} r25 = ADD(r18,r6) || r26 = ADD(r13,r5)
    {{I32}} r27 = ADD(r14,r6) || r9 = CMPEQ(r0,r16,r1,r2)
    {{I32}} r28 = ADD(LOGSUM(r23), MAX(r20,r21)) || r29 = ABS(SUB(r24,r25))
    {{I32}} r30 = ABS(SUB(r26,r27))
    {{I32}} r23 = ABS(SUB(r28,r22)) || r24 = ADD(LOGSUM(r29), MAX(r24,r25))
    {{I32}} r26 = ADD(LOGSUM(r30), MAX(r26,r27))
    {{I32}} r28 = ADD(LOGSUM(r23), MAX(r28,r22))
    {{I32}} r28 = ADD(r28,r9) || r24 = CMPGT(r24,r7,r24,r8)
    {{I32}} r28 = CMPGT(r28,r7,r28,r8) || r26 = CMPGT(r26,r7,r26,r8)
    {{I32}} SOUT = COPY(r28) || r10 = COPY(r17)
    {{I32}} SOUT = COPY(r24) || r11 = COPY(r18)
    {{I32}} SOUT = COPY(r26) || r12 = COPY(r19)
    {{I32}} r13 = COPY(r28) || r14 = COPY(r26)
    {{I32 LOOP}} r23 = ABS(SUB(r15,r28))
    {{I32 LOOP}} r15 = ADD(LOGSUM(r23), MAX(r15,r28))
    {{I32 LOOP}} r23 = ABS(SUB(r15,r24))
    {{I32 LOOP END}} r15 = ADD(LOGSUM(r23), MAX(r15,r24))
red: {{I32 END}} SOUT = MAX(SIN,r30)

.ctrl
# a0 row record, a1 m, a2 row, a3 N_PE, a4 n - 1, a5 record stride, a6 d0, a7 NEG
init:
    mv a0, link, fwd
    mv a1, link, fwd
    mv a4, link, fwd
    mv a6, link, fwd
    mv a8, link, fwd
    mv r3, a8
    mv a8, link, fwd
    mv r4, a8
    mv a8, link, fwd
    mv r5, a8
    mv a8, link, fwd
    mv r6, a8
    mv a8, link, fwd
    mv r7, a8
    mv a2, pecsr[0]
    mv a3, pecsr[1]
    add a8, a2, a2
    add a8, a8, a8
    add a8, a8, a8
    add a0, a0, a8
    add a5, a3, a3
    add a5, a5, a5
    add a5, a5, a5
    li a7, {lo:#x}
    lui a7, {hi:#x}
    mv r8, a7
    mv r30, a7
    halt
pass:
    li a8, 2
    mv sqcfg[0], a0
    mv sqcfg[1], a8
    mv r0, sq
    mv a9, sq
    srli a8, a9, 3
    li a10, 7
    and a9, a9, a10
    mv r30, a9
    mv r31, a8
    addi a8, a8, 4
    mv r29, a8
    li a10, 1 || li a11, 0
    li a12, 0 || li a13, 0
    li a14, 0 || li a15, 0
    cset pri
    cwait
    mv r10, a7
    mv r11, a7
    mv r12, a7
    mv r13, a7
    mv r14, a7
    mv r15, a7
    li a8, 0
    bne a2, a8, not_top
    mv r12, a6
not_top:
    # the last row sums its cells: REPCNT = 1 runs the LOOP bundles, 0 skips them
    li a11, 0
    bne a2, a4, not_end
    li a11, 1
not_end:
    addi a10, a1, 0
    cset col
    cwait
    mv r30, a7
    bne a2, a4, not_last
    mv a8, r15
    mv r30, a8
not_last:
    add a0, a0, a5 || add a2, a2, a3
    halt
reduce:
    li a10, 1
    cset red
    cwait
    halt

.ac
    mv a0, acsr[1]
    mv a1, acsr[3]
    li a15, 1
    blt a0, a15, bad
    blt a1, a15, bad
    add a2, a0, a0
    add a2, a2, a2
    mv a4, acsr[5]
    pestart init
    li a9, 0 || li a10, 9
    ts
    mv a5, acsr[2]
    mv head, a5
    mv head, a0
    mv a5, acsr[4]
    mv head, a5
    mv a5, mem[a4+0]
    mv head, a5
    mv a5, mem[a4+4]
    mv head, a5
    mv a5, mem[a4+8]
    mv head, a5
    mv a5, mem[a4+12]
    mv head, a5
    addi a4, a4, 16
    mv a5, mem[a4+0]
    mv head, a5
    mv a5, mem[a4+4]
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
    pestart reduce
    li a5, {lo:#x}
    lui a5, {hi:#x}
    li a9, 0 || li a10, 0
    mv head, a5
    mv a6, tail
    pewait
    mv acsr[9], a6
    li a5, 0
    mv acsr[11], a5
    halt
bad:
    li a14, 3
    mv acsr[11], a14
    halt
"""
