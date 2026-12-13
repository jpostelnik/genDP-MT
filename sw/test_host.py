#!/usr/bin/env python3
"""Host interface and error paths (spec 8.7, 9.8, 10): AXI errors, SOFT_RESET, window edges."""
import os, re, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import gmt_cases as C
import golden as G
import rtl_run
from gmt_asm import AC_CTRL_WORDS, CTRL_WORDS, Assembler, pack_image

PE = int(sys.argv[1]) if len(sys.argv) > 1 else 4
MEMSZ = 1 << 22
fails = 0


def check(name, ok, detail=''):
    global fails
    print('ok  ' if ok else 'FAIL', name, detail)
    fails += 0 if ok else 1


def csrs(out):
    return {k: int(v, 16) for k, v in re.findall(r'csr (\w+) = (\w+)', out)}


def small_image(src):
    ac, ct, co = Assembler().assemble(src)
    return pack_image(300, ac, ct, co, [])


def raw_task(mem, base, size, img, args=(), img_addr=0x8000):
    mem[img_addr:img_addr + len(img)] = img
    lay = C.Layout(mem, base)
    desc = lay.alloc(64)
    stat = lay.alloc(32)
    C.descriptor(mem, desc, 300, img_addr, len(img), base, size, list(args), stat)
    struct.pack_into('<I', mem, stat, 0xDEAD)
    return desc, stat


def status(res, stat):
    return struct.unpack_from('<8I', res[0], stat)


# ---- SOFT_RESET (10.2): everything returns to reset, including the queue and the CSRs
mem = bytearray(MEMSZ)
img = small_image('.ac\n halt\n')
desc, stat = raw_task(mem, 0x10000, 0x10000, img)
sc = ['csr 20 123', 'csr 24 17', 'csr 28 999', 'csr 14 ff', f'csr 18 {desc:x}', f'csr 18 {desc:x}', 'read 1c', 'csr 8 3', 'wait 200',
      'read 8', 'read 1c', 'read 20', 'read 24', 'read 28', 'read 14', 'read 10']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, 64)])
v = re.findall(r'csr (\w+) = (\w+)', out)
vals = {k: int(x, 16) for k, x in v[1:]}
check('SOFT_RESET clears ENABLE, queue, CSRs', v[0][1] == '00000002' and vals == {'008': 0, '01c': 0, '020': 65536, '024': 8, '028': 1 << 20, '014': 0, '010': 0}, str(vals))

# ---- SOFT_RESET stays usable: the write that requested it gets its B response, and CSRs respond
mem = bytearray(MEMSZ)
desc, stat = raw_task(mem, 0x10000, 0x10000, small_image('.ac\n li a0, 0\n li a1, 7\n mv acsr[9], a1\n mv acsr[11], a0\n halt\n'))
sc = ['csr 8 2', 'wait 100', 'read 0', 'csr 8 1', f'csr 18 {desc:x}', 'run 100000']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
st = status(res, stat)
check('SOFT_RESET then task', rc == 0 and st[0] == 0 and st[1] == 7, f'rc {rc} {st[:2]}')

# ---- PACK16 window check counts words stored, not values (5.9, 8.3)
src = """.ctrl
go: mv a0, link, fwd
    mv a1, link, fwd
    mv sqcfg[2], a0
    li a2, 1
    mv sqcfg[4], a2
    mv sqcfg[3], a1
    li a3, 0x1234
    mv sq, a3
    mv sq, a3
    mv sq, a3
    mv sq, a3
    halt
.ac
    pestart go
    li a9, 0 || li a10, 2
    ts
    mv a0, acsr[0]
    mv head, a0
    mv a0, acsr[1]
    mv head, a0
    pewait
    sync
    halt
"""
mem = bytearray(MEMSZ)
base, size = 0x10000, 0x1000
desc, stat = raw_task(mem, base, size, small_image(src), [base + size - 8, 4])
rc, out, res = rtl_run.run(mem, PE, ['csr 8 1', f'csr 18 {desc:x}', 'run 100000'], [(0, MEMSZ)])
st = status(res, stat)
check('PACK16 store ending at the window top', rc == 0 and st[0] == 0, f'code {st[0]}')

