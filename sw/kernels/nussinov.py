"""Nussinov reference programs (spec 11.5). I16 and F16 share one source; I32 has its own stream.

The AC and PE code work in strip-relative columns: JR = j - i_top. With R = 2 * N_PE this gives
A_j = max(0, (JR >> 1) - (N_PE - 1)), q0 - i_top/2 = max(JR >> 1, N_PE - 1), and the TS destination
col_base(j) + A_j, for every column (checked against the spec formulas in sw/test_iss.py).
"""
NEUT = {'I16': 0x80008000, 'F16': 0xFC00FC00, 'I32': 0x80000000}

PE_REGS = """
.equ JR a0
.equ E0 a1
.equ NR a2
.equ LL a3
.equ PP a4
.equ NP1 a5
.equ SZ a6
.equ KK a7
.equ NEU a15
"""


def row_consts(e, lim, d, c, tag):
    """lim, d, c for one row with j - i in ARF register e. Uses a8 and a9."""
    return f"""
    li a8, 0
    bge LL, {e}, {tag}_l
    li a8, 0x7fff
{tag}_l: mv {lim}, a8
    li a8, 0 || li a9, 0
    bge a9, {e}, {tag}_d
    addi a8, KK, 0
{tag}_d: mv {d}, a8
    li a8, 0
    beq {e}, a8, {tag}_c
    addi a8, NEU, 0
{tag}_c: mv {c}, a8
"""


def column32(par, base, blk):
    """I32 column: one value per word; row stores use a one-bundle store block, since SW writes a lane."""
    lim0, lim1, d0, d1, c0, c1 = [f'r{base + i}' for i in range(6)]
    return f"""
col_{par}:
    bge JR, NR, finish
    addi a8, LL, 2
    blt a8, E0, fast_{par}
    addi a13, E0, 1
    {row_consts('E0', lim0, d0, c0, 'r0' + par)}
    {row_consts('a13', lim1, d1, c1, 'r1' + par)}
fast_{par}:
    sub a11, JR, NP1 || addi a12, JR, -1
    bge JR, NP1, pos_{par}
    li a11, 0 || addi a12, NP1, -1
pos_{par}:
    add a11, a11, PP || add a13, a12, SZ
    cset {blk}
    addi a12, JR, 0 || add a13, JR, SZ
    cset store
    addi JR, JR, 1 || addi E0, E0, 1
"""


def column(par, base, blk, vpw_shift):
    """Control code for one column of parity par. RF constants at base..base+5."""
    lim0, lim1, d0, d1, c0, c1 = [f'r{base + i}' for i in range(6)]
    lane = 'add a8, a8, KK\n    addi a8, a8, -1\n' if par == 'e' else ''
    return f"""
col_{par}:
    bge JR, NR, finish
    # steady state: this parity's constants are final once E0 > L + 2
    addi a8, LL, 2
    blt a8, E0, fast_{par}
    addi a13, E0, 1
    {row_consts('E0', lim0, d0, c0, 'r0' + par)}
    {row_consts('a13', lim1, d1, c1, 'r1' + par)}
fast_{par}:
    srli a12, JR, 1
    sub a11, a12, NP1
    bge a12, NP1, pos_{par}
    li a11, 0 || addi a12, NP1, 0
pos_{par}:
    add a11, a11, PP || add a13, a12, SZ
    addi a8, JR, 1
    srli a8, a8, 1
    {lane}
    add a9, a8, SZ
    cset {blk} || addi JR, JR, 1
    addi E0, E0, 1
"""


