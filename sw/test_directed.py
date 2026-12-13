#!/usr/bin/env python3
"""Directed tests for RTL the rest of the regression never executes (found with coverage/).

Each case targets lines listed in a coverage report's uncovered.txt:

  illegal control pairs  gmt_ctrl_core.sv  two-slot MV combinations that must raise ILLEGAL_CTRL
  slot-1 and TS windows  gmt_ac.sv, gmt_pe.sv  WINDOW from the second slot, and from a TS descriptor
  FP16 inf - inf         gmt_f16_add.sv  invalid add: canonical NaN 0x7E00 and the NV flag (spec 4.4)
  PACK16 tail            gmt_sq.sv  odd final value written with lane 1 unchanged, extra words dropped (5.9)
  per-context CSRs       gmt_csr.sv  PC, DESC, RUN high word, and an unmapped offset reading 0 (10.2)
  image payload error    gmt_loader.sv  AXI error after the header, reported at the end of the load

Usage: sw/test_directed.py [--pe N]
"""
import argparse, os, re, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import gmt_cases as C
import rtl_run
from gmt_asm import Assembler, pack_image
from test_rtl import MEMSZ, base_script, fault_case, ld32, raw_image

BASE, SIZE = 0x10000, 0x100000
OUT = BASE + 0x8000
FILL = 0xAAAAAAAA


def image(src, lut=()):
    ac, ct, co = Assembler().assemble(src)
    return pack_image(300, ac, ct, co, list(lut))


def run_alone(img, pe, reads=(), err=None, fill_words=0):
    """One task on its own. Returns rc, simulator output, memory after the run, status record."""
    mem = bytearray(MEMSZ)
    ia = 0x8000
    mem[ia:ia + len(img)] = img
    lay = C.Layout(mem, BASE)
    desc = lay.alloc(64)
    stat = lay.alloc(32)
    C.descriptor(mem, desc, 300, ia, len(img), BASE, SIZE, [], stat)
    struct.pack_into('<I', mem, stat, 0xDEAD)
    for i in range(fill_words):
        struct.pack_into('<I', mem, OUT + 4 * i, FILL)
    sc = base_script() + ([f'err {err[0]:x} {err[1]:x}'] if err else []) + \
        [f'csr 18 {desc:x}', 'run 200000'] + [f'read {r:x}' for r in reads]
    rc, out, res = rtl_run.run(mem, pe, sc, [(0, MEMSZ)])
    m = bytearray(res[0]) if 0 in res else mem
    return rc, out, m, struct.unpack_from('<8I', m, stat), desc


def report(name, probs):
    print('ok  ' if not probs else 'FAIL', name, probs if probs else '')
    return 1 if probs else 0


def pe_prog(body):
    return '.ctrl\ngo:\n' + body + '    halt\n.ac\n    pestart go\n    pewait\n    halt\n'


def illegal_pairs(pe):
    """Spec 6.3: one bundle may not use the same port twice. Each pair must fault at its own PC."""
    f = 0
    pe_cases = [
        ('two RF reads', '    mv a0, r1 || mv a1, r2\n'),
        ('two RF writes', '    mv r1, a0 || mv r2, a1\n'),
        ('two SPM accesses', '    mv a0, spm[a1+0] || mv a2, spm[a3+0]\n'),
        ('two link pops', '    mv a0, link || mv a1, link\n'),
        ('two link pushes', '    mv link, a0 || mv link, a1\n'),
        ('forward and push on one link', '    mv a0, link, fwd || mv link, a1\n'),
        ('two SQ pops', '    mv a0, sq || mv a1, sq\n'),
    ]
    for name, body in pe_cases:
        ac, ct, co = Assembler().assemble(pe_prog(body))
        f += fault_case(f'ILLEGAL_CTRL PE {name}', raw_image(ac, ct, co), 1, pe, want_detail=0)
    ac_cases = [
        ('two memory stores', '    mv mem[a0+0], a1 || mv mem[a2+0], a3\n'),
        ('two head pushes', '    mv head, a0 || mv head, a1\n'),
        ('two tail pops', '    mv a0, tail || mv a1, tail\n'),
    ]
    for name, body in ac_cases:
        ac, ct, co = Assembler().assemble('.ac\n' + body + '    halt\n')
        f += fault_case(f'ILLEGAL_CTRL AC {name}', raw_image(ac, ct, co), 1, pe, want_detail=0)
    return f


def windows(pe):
    """WINDOW from slot 1 of a bundle, and from a TS descriptor (spec 8.3). The faulting task's
    window is [0x200000, 0x210000), so address 0x100 is outside it."""
    f = 0
    ac, ct, co = Assembler().assemble('.ac\n    li a0, 0x100\n    nop || mv a1, mem[a0+0]\n    halt\n')
    f += fault_case('WINDOW AC memory read in slot 1', raw_image(ac, ct, co), 3, pe, want_detail=1)
    ac, ct, co = Assembler().assemble(pe_prog('    li a0, 300\n    nop || mv a1, lut[a0+0]\n'))
    f += fault_case('WINDOW PE LUT read in slot 1', raw_image(ac, ct, co), 3, pe, want_detail=1)
    top = 0x210000
    ac, ct, co = Assembler().assemble('.ac\n' + ld32('a8', top - 16) + ld32('a9', 0x80000001) + '    ts\n    halt\n')
    f += fault_case('WINDOW TS, count 2^31+1', raw_image(ac, ct, co), 3, pe, want_detail=4)
    return f


