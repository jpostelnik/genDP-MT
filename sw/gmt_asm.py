#!/usr/bin/env python3
"""GenDP-MT assembler and image packer (spec 13.4).

Source sections:  .ac  .ctrl  .comp.  Control bundles: `slot [|| slot]`.
Compute bundles:  `{I16 LOOP FWD END} dst = EXPR [|| dst = EXPR]`. Formats: I32 (default), I16, F16, I8.
`.equ NAME value` defines a constant. `#` starts a comment.
"""
import re, struct, sys

OPS = dict(ADD=0, SUB=1, MUL=2, CARRY=3, BORROW=4, MAX=5, MIN=6, LSH16=7, RSH16=8, COPY=9, MATCH=10,
           LOG2=11, LOGSUM=12, CMPGT=13, CMPEQ=14, NOP=15, ACC=17, HMAX=18, PACK=19, ABS=20)
OPER = dict(ZERO=32, SIN=33, SOUT=33, SP0=34, SP1=35, SQ=36, SGW=37, SGV=38, SLAST=39, ACC0=40, ACC1=41,
            PEID=42, SW0=43, SW1=44)
FMT = dict(I32=0, I16=1, F16=2, I8=3)
LOC = dict(rf=0, arf=1, spm=2, lut=3, link=4, sq=5, sqcfg=6, pecsr=7, head=9, tail=10, loop=11, mem=12, acsr=13)
CTRL = dict(add=0, sub=1, addi=2, lui=3, li=4, mv=5, rep=6, cwait=7, bne=8, beq=9, bge=10, blt=11, jmp=12,
            cset=13, nop=14, halt=15, sync=17, **{'yield': 18}, pestart=19, pewait=20, hs=21, ts=22, **{'and': 23},
            srli=24)
A_ONLY = {'MUL', 'CMPGT', 'CMPEQ', 'MATCH', 'LOG2', 'LOGSUM'}
UNARY = {'COPY', 'ABS', 'LSH16', 'RSH16', 'LOG2', 'LOGSUM'}
MAGIC_IMG = 0x474D5449
# Default code memory depths in rtl/gmt_pkg.sv; the loader rejects a larger image (spec 3.2, 10.4)
AC_CTRL_WORDS, CTRL_WORDS, COMP_WORDS = 512, 256, 32


class AsmError(Exception):
    pass


def split_args(s):
    """Split on commas at parenthesis depth 0."""
    out, depth, cur = [], 0, ''
    for ch in s:
        if ch in '([':
            depth += 1
        if ch in ')]':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