def source(fmt, pad=False):
    """pad=True rounds each column up to a whole line: an experiment, not the spec layout (see README)."""
    f = fmt
    pad_a5 = 'addi a5, a5, 15\n    srli a5, a5, 4\n    add a5, a5, a5\n    add a5, a5, a5\n    add a5, a5, a5\n    add a5, a5, a5\n    ' if pad else ''
    pad_a14 = pad_a5.replace('a5', 'a14')
    i32 = fmt == 'I32'
    block32 = lambda name, lim0, lim1, d0, d1, c0, c1: f"""
{name}: {{I32 FWD}} r2 = COPY(SIN)
    {{I32}} r4 = MIN(MATCH(r0,r2), {lim0}) || r5 = MIN(MATCH(r1,r2), {lim1})
    {{I32}} ZERO = ADD(MAX(SLAST,ZERO), r4) || ZERO = ADD(MAX(r9,ZERO), r5)
    {{I32 LOOP FWD}} ZERO = MAX(ADD(SIN,SP0), ACC) || ZERO = MAX(ADD(SIN,SP1), ACC)
    {{I32}} r7 = HMAX(ACC) || r8 = HMAX(ACC)
    {{I32}} r9 = CMPGT({d0},ZERO,r7,{c0}) || r8 = MAX(r7,r8)
    {{I32}} SOUT = COPY(r9) || r10 = CMPGT({d1},ZERO,r8,{c1})
    {{I32 END}} SOUT = COPY(r10)
"""
    block = block32 if i32 else lambda name, lim0, lim1, d0, d1, c0, c1: f"""
{name}: {{{f} FWD}} r2 = COPY(SIN)
    {{I32}} r4 = MIN(MATCH(r0,r2), {lim0}) || r5 = MIN(MATCH(r1,r2), {lim1})
    {{{f}}} ZERO = ADD(MAX(SLAST,ZERO), r4) || ZERO = ADD(MAX(r9,ZERO), r5)
    {{{f} LOOP FWD}} ZERO = MAX(ADD(SIN,SP0), ACC) || ZERO = MAX(ADD(SIN,SP1), ACC)
    {{{f}}} r7 = HMAX(ACC) || r8 = HMAX(ACC)
    {{{f}}} r9 = CMPGT({d0},ZERO,r7,{c0}) || r8 = MAX(r7,r8)
    {{{f}}} SW0 = COPY(r9) || r10 = CMPGT({d1},ZERO,r8,{c1})
    {{{f} END}} SOUT = PACK(r10,r9) || SW1 = COPY(r10)
"""
    return PE_REGS + f"""
.comp
{block('blk_e', 'r16', 'r17', 'r18', 'r19', 'r20', 'r21')}
{block('blk_o', 'r22', 'r23', 'r24', 'r25', 'r26', 'r27')}
init: {{I32 END}} SLAST = COPY(r9)
{'store: {I32 END} SP0 = COPY(r9) || SP1 = COPY(r10)' if i32 else ''}

.ctrl
# ---- zero the SPM window, once per task
zero:
    mv a2, link, fwd
    add a3, a2, a2 || li a0, 0
    li a1, 0
    rep a3
    mv spm[a1++], a0
    halt
# ---- strip entry: i_top, n, L, SPM_SIZE arrive through the chain
strip:
    mv a8, link, fwd
    mv NR, link, fwd
    mv LL, link, fwd
    mv SZ, link, fwd
    mv PP, pecsr[0]
    mv NP1, pecsr[1]
    sub NR, NR, a8 || li JR, 0
    # E0 = j - i0 at JR = 0 is 2p + 1 - 2 * N_PE
    add a8, PP, PP || add a9, NP1, NP1
    sub E0, a8, a9
    addi E0, E0, 1
    addi NP1, NP1, -1
    # forward the symbols of the PEs after this one, keep two
    sub a8, NP1, PP
    add a8, a8, a8
    {'add PP, PP, PP || add NP1, NP1, NP1' if i32 else 'nop'}
    {'addi NP1, NP1, 1' if i32 else 'nop'}
    rep a8
    mv a9, link, fwd
    mv r1, link
    mv r0, link
    # neutral into r9, then SLAST
    li NEU, {NEUT[fmt] & 0xffff:#x}
    lui NEU, {NEUT[fmt] >> 16:#x}
    li KK, 1
    lui KK, 1
    mv r9, NEU
    li a10, 0
    li a14, -1
    cset init
    {column32('e', 16, 'blk_e') if i32 else column('e', 16, 'blk_e', 0)}
    {column32('o', 22, 'blk_o') if i32 else column('o', 22, 'blk_o', 0)}
    jmp col_e
finish:
    cwait
    halt

.ac
    mv a12, acsr[1]
    mv a4, acsr[7]
    mv a14, acsr[4]
    li a0, 0
    bne a14, a0, have_sz
    li a14, 256
have_sz:
    # bad arguments: n < 1, or n > 2 * SPM_SIZE - 2
    li a15, 1
    blt a12, a15, bad
    {'addi a15, a14, 0' if i32 else 'add a15, a14, a14'}
    addi a15, a15, -2
    blt a15, a12, bad
    # zero the window
    pestart zero
    li a9, 0 || li a10, 1
    ts
    mv head, a14
    pewait
    sync
    # i_top of the last strip, and its column base
    add a15, a4, a4
    mv a13, acsr[3]
    li a0, 0 || li a1, 0
base_lp:
    add a14, a0, a15
    bge a14, a12, base_done
base_col:
    {'addi a5, a1, 0' if i32 else 'srli a5, a1, 1'}
    addi a5, a5, 1
    {pad_a5}
    add a5, a5, a5
    add a5, a5, a5
    add a13, a13, a5
    addi a1, a1, 1
    blt a1, a14, base_col
    addi a0, a14, 0
    jmp base_lp
base_done:
strip_lp:
    pestart strip
    li a9, 0 || li a10, 4
    ts
    mv head, a0
    mv head, a12
    mv a14, acsr[2]
    mv head, a14
    mv a14, acsr[4]
    li a11, 0
    bne a14, a11, sz2
    li a14, 256
sz2:
    mv head, a14
    # symbols of this strip
    mv a6, acsr[0]
    add a3, a0, a0
    add a3, a3, a3
    add a3, a3, a6
    addi a6, a3, 0 || add a7, a15, a0
    sub a7, a7, a0
    hs
    addi a1, a0, 0 || li a11, 0
    addi a2, a13, 0
col_lp:
    # two slots throughout: the AC must beat the column time, or the HS queue runs dry (spec 11.5)
    bge a1, a12, col_done || {'addi a14, a11, 0' if i32 else 'srli a14, a11, 1'}
    sub a7, a14, {'a15' if i32 else 'a4'} || mv a5, mem[a3+0]
    addi a7, a7, 1 || li a8, 0
    bge a7, a8, a_pos || addi a6, a2, 0
    li a7, 0
a_pos:
    hs hdr || li a9, 0
    # inv
    bge a11, a15, inv_done || addi a10, a15, -1
    sub a9, a10, a11
    {'nop' if i32 else 'srli a9, a9, 1'}
inv_done:
    # skip = 1 + A + inv, count = rows - inv, destination = column base + 4 A
    add a10, a7, a9 || sub a9, {'a15' if i32 else 'a4'}, a9
    addi a10, a10, 1 || add a8, a7, a7
    add a8, a8, a8 || {'addi a14, a1, 0' if i32 else 'srli a14, a1, 1'}
    add a8, a8, a2 || addi a14, a14, 1
    {pad_a14}
    ts || add a14, a14, a14
    add a14, a14, a14 || addi a1, a1, 1
    add a2, a2, a14 || addi a11, a11, 1
    jmp col_lp || addi a3, a3, 4
col_done:
    pewait
    sync
    # next strip up: i_top -= R, column base walks back R columns
    li a14, 0
    beq a0, a14, all_done
    sub a14, a0, a15
back_col:
    addi a0, a0, -1
    {'addi a5, a0, 0' if i32 else 'srli a5, a0, 1'}
    addi a5, a5, 1
    {pad_a5}
    add a5, a5, a5
    add a5, a5, a5
    sub a13, a13, a5
    blt a14, a0, back_col
    jmp strip_lp
all_done:
    mv a14, mem[a2-4]
    mv acsr[9], a14
    li a14, 0
    mv acsr[11], a14
    halt
bad:
    li a14, 3
    mv acsr[11], a14
    halt
"""


def lut(pair_scores, fmt='I16'):
    """pair_scores: dict of (sym, sym) -> score bits."""
    t = [0] * 256
    for (a, b), s in pair_scores.items():
        t[8 * a + b] = s
    return t