def fp16_and_pack16(pe):
    """Every PE adds +inf and -inf in both FP16 lanes, then writes through the SQ in PACK16 mode:
    3 values, so the last is odd, then one value too many. Per PE, 8 bytes at OUT + 8 * PEID:
      word 0 = 0x1234 << 16 | 0x7E00   (NaN from lane 0, then 0x1234)
      word 1 = 0xAAAA << 16 | 0x5678   (odd final value: lane 1 keeps its old contents)
    The extra value must not reach memory, and NV must be set (spec 4.4, 5.9)."""
    src = f""".comp
b: {{F16 END}} r1 = ADD(r2,r3)
.ctrl
go:
{ld32('a0', 0x7C007C00)}{ld32('a1', 0xFC00FC00)}    mv r2, a0
    mv r3, a1
    cset b
    cwait
    mv a4, pecsr[0]
    add a5, a4, a4
    add a5, a5, a5
    add a5, a5, a5
{ld32('a6', OUT)}    add a6, a6, a5
    mv sqcfg[2], a6
    li a7, 1
    mv sqcfg[4], a7
    li a7, 3
    mv sqcfg[3], a7
    mv a8, r1
    mv sq, a8
    li a9, 0x1234
    mv sq, a9
    li a9, 0x5678
    mv sq, a9
    li a9, 0x0BAD
    mv sq, a9
    halt
.ac
    pestart go
    pewait
    halt
"""
    rc, out, m, st, _ = run_alone(image(src), pe, fill_words=2 * pe + 2)
    probs = []
    if rc or st[0] != 0:
        probs.append(f'rc {rc} code {st[0]} detail {st[7]}')
    if not st[3] & 1:
        probs.append(f'NV not set: flags {st[3]:03b}')
    for p in range(pe):
        w0, w1 = struct.unpack_from('<2I', m, OUT + 8 * p)
        if (w0, w1) != (0x12347E00, 0xAAAA5678):
            probs.append(f'PE{p} wrote {w0:#010x} {w1:#010x}, want 0x12347e00 0xaaaa5678')
            break
    past = struct.unpack_from('<I', m, OUT + 8 * pe)[0]
    if past != FILL:
        probs.append(f'extra value reached memory: {past:#010x}')
    return report('FP16 inf - inf gives NaN and NV; PACK16 odd tail and extra value', probs)


def context_csrs(pe):
    """Per-context CSRs of context 0 after its task finishes (spec 10.2): DESC holds the descriptor
    address, the high word of RUN is 0 for a short task, and an unmapped offset reads 0."""
    rc, out, m, st, desc = run_alone(image('.ac\n    nop\n    halt\n'), pe, reads=(0x104, 0x108, 0x114, 0x118, 0x110))
    v = {int(k, 16): int(x, 16) for k, x in re.findall(r'csr (\w+) = (\w+)', out)}
    probs = []
    if rc or st[0] != 0:
        probs.append(f'rc {rc} code {st[0]}')
    if v.get(0x108) != desc:
        probs.append(f'DESC {v.get(0x108)} want {desc:#x}')
    if v.get(0x118) != 0 or not v.get(0x114):
        probs.append(f'RUN {v.get(0x118)}:{v.get(0x114)}, want a small nonzero count')
    if v.get(0x110) != 0:
        probs.append(f'unmapped offset 0x10 read {v.get(0x110)}')
    if v.get(0x104) != 2:  # the AC PC advances past HALT when it commits: HALT is bundle 1
        probs.append(f'PC {v.get(0x104)}, want 2 after HALT at bundle 1')
    return report('per-context CSRs: PC, DESC, RUN, unmapped offset', probs)


def image_payload_error(pe):
    """An AXI read error on a payload beat, after a good header, must fault the load with AXI_ERR.
    The testbench fails whole bursts by start address: the header burst starts at the image (0x8000)
    and the payload burst right after the 32-byte header (0x8020)."""
    img = image('.ac\n' + '    nop\n' * 40 + '    halt\n')
    rc, out, m, st, _ = run_alone(img, pe, err=(0x8020, 0x8020))
    probs = [] if rc == 0 and st[0] == 16 + 4 else [f'rc {rc} code {st[0]}, want {16 + 4}']
    return report('AXI_ERR on an image payload beat', probs)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pe', type=int, default=4)
    a = ap.parse_args()
    fails = illegal_pairs(a.pe) + windows(a.pe) + fp16_and_pack16(a.pe) + context_csrs(a.pe) + \
        image_payload_error(a.pe)
    print('directed failures', fails)
    sys.exit(1 if fails else 0)