# ---- AXI read error on a demand miss (8.7)
READ1 = '.ac\n mv a0, acsr[0]\n mv a1, mem[a0+0]\n halt\n'
mem = bytearray(MEMSZ)
base = 0x10000
desc, stat = raw_task(mem, base, 0x10000, small_image(READ1), [base + 0x4000])
sc = ['csr 8 1', f'err {base + 0x4000:x} {base + 0x403f:x}', f'csr 18 {desc:x}', 'run 100000', 'read 10c']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
st = status(res, stat)
check('AXI_ERR on demand read', rc == 0 and st[0] == 16 + 4 and csrs(out).get('10c') == 4, f'code {st[0]} {csrs(out)}')

# ---- one bad beat in a burst must fault, and must leave nothing installed (8.7)
for beat in (0, 2):
    mem = bytearray(MEMSZ)
    desc, stat = raw_task(mem, base, 0x10000, small_image(READ1), [base + 0x4000])
    sc = ['csr 8 1', f'errbeat {beat}', f'err {base + 0x4000:x} {base + 0x403f:x}', f'csr 18 {desc:x}', 'run 100000']
    rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
    st = status(res, stat)
    check(f'AXI_ERR on beat {beat} only', rc == 0 and st[0] == 16 + 4, f'code {st[0]}')

# ---- a prefetch error is ignored, and must leave nothing installed (8.7). SQ prefetch runs past the
# four beats the queue can hold, so a later line is touched by prefetch alone. The error stops, then
# a demand read of that line must see the real data whichever beat failed.
src = """.ctrl
go: mv a0, link, fwd
    mv a1, link, fwd
    mv sqcfg[0], a0
    mv sqcfg[1], a1
    halt
.ac
    pestart go
    li a9, 0 || li a10, 2
    ts
    mv a0, acsr[0]
    mv head, a0
    mv a0, acsr[1]
    mv head, a0
    pewait
    li a2, 0
    li a3, 1200
spin:
    addi a2, a2, 1
    blt a2, a3, spin
    mv a0, acsr[2]
    mv a1, mem[a0+0]
    addi a0, a0, 16
    mv a2, mem[a0+0]
    add a1, a1, a2
    addi a0, a0, 16
    mv a2, mem[a0+0]
    add a1, a1, a2
    addi a0, a0, 16
    mv a2, mem[a0+0]
    add a1, a1, a2
    mv acsr[9], a1
    li a0, 0
    mv acsr[11], a0
    halt
"""
for beat in (0, 1, 2, 3):
    mem = bytearray(MEMSZ)
    area = base + 0x4000
    line = area + 0x80
    desc, stat = raw_task(mem, base, 0x10000, small_image(src), [area, 96, line])
    words = [0x11111111, 0x02020202, 0x00303030, 0x00004040]
    for k, x in enumerate(words):
        struct.pack_into('<I', mem, line + 16 * k, x)
    sc = ['lat 20 20 0 1', 'csr 8 1', f'errbeat {beat}', f'err {line:x} {line + 63:x}', f'csr 18 {desc:x}', 'wait 800', 'err 1 0', 'run 100000']
    rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
    st = status(res, stat)
    want = sum(words) & 0xFFFFFFFF
    check(f'prefetch error on beat {beat} leaves no bad line', rc == 0 and st[0] == 0 and st[1] == want, f'code {st[0]} {st[1]:#x} want {want:#x}')

