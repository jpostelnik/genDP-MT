"""Chain reference program (spec 11.4): minimap2 chaining on I32, reordered so that a finished anchor
updates the anchors after it. Each PE holds C = 4 anchors in SPM, so N = 4 * N_PE anchors are in flight.

Per step i the AC pushes anchor i's position and score, the record that replaces it (anchor i + N), and
a reduce seed. Every PE updates its anchors. The PE holding anchor i + 1 then puts its final score on
the reduce word, which reaches the AC through the tail. The AC owns the head, as spec 7.3 describes.

Score word: S = (f << 8) + (predecessor index mod 256), so one MAX updates score and pointer together.
An anchor with no predecessor keeps its own index in the low byte.

Memory record, 16 bytes: x, y, w, S0 = (w << 8) + (k mod 256). The host adds N zero records at the end.

ARGs: 0 records, 1 n, 2 gap scale (0.01 * average seed length, Q8), 3 max distance, 4 band, 5 output.
Output: S for each anchor. RESULT0: best S.
"""


def source():
    return """
.comp
upd: {I32} r10 = SUB(SP0,r1)
    {I32} r11 = SUB(SP0,r2)
    {I32} r12 = COPY(SP0)
    {I32} r13 = COPY(SP0) || r14 = ABS(SUB(r10,r11))
    {I32} r15 = MIN(r10,r11) || r16 = MAX(r10,r11)
    {I32} r17 = MIN(r15,r12) || r18 = MUL(r14,r6)
    {I32} r19 = LOG2(r14) || r20 = ADD(r3,r17)
    {I32} r18 = ADD(r18,r19)
    {I32} r20 = SUB(r20,r18)
    {I32} r21 = ADD(MUL(r20,r9), r4)
    {I32} r21 = MAX(r21,r13)
    {I32} r21 = CMPGT(r15,ZERO,r21,r13)
    {I32} r21 = CMPGT(r16,r7,r13,r21)
    {I32} r21 = CMPGT(r14,r8,r13,r21)
    {I32 END} SP1 = COPY(r21)
red: {I32 END} SOUT = MAX(SIN,r5)

.ctrl
# a0 slot of anchor i, a1 first slot of this PE, a2 one past its last, a3 N, a4 steps left
init:
    mv a4, link, fwd
    mv a5, link, fwd
    mv r6, a5
    mv a5, link, fwd
    mv r7, a5
    mv a5, link, fwd
    mv r8, a5
    li a5, 0
    lui a5, 1
    mv r9, a5
    mv a1, pecsr[0]
    add a1, a1, a1
    add a1, a1, a1
    addi a2, a1, 4
    mv a3, pecsr[1]
    add a5, a3, a3
    add a3, a5, a5
    # keep the first four records this PE sees, forward the rest
    mv a5, pecsr[1]
    mv a6, pecsr[0]
    sub a5, a5, a6
    addi a5, a5, -1
    add a5, a5, a5
    add a5, a5, a5
    add a5, a5, a5
    add a5, a5, a5
    li a6, 0
    rep 16
    mv spm[a6++], link
    rep a5
    mv a7, link, fwd
    li a0, 0
step:
    mv r1, link, fwd
    mv r2, link, fwd
    mv r3, link, fwd
    mv r4, link, fwd
    mv a5, link, fwd
    mv a6, link, fwd
    mv a7, link, fwd
    mv a8, link, fwd
    blt a0, a1, no_own
    bge a0, a2, no_own
    sub a9, a0, a1
    add a9, a9, a9
    add a9, a9, a9
    mv spm[a9+0], a5
    mv spm[a9+1], a6
    mv spm[a9+2], a7
    mv spm[a9+3], a8
no_own:
    li a10, 4 || li a11, 0
    li a12, 0 || li a13, 3
    li a14, 1
    lui a14, 4
    cset upd
    cwait
    addi a0, a0, 1
    blt a0, a3, no_wrap
    li a0, 0
no_wrap:
    li a5, 0
    mv r5, a5
    blt a0, a1, no_emit
    bge a0, a2, no_emit
    sub a9, a0, a1
    add a9, a9, a9
    add a9, a9, a9
    mv r5, spm[a9+3]
no_emit:
    li a10, 1
    cset red
    cwait
    addi a4, a4, -1
    li a5, 0
    blt a5, a4, step
    halt

.ac
    mv a0, acsr[1]
    li a15, 1
    blt a0, a15, bad
    mv a1, acsr[7]
    add a1, a1, a1
    add a1, a1, a1
    pestart init
    li a9, 0 || li a10, 4
    ts
    mv head, a0
    mv a5, acsr[2]
    mv head, a5
    mv a5, acsr[3]
    mv head, a5
    mv a5, acsr[4]
    mv head, a5
    # the first N records
    mv a6, acsr[0]
    add a7, a1, a1
    add a7, a7, a7
    hs
    mv a2, acsr[0]
    mv a3, acsr[5]
    mv a4, mem[a2+12]
    add a11, a1, a1
    add a11, a11, a11
    add a11, a11, a11
    add a11, a11, a11
    li a12, 0
    li a15, 0
step_ac:
    li a9, 0 || li a10, 8
    ts
    mv a13, mem[a2+0]
    mv head, a13
    mv a13, mem[a2+4]
    mv head, a13
    srli a13, a4, 8
    mv head, a13
    li a14, 255
    and a13, a12, a14
    mv head, a13
    add a13, a2, a11
    mv a14, mem[a13+0]
    mv head, a14
    mv a14, mem[a13+4]
    mv head, a14
    mv a14, mem[a13+8]
    mv head, a14
    mv a14, mem[a13+12]
    mv head, a14
    li a14, 0
    mv head, a14
    mv mem[a3+0], a4
    bge a15, a4, not_best
    addi a15, a4, 0
not_best:
    mv a4, tail
    addi a3, a3, 4 || addi a2, a2, 16
    addi a12, a12, 1
    blt a12, a0, step_ac
    pewait
    sync
    mv acsr[9], a15
    li a5, 0
    mv acsr[11], a5
    halt
bad:
    li a14, 3
    mv acsr[11], a14
    halt
"""


def lut():
    """LOG2 region: half of floor(log2 l), as minimap2's integer gap cost."""
    t = [0] * 256
    for e in range(32):
        for f in (0, 1):
            t[64 + 2 * e + f] = e >> 1
    return t