class Assembler:
    def __init__(self, defs=None):
        self.equ = dict(defs or {})

    def val(self, tok):
        tok = tok.strip()
        expr = re.sub(r'[A-Za-z_]\w*', lambda m: str(self.equ[m.group(0)]) if m.group(0) in self.equ else m.group(0), tok)
        try:
            return int(eval(expr, {'__builtins__': {}}, {}))
        except Exception:
            raise AsmError(f'bad value {tok!r}')

    # ---- compute
    def operand(self, tok):
        tok = tok.strip()
        m = re.fullmatch(r'r(\d+)', tok)
        if m:
            return int(m.group(1))
        if tok in self.equ:
            return self.operand(str(self.equ[tok]))
        if tok in OPER:
            return OPER[tok]
        raise AsmError(f'bad operand {tok!r}')

    def call(self, e):
        m = re.fullmatch(r'(\w+)\((.*)\)', e.strip(), re.S)
        if not m:
            return None
        return m.group(1), split_args(m.group(2))

    def side_a(self, e, s):
        c = self.call(e)
        if c is None:
            s['op0'] = OPS['COPY']
            s['in'][0] = self.operand(e)
            return
        name, args = c
        s['op0'] = OPS[name]
        for i, a in enumerate(args):
            s['in'][i] = self.operand(a)

    def side_b(self, e, s):
        if e.strip() == 'ACC':
            s['op1'] = OPS['ACC']
            return
        c = self.call(e)
        if c is None:
            s['op1'] = OPS['COPY']
            s['in'][4] = self.operand(e)
            return
        name, args = c
        s['op1'] = OPS[name]
        for i, a in enumerate(args):
            s['in'][4 + i] = self.operand(a)

    def slot(self, text, fmt):
        dst, expr = text.split('=', 1)
        s = dict(fmt=fmt, op0=OPS['NOP'], op1=OPS['NOP'], op2=OPS['COPY'], **{'in': [32] * 6})
        s['out'] = self.operand(dst)
        name, args = self.call(expr)
        if name in UNARY and len(args) == 1 and self.call(args[0]) is not None:
            s['op2'] = OPS[name]
            self.side_a(args[0], s)
        elif name in A_ONLY or (name in UNARY and len(args) == 1):
            self.side_a(expr, s)
        elif name == 'HMAX':
            s['op2'] = OPS['HMAX']
            self.side_b(args[0], s)
        else:
            if len(args) != 2:
                raise AsmError(f'{text}: two arguments expected')
            s['op2'] = OPS[name]
            self.side_a(args[0], s)
            self.side_b(args[1], s)
        v = s['fmt'] << 57 | s['op0'] << 52 | s['op1'] << 47 | s['op2'] << 42
        for i in range(6):
            v |= s['in'][i] << (36 - 6 * i)
        return v | s['out']

    NOP_SLOT = (15 << 52) | (15 << 47) | (15 << 42)

    def comp_bundle(self, line):
        m = re.match(r'\{([^}]*)\}\s*(.*)', line)
        flags = m.group(1).split()
        fmt = 0
        loop = fwd = end = 0
        for f in flags:
            if f in FMT:
                fmt = FMT[f]
            elif f == 'LOOP':
                loop = 1
            elif f == 'FWD':
                fwd = 1
            elif f == 'END':
                end = 1
            else:
                raise AsmError(f'bad flag {f}')
        parts = [p.strip() for p in m.group(2).split('||')]
        s0 = self.slot(parts[0], fmt) if parts[0] else self.NOP_SLOT
        s1 = self.slot(parts[1], fmt) if len(parts) > 1 and parts[1] else self.NOP_SLOT
        return s0 | s1 << 59 | loop << 118 | fwd << 119 | end << 120

    # ---- control
    def areg(self, t):
        t = t.strip()
        if t in self.equ and isinstance(self.equ[t], str):
            t = self.equ[t]
        m = re.fullmatch(r'a(\d+)', t)
        if not m:
            raise AsmError(f'bad address register {t!r}')
        return int(m.group(1))

    def mv_operand(self, t):
        t = t.strip()
        if t in self.equ and isinstance(self.equ[t], str):
            t = self.equ[t]
        m = re.fullmatch(r'r(\d+)', t)
        if m:
            return dict(loc='rf', idx=int(m.group(1)))
        m = re.fullmatch(r'a(\d+)', t)
        if m:
            return dict(loc='arf', idx=int(m.group(1)))
        m = re.fullmatch(r'(spm|lut|mem)\[a(\d+)([+-]\w+)?(\+\+)?\]', t)
        if m:
            off = self.val(m.group(3)) if m.group(3) else 0
            return dict(loc=m.group(1), areg=int(m.group(2)), off=off, inc=1 if m.group(4) else 0)
        m = re.fullmatch(r'(sqcfg|pecsr|acsr)\[(\w+)\]', t)
        if m:
            return dict(loc=m.group(1), idx=self.val(m.group(2)))
        if t in ('link', 'sq', 'head', 'tail', 'loop'):
            return dict(loc=t)
        raise AsmError(f'bad mv operand {t!r}')

    def ctrl_slot(self, text, labels, pc, comp_labels):
        toks = text.strip().split(None, 1)
        op = toks[0]
        args = split_args(toks[1]) if len(toks) > 1 else []
        code = CTRL[op]
        w = code << 27

        def imm15(v):
            return v & 0x7FFF

        def rel(lbl):
            return labels[lbl] - pc if lbl in labels else self.val(lbl)

        if op in ('add', 'sub', 'and'):
            return w | self.areg(args[0]) << 23 | self.areg(args[1]) << 19 | self.areg(args[2]) << 15
        if op in ('addi', 'srli'):
            return w | self.areg(args[0]) << 23 | self.areg(args[1]) << 19 | imm15(self.val(args[2]))
        if op in ('li', 'lui'):
            return w | self.areg(args[0]) << 23 | (self.val(args[1]) & 0xFFFF)
        if op == 'rep':
            if re.fullmatch(r'a\d+', args[0]) or (args[0] in self.equ and isinstance(self.equ[args[0]], str)):
                return w | self.areg(args[0]) << 23
            return w | (self.val(args[0]) & 0xFFFF)
        if op in ('bne', 'beq', 'bge', 'blt'):
            return w | self.areg(args[0]) << 19 | self.areg(args[1]) << 15 | imm15(rel(args[2]))
        if op == 'jmp':
            return w | imm15(rel(args[0]))
        if op == 'cset':
            return w | (comp_labels[args[0]] if args[0] in comp_labels else self.val(args[0]))
        if op == 'pestart':
            return w | (self.pe_labels[args[0]] if args[0] in self.pe_labels else self.val(args[0]))
        if op == 'hs':
            return w | (1 if args and args[0] == 'hdr' else 0)
        if op == 'mv':
            d = self.mv_operand(args[0])
            s = self.mv_operand(args[1])
            fwd = half = 0
            for f in args[2:]:
                if f == 'fwd':
                    fwd = 1
                elif f.startswith('half='):
                    half = int(f[5:]) + 1
                else:
                    raise AsmError(f'bad mv flag {f}')
            mem = ('spm', 'lut', 'mem')
            ar, rr, off, inc = 0, 0, 0, 0
            memside = d if d['loc'] in mem else (s if s['loc'] in mem else None)
            if memside:
                ar, off, inc = memside['areg'], memside['off'], memside['inc']
            for x in (d, s):
                if x['loc'] == 'arf':
                    if memside:
                        rr = x['idx']
                    else:
                        ar = x['idx']
                elif x['loc'] in ('rf', 'sqcfg', 'pecsr', 'acsr'):
                    rr = x['idx']
            return (w | LOC[d['loc']] << 23 | LOC[s['loc']] << 19 | ar << 15 | rr << 9 | inc << 8 | half << 6
                    | fwd << 5 | (off & 31))
        return w

    def ctrl_block(self, lines, comp_labels):
        labels, items = {}, []
        for ln in lines:
            while True:
                m = re.match(r'(\w+):\s*(.*)', ln)
                if not m:
                    break
                labels[m.group(1)] = len(items)
                ln = m.group(2)
            if ln.strip():
                items.append(ln)
        out = []
        for pc, ln in enumerate(items):
            parts = [p.strip() for p in ln.split('||')]
            s0 = self.ctrl_slot(parts[0], labels, pc, comp_labels)
            s1 = self.ctrl_slot(parts[1], labels, pc, comp_labels) if len(parts) > 1 else (CTRL['nop'] << 27)
            out.append(s0 | s1 << 32)
        return out, labels

    def assemble(self, text):
        sec = {'.ac': [], '.ctrl': [], '.comp': []}
        cur = None
        for raw in text.splitlines():
            ln = raw.split('#')[0].strip()
            if not ln:
                continue
            if ln in sec:
                cur = ln
            elif ln.startswith('.equ'):
                _, k, v = ln.split(None, 2)
                self.equ[k] = v.strip() if re.fullmatch(r'[ar]\d+', v.strip()) else self.val(v)
            else:
                sec[cur].append(ln)
        comp, comp_labels = [], {}
        for ln in sec['.comp']:
            m = re.match(r'(\w+):\s*(.*)', ln)
            if m:
                comp_labels[m.group(1)] = len(comp)
                ln = m.group(2)
            if ln:
                comp.append(self.comp_bundle(ln))
        self.pe_labels = {}
        ctrl, self.pe_labels = self.ctrl_block(sec['.ctrl'], comp_labels)
        ac, _ = self.ctrl_block(sec['.ac'], comp_labels)
        return ac, ctrl, comp


def pad16(b):
    return b + bytes(-len(b) % 16)


def pack_image(kernel_id, ac, ctrl, comp, lut, sat=0, qshift=0, lshift=0):
    kmode = sat | qshift << 1 | lshift << 6
    hdr = struct.pack('<8I', MAGIC_IMG, kernel_id | kmode << 16, len(ac), len(ctrl), len(comp), len(lut), 0, 0)
    body = pad16(b''.join(struct.pack('<Q', x) for x in ac))
    body += pad16(b''.join(struct.pack('<Q', x) for x in ctrl))
    body += b''.join(x.to_bytes(16, 'little') for x in comp)
    body += pad16(b''.join(struct.pack('<H', x & 0xFFFF) for x in lut))
    return hdr + body


def build(kernel_id, text, lut, defs=None, **km):
    ac, ctrl, comp = Assembler(defs).assemble(text)
    assert len(ac) <= AC_CTRL_WORDS and len(ctrl) <= CTRL_WORDS and len(comp) <= COMP_WORDS, (len(ac), len(ctrl), len(comp))
    return pack_image(kernel_id, ac, ctrl, comp, lut, **km)
