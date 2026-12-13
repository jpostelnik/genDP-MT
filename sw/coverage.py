#!/usr/bin/env python3
"""Instruction coverage of the reference programs: spec 17.3, measured rather than traced by hand."""
import os, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import gmt_cases as C
from gmt_asm import OPS, CTRL, LOC, OPER, FMT


def decode(img):
    h = struct.unpack_from('<8I', img, 0)
    n_ac, n_ct, n_co = h[2:5]
    o = 32
    ac = [struct.unpack_from('<Q', img, o + 8 * i)[0] for i in range(n_ac)]
    o += -(-8 * n_ac // 16) * 16
    ct = [struct.unpack_from('<Q', img, o + 8 * i)[0] for i in range(n_ct)]
    o += -(-8 * n_ct // 16) * 16
    return ac, ct, [int.from_bytes(img[o + 16 * i:o + 16 * i + 16], 'little') for i in range(n_co)]


def scan(images):
    u = dict(comp=set(), fmt=set(), opnd=set(), out=set(), ctrl_pe=set(), ctrl_ac=set(), src=set(), dst=set(), mvflag=set(), flag=set())
    names = {v: k for k, v in OPS.items()}
    onames = {v: k for k, v in OPER.items()}
    fnames = {v: k for k, v in FMT.items()}
    cnames = {v: k for k, v in CTRL.items()}
    lnames = {v: k for k, v in LOC.items()}
    for img in images:
        ac, ct, co = decode(img)
        for w in co:
            for sl in (w & ((1 << 59) - 1), w >> 59 & ((1 << 59) - 1)):
                if sl >> 42 & 31 == 15:
                    continue
                for pos, sh in (('A', 52), ('B', 47), ('C', 42)):
                    u['comp'].add((names[sl >> sh & 31], pos, fnames[sl >> 57 & 3]))
                u['fmt'].add(fnames[sl >> 57 & 3])
                for i in range(6):
                    a = sl >> (36 - 6 * i) & 63
                    u['opnd'].add(onames.get(a, 'r'))
                u['out'].add(onames.get(sl & 63, 'r'))
            for b, nm in ((118, 'LOOP'), (119, 'FWD'), (120, 'END')):
                if w >> b & 1:
                    u['flag'].add(nm)
        for prog, key in ((ct, 'ctrl_pe'), (ac, 'ctrl_ac')):
            for w in prog:
                for x in (w & 0xFFFFFFFF, w >> 32):
                    op = x >> 27
                    u[key].add(cnames.get(op, op))
                    if op == 5:
                        u['src'].add((key, lnames.get(x >> 19 & 15, 'res')))
                        u['dst'].add((key, lnames.get(x >> 23 & 15, 'res')))
                        if x >> 8 & 1:
                            u['mvflag'].add('inc')
                        if x >> 5 & 1:
                            u['mvflag'].add('fwd')
                        if x >> 6 & 3:
                            u['mvflag'].add('half')
                        if x & 31:
                            u['mvflag'].add('off')
    return u


if __name__ == '__main__':
    imgs = [C.image_nussinov(f) for f in ('I16', 'F16', 'I32')] + [C.image_policy(f) for f in ('F16', 'I16', 'I32')] + \
           [C.image_bsw(f) for f in ('I16', 'I32')] + [C.image_pairhmm(), C.image_chain(), C.image_poa()]
    u = scan(imgs)
    allc = sorted(set(CTRL) - {'sync', 'yield', 'pestart', 'pewait', 'hs', 'ts'})
    print('compute ops never used in any position:', sorted(set(OPS) - {k[0] for k in u['comp']}))
    print('operands never read:', sorted(set(OPER) - u['opnd'] - {'SOUT', 'SW0', 'SW1'}))
    print('destinations never written:', sorted({'ZERO', 'SOUT', 'SP0', 'SP1', 'SQ', 'SLAST', 'SW0', 'SW1', 'r'} - u['out'] - {'SIN'}), '(SIN and SOUT share code 33)')
    print('PE control ops unused:', sorted(set(allc) - {str(x) for x in u['ctrl_pe']}))
    print('AC control ops unused:', sorted((set(CTRL) - {'cwait', 'cset'}) - {str(x) for x in u['ctrl_ac']}))
    print('MV sources:', sorted(u['src']))
    print('MV destinations:', sorted(u['dst']))
    print('MV flags:', sorted(u['mvflag']))
    print('bundle flags:', sorted(u['flag']))