# ---- AXI write error (8.7): faults the owning context, the status record still lands
src = """.ac
    mv a0, acsr[0]
    li a1, 5
    mv mem[a0+0], a1
    sync
    halt
"""
mem = bytearray(MEMSZ)
desc, stat = raw_task(mem, base, 0x10000, small_image(src), [base + 0x4000])
sc = ['csr 8 1', f'werr {base + 0x4000:x} {base + 0x403f:x}', f'csr 18 {desc:x}', 'run 100000']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
st = status(res, stat)
check('AXI_ERR on write', rc == 0 and st[0] == 16 + 4, f'code {st[0]}')

# ---- AXI errors while loading (9.3, 10.3): image and descriptor
mem = bytearray(MEMSZ)
desc, stat = raw_task(mem, base, 0x10000, small_image('.ac\n halt\n'))
sc = ['csr 8 1', 'err 8000 803f', f'csr 18 {desc:x}', 'run 100000', 'read 10c']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
st = status(res, stat)
check('AXI_ERR on image fetch', rc == 0 and st[0] == 16 + 4, f'code {st[0]}')

mem = bytearray(MEMSZ)
desc, stat = raw_task(mem, base, 0x10000, small_image('.ac\n halt\n'))
sc = ['csr 8 1', f'err {desc:x} {desc + 63:x}', f'csr 18 {desc:x}', 'run 100000', 'read 10c']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
st = status(res, stat)
check('AXI_ERR on descriptor fetch', rc == 0 and csrs(out).get('10c') == 4 and st[0] == 0xDEAD, f'{csrs(out)} {st[0]:#x}')

# ---- control-engine forward must wait for a link credit, whatever its destination (5.7 rule 3).
# 60 words forward through the chain while the AC is not yet popping the tail: more than a link holds.
src = """.ctrl
go: li a0, 60
    rep a0
    mv a1, link, fwd
    halt
.ac
    pestart go
    li a6, 0
    mv a6, acsr[0]
    li a7, 60
    hs
    li a2, 0
    li a3, 400
spin:
    addi a2, a2, 1
    blt a2, a3, spin
    li a2, 0
    li a3, 60
    li a4, 0
drain:
    mv a5, tail
    add a4, a4, a5
    addi a2, a2, 1
    blt a2, a3, drain
    pewait
    sync
    mv acsr[9], a4
    li a0, 0
    mv acsr[11], a0
    halt
"""
mem = bytearray(MEMSZ)
data = base + 0x4000
desc, stat = raw_task(mem, base, 0x10000, small_image(src), [data])
for i in range(60):
    struct.pack_into('<I', mem, data + 4 * i, i + 1)
rc, out, res = rtl_run.run(mem, PE, ['csr 8 1', f'csr 18 {desc:x}', 'run 200000'], [(0, MEMSZ)])
st = status(res, stat) if res else (None, None)
check('control forward waits for a credit', rc == 0 and st[0] == 0 and st[1] == 1830, f'rc {rc} {out[-90:].strip() if rc else ""} code {st[0]} sum {st[1]}')

# ---- a task that halts with stream work unfinished (6.4): it finishes, with no miss left behind
src = """.ctrl
go: mv a0, link, fwd
    li a1, 200
    mv sqcfg[0], a0
    mv sqcfg[1], a1
    halt
.ac
    pestart go
    li a9, 0 || li a10, 1
    ts
    mv a0, acsr[0]
    mv head, a0
    pewait
    # a TS that will never see a word, and an HS with nobody reading it
    mv a8, acsr[0]
    li a9, 8 || li a10, 0
    ts
    mv a6, acsr[0]
    li a7, 64
    hs
    li a0, 0
    mv acsr[11], a0
    halt
"""
mem = bytearray(MEMSZ)
desc, stat = raw_task(mem, base, 0x10000, small_image(src), [base + 0x4000])
sc = ['lat 200 200 0 1', 'csr 8 1', f'csr 18 {desc:x}', 'run 100000', f'csr 18 {desc:x}', 'run 100000']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
st = status(res, stat) if res else (None,) * 8
check('HALT with TS, HS, and SQ reads unfinished', rc == 0 and st[0] == 0, f'rc {rc} code {st[0]} {out[-90:].strip() if rc else ""}')

