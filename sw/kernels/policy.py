"""Policy Evaluation reference programs (spec 11.6)."""


def source(fmt):
    """fmt: F16, I16, I32. Row streams and V as in the spec tables."""
    i32 = fmt == 'I32'
    head = '' if not i32 else '    {I32} ZERO = COPY(SQ)\n'
    b0 = (f'{{{fmt}}} ZERO = COPY(SGW) || r3 = COPY(SGV)' if not i32 else '{I32} || r3 = COPY(SGV)')
    rowlen_extra = 2 if i32 else 1
    pack = 0 if i32 else 1
    vshift = 2 if i32 else 1   # bytes per value, log2
    return f"""
.comp
rows:
{head}    {b0}
    {{{fmt} LOOP}} ZERO = ADD(MUL(SGW,SGV), ACC)
    {{{fmt}}} r4 = SUB(ACC0, r3) || SQ = COPY(ACC0)
    {{{fmt} END}} r5 = MAX(ABS(r4), r5)
reduce: {{{fmt} END}} SOUT = MAX(SIN, r5)

.ctrl
# parameters: row image, stride, V, S_P, D, words per broadcast
init:
    mv a0, link, fwd
    mv a1, link, fwd
    mv a2, link, fwd
    mv a3, link, fwd
    mv a4, link, fwd
    mv a5, link, fwd
    mv a6, pecsr[0]
    # a0 += p * stride ; a2 += p * S_P * value bytes
    li a7, 0
    addi a8, a3, 0
    {'add a8, a8, a8' + chr(10) + '    add a8, a8, a8' if i32 else 'add a8, a8, a8'}
ini_lp:
    bge a7, a6, ini_done
    add a0, a0, a1 || add a2, a2, a8
    addi a7, a7, 1
    jmp ini_lp
ini_done:
    # a1 = row stream words = S_P * (D + {rowlen_extra})
    li a1, 0 || li a7, 0
    addi a8, a4, {rowlen_extra}
len_lp:
    bge a7, a3, len_done
    add a1, a1, a8
    addi a7, a7, 1
    jmp len_lp
len_done:
    halt
sweep:
    li a7, 0
    rep a5
    mv spm[a7++], link, fwd
    li a7, 0
    mv r5, a7
    mv sqcfg[0], a0
    mv sqcfg[1], a1
    mv sqcfg[2], a2
    li a7, {pack}
    mv sqcfg[4], a7
    mv sqcfg[3], a3
    addi a10, a3, 0 || addi a11, a4, 0
    li a12, 0 || li a13, 0
    li a14, 0 || li a15, 0
    cset rows
    cwait
    li a10, 1
    cset reduce
    cwait
    halt

.ac
    mv a0, acsr[1]
    mv a1, acsr[7]
    # a2 = S_pad, a3 = words per broadcast
    li a2, 0 || li a4, 0
pad_lp:
    bge a4, a1, pad_done
    add a2, a2, a0
    addi a4, a4, 1
    jmp pad_lp
pad_done:
    {'addi a3, a2, 0' if i32 else 'srli a3, a2, 1'}
    pestart init
    li a9, 0 || li a10, 6
    ts
    mv a4, acsr[0]
    mv head, a4
    mv a4, acsr[6]
    mv head, a4
    mv a4, acsr[3]
    mv head, a4
    mv head, a0
    mv a4, acsr[2]
    mv head, a4
    mv head, a3
    pewait
    sync
    li a11, 0
    mv a12, acsr[4]
    mv a13, acsr[5]
    li a14, 3
loop:
    pestart sweep
    li a9, 0 || addi a10, a3, 0
    ts
    mv a6, acsr[3]
    addi a7, a3, 0
    hs
    li a4, 0
    mv head, a4
    mv a15, tail
    pewait
    addi a11, a11, 1
    mv a4, acsr[12]
    and a4, a4, a14
    li a5, 0
    bne a4, a5, nonfinite
    blt a15, a12, ok
    beq a11, a13, notconv
    yield
    jmp loop
ok:
    li a4, 0
    jmp done
notconv:
    li a4, 1
    jmp done
nonfinite:
    li a4, 2
done:
    sync
    mv acsr[9], a11
    mv acsr[10], a15
    mv acsr[11], a4
    halt
"""
