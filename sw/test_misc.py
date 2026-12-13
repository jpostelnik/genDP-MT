#!/usr/bin/env python3
"""Boundary checks: BAD_ARGS, exclusive SPM window, WAYMASK, IRQ, image residency, task queue overflow."""
import os, random, re, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import gmt_cases as C
import golden as G
import rtl_run

PE = int(sys.argv[1]) if len(sys.argv) > 1 else 4
MEMSZ = 1 << 23
fails = 0


def check(name, ok, detail=''):
    global fails
    print('ok  ' if ok else 'FAIL', name, detail)
    fails += 0 if ok else 1


def seq(n, s=1):
    r = random.Random(s)
    return ''.join(r.choice('ACGU') for _ in range(n))


def setup():
    mem = bytearray(MEMSZ)
    img = C.image_nussinov('I16')
    mem[0x1000:0x1000 + len(img)] = img
    return mem, 0x1000, len(img)


# BAD_ARGS: n one past the default-window limit
mem, ia, il = setup()
t = C.nussinov_task(mem, 0x10000, 0x600000, seq(511), 0, PE, ia, il)
rc, out, res = rtl_run.run(mem, PE, ['csr 8 1', f'csr 18 {t["desc"]:x}', 'run 1000000'], [(0, MEMSZ)])
st = struct.unpack_from('<8I', res[0], t['status'])
check('BAD_ARGS n=511, default window', st[0] == 3, f'code {st[0]}')

# exclusive window: past the default limit, one context active
n = 530
mem, ia, il = setup()
t = C.nussinov_task(mem, 0x10000, 0x600000, seq(n), 3, PE, ia, il, spm=512 << 16)
rc, out, res = rtl_run.run(mem, PE, ['lat 40 40 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 30000000'], [(0, MEMSZ)], timeout=3000)
m = bytearray(res[0])
st = struct.unpack_from('<8I', m, t['status'])
bad, corner = C.nussinov_check(m, t)
check(f'exclusive window n={n}', rc == 0 and st[0] == 0 and not bad, f'code {st[0]} bad {len(bad)} corner {corner}')

# WAYMASK, IRQ_ON_DONE, then the same image again: no image reload, fewer AXI reads
mem, ia, il = setup()
t1 = C.nussinov_task(mem, 0x100000, 0x100000, seq(40, 2), 3, PE, ia, il, flags=1 << 16, waymask=0b0001)
t2 = C.nussinov_task(mem, 0x200000, 0x100000, seq(40, 3), 3, PE, ia, il, flags=1 << 16, waymask=0b0110)
sc = ['csr 14 ffff', 'csr 8 1', f'csr 18 {t1["desc"]:x}', 'run 2000000', 'read 10', 'csr 10 ffff', 'read 10', f'csr 18 {t2["desc"]:x}', 'run 2000000', 'read 10']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
m = bytearray(res[0])
b1, _ = C.nussinov_check(m, t1)
b2, _ = C.nussinov_check(m, t2)
irq = re.findall(r'csr 010 = (\w+)', out)
check('WAYMASK and IRQ', rc == 0 and not b1 and not b2 and irq == ['00000001', '00000000', '00000001'], f'{irq} bad {len(b1)} {len(b2)}')

# task queue overflow: 8 entries, more pushes set Q_OVERFLOW with ENABLE off
mem, ia, il = setup()
t = C.nussinov_task(mem, 0x10000, 0x100000, seq(8), 0, PE, ia, il)
sc = [f'csr 18 {t["desc"]:x}'] * 9 + ['read 1c', 'read c']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, 64)])
q = dict(re.findall(r'csr (\w+) = (\w+)', out))
check('task queue overflow', int(q['01c'], 16) & 0x10f == 0x108 and int(q['00c'], 16) & 2 == 2, str(q))

# SOFT_RESET mid-task, then a clean run
mem, ia, il = setup()
t = C.nussinov_task(mem, 0x10000, 0x100000, seq(40, 4), 3, PE, ia, il)
sc = ['lat 60 90 10 3', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'wait 1500', 'csr 8 2', 'wait 400', 'read 8', 'csr 8 1',
      f'csr 18 {t["desc"]:x}', 'run 2000000']
rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)])
m = bytearray(res[0])
bad, _ = C.nussinov_check(m, t)
st = struct.unpack_from('<8I', m, t['status'])
check('SOFT_RESET then rerun', rc == 0 and st[0] == 0 and not bad, f'code {st[0]} bad {len(bad)}')

print('misc failures', fails)
sys.exit(1 if fails else 0)