# ---- global CSRs and the unmapped space (10.2)
mem = bytearray(MEMSZ)
sc = ['read 0', 'read 4', 'read 40', 'read ffc', 'csr 0 1234', 'read 0', 'csr 100 7', 'read 100', 'read 1fc', 'csr 2c 1', 'read 2c']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, 64)])
v = re.findall(r'csr (\w+) = (\w+)', out)
cfg = int(v[1][1], 16)
n_ctx = int(os.environ.get('GMT_CTX', '2'))
m = re.search(r'GMT_N_SLICE=(\d+)', os.environ.get('GMT_DEFS', ''))
n_slice = int(m.group(1)) if m else (min(4, 8 // n_ctx) if PE >= 16 else 1)   # gmt_pkg's default
check('ID, CFG, unmapped reads, writes to RO', v[0][1] == '474d5458' and cfg & 255 == PE and cfg >> 8 & 15 == n_ctx and
      cfg >> 12 & 31 == PE // 4 and cfg >> 17 == n_slice and v[2][1] == v[3][1] == '00000000' and v[4][1] == '474d5458' and v[5][1] == '00000000', str(v))
# MODE.SPLIT (spec/batched.md) takes a write only when there are slices to split
check('MODE takes SPLIT only with more than one slice', int(v[7][1], 16) == (1 if n_slice > 1 else 0), f'N_SLICE {n_slice} MODE {v[7][1]}')

# ---- ENABLE = 0 holds new tasks and leaves running ones alone; a held task runs on ENABLE (10.2)
mem = bytearray(MEMSZ)
body = """.ac
    li a1, 2000
    li a2, 0
lp: addi a2, a2, 1
    blt a2, a1, lp
    mv acsr[9], a2
    li a0, 0
    mv acsr[11], a0
    halt
"""
d1, s1 = raw_task(mem, 0x10000, 0x10000, small_image(body))
d2, s2 = raw_task(mem, 0x20000, 0x10000, small_image(body), img_addr=0x9000)
sc = ['csr 8 1', f'csr 18 {d1:x}', 'wait 800', 'csr 8 0', f'csr 18 {d2:x}', 'wait 8000', 'read 1c', 'read 100', 'read 140', 'csr 8 1', 'run 100000']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
a, b = status(res, s1), status(res, s2)
c = csrs(out)
check('ENABLE gates dispatch only', rc == 0 and a[1] == 2000 and b[1] == 2000 and c.get('01c', 0) & 15 == 1 and c.get('100') == 0 and c.get('140') == 0, f'{c}')

# ---- IRQ: DONE only with IRQ_ON_DONE, FAULT always, W1C, irq line follows ENABLE mask
mem = bytearray(MEMSZ)
d1, s1 = raw_task(mem, 0x10000, 0x10000, small_image('.ac\n li a0, 0\n mv acsr[11], a0\n halt\n'))
d2, s2 = raw_task(mem, 0x20000, 0x10000, small_image('.ac\n mv a0, tail\n halt\n'), img_addr=0x9000)
sc = ['csr 8 1', 'csr 28 200', f'csr 18 {d1:x}', 'run 100000', 'read 10', f'csr 18 {d2:x}', 'run 100000', 'read 10', 'csr 10 100', 'read 10']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
irq = [int(x, 16) for x in re.findall(r'csr 010 = (\w+)', out)]
check('IRQ_STATUS: no IRQ_ON_DONE, FAULT always, W1C', irq == [0, 0x100, 0], str(irq))

# ---- KEEP_L1: without it the bind clears L1; with it a stale line stays visible (8.8)
src_rd = """.ac
    mv a0, acsr[0]
    mv a1, mem[a0+0]
    mv acsr[9], a1
    li a0, 0
    mv acsr[11], a0
    halt
"""
for keep, want in ((0, 0x1111), (1 << 18, 0x2222)):
    mem = bytearray(MEMSZ)
    area = 0x14000
    img = small_image(src_rd)
    mem[0x8000:0x8000 + len(img)] = img
    lay = C.Layout(mem, 0x10000)
    d1 = lay.alloc(64)
    t1 = lay.alloc(32)
    d2 = lay.alloc(64)
    t2 = lay.alloc(32)
    C.descriptor(mem, d1, 300, 0x8000, len(img), 0x10000, 0x10000, [area], t1)
    C.descriptor(mem, d2, 300, 0x8000, len(img), 0x10000, 0x10000, [area], t2, flags=keep)
    struct.pack_into('<I', mem, area, 0x2222)
    # the first task caches 0x2222; the "host" then rewrites memory behind L1
    fn = os.path.join(os.environ.get('TMPDIR', '/tmp'), f'gmt_patch_{os.getpid()}.bin')
    open(fn, 'wb').write(struct.pack('<I', 0x1111))
    sc = ['csr 8 1', f'csr 18 {d1:x}', 'run 100000', f'mem {area:x} {fn}', f'csr 18 {d2:x}', 'run 100000']
    rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
    os.remove(fn)
    st = status(res, t2)
    check(f'KEEP_L1 = {keep >> 18}', rc == 0 and st[1] == want, f'read {st[1]:#x} want {want:#x}')

# ---- image residency (9.6): the same image is not fetched again unless FORCE_RELOAD asks
def reads_for(flags):
    mem = bytearray(MEMSZ)
    img = small_image('.ac\n li a0, 0\n mv acsr[11], a0\n halt\n')
    mem[0x8000:0x8000 + len(img)] = img
    lay = C.Layout(mem, 0x10000)
    d1 = lay.alloc(64)
    t1 = lay.alloc(32)
    d2 = lay.alloc(64)
    t2 = lay.alloc(32)
    C.descriptor(mem, d1, 300, 0x8000, len(img), 0x10000, 0x10000, [], t1)
    C.descriptor(mem, d2, 300, 0x8000, len(img), 0x10000, 0x10000, [], t2, flags=flags)
    rc, out, res = rtl_run.run(mem, PE, ['csr 8 1', f'csr 18 {d1:x}', 'run 50000', f'csr 18 {d2:x}', 'run 50000'], [(0, 64)], n_ctx=1)
    return int(re.search(r'rd_bursts=(\d+)', out).group(1))
keep_n, force_n = reads_for(0), reads_for(1 << 17)
check('resident image skips the fetch, FORCE_RELOAD does not', force_n > keep_n, f'reads {keep_n} and {force_n}')

# ---- section limits (3.2, 10.4): PE control code holds CTRL_WORDS, AC code AC_CTRL_WORDS; more is IMAGE
def limit_code(n_ac, n_ctrl):
    ac, ct, co = Assembler().assemble('.ctrl\n halt\n.ac\n li a0, 0\n mv acsr[11], a0\n halt\n')
    ac += [ac[-1]] * (n_ac - len(ac))
    ct += [ct[-1]] * (n_ctrl - len(ct))
    mem = bytearray(MEMSZ)
    desc, stat = raw_task(mem, 0x10000, 0x10000, pack_image(300, ac, ct, co, []))
    rc, out, res = rtl_run.run(mem, PE, ['csr 8 1', f'csr 18 {desc:x}', 'run 100000'], [(0, MEMSZ)])
    return status(res, stat)[0]
for n_ac, n_ctrl, want in ((3, CTRL_WORDS, 0), (3, CTRL_WORDS + 1, 16 + 6),
                           (AC_CTRL_WORDS, 1, 0), (AC_CTRL_WORDS + 1, 1, 16 + 6)):
    got = limit_code(n_ac, n_ctrl)
    check(f'image with {n_ac} AC and {n_ctrl} PE control bundles', got == want, f'code {got} want {want}')

print('host failures', fails)
sys.exit(1 if fails else 0)
