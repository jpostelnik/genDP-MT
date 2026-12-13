#!/usr/bin/env python3
"""Batched array tests (spec/batched.md): MODE.SPLIT runs one task per slice.

Every task built for a slice (n_pe = SL_PE) is checked against golden and, bit for bit, against
its solo run on an SL_PE-PE build, where it has the whole array to itself.

Modes:
  --slices  N_SLICE tasks, one per slice; rotations put every kernel on every slice
  --n N     random mixes filling every (slice, context), under random QUANTUM, SW_THRESH, latency
  --mode    1 x 64 -> 4 x 16 -> 1 x 64 with one image reused across the switches; MODE writes
            while busy are ignored; perf counters show each task on the slice it was dispatched to
  --faults  one slice faults (AC, PE, watchdog) or is aborted while the others run kernels: the
            fault lands in that slice's global context, and the other tasks match their solo runs
  --joined  MODE = joined is today's array cycle for cycle: every kernel, sized as sw/eval.py sizes
            it, on the default build against a -DGMT_N_SLICE=1 build; output, status record (with
            its cycle count) and AXI statistics must match byte for byte
"""
import argparse, os, random, re, struct, sys
sys.path.insert(0, os.path.dirname(__file__))
import rtl_run
from test_mt import KINDS, make_tasks, check, window

MEMSZ = 1 << 24


def geometry(n_pe, n_ctx):
    """N_SLICE as gmt_pkg derives it by default."""
    n_slice = min(4, 8 // n_ctx) if n_pe >= 16 else 1
    return n_slice, n_pe // n_slice


def lat_knobs(rng):
    lo = rng.choice([1, 20, 100])
    return (lo, lo + rng.choice([0, 50, 300]), rng.choice([0, 10, 40])), rng.choice([1, 2, 7, 33, 200, 5000, 65536]), rng.choice([1, 2, 8, 30])


def split_script(ts, q, thr, lat, seed):
    return [f'lat {lat[0]} {lat[1]} {lat[2]} {seed}', 'csr 2c 1', 'read 2c', f'csr 20 {q:x}', f'csr 24 {thr:x}', 'csr 8 1'] + \
           [f'csr 18 {t["desc"]:x}' for t in ts] + ['run 40000000']


def solo(mem, sl_pe, t):
    sc = ['lat 20 20 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000']
    rc, out, res = rtl_run.run(mem, sl_pe, sc, [(0, MEMSZ)])
    return rc, out, window(res[0], t)


def csr_reads(out):
    return {int(a, 16): int(v, 16) for a, v in re.findall(r'csr ([0-9a-f]{3}) = ([0-9a-f]{8})', out)}


def run_split(a, kinds, seed, q, thr, lat):
    """kinds[i] lands on slice i % N_SLICE, context i // N_SLICE (dispatch order: context 0 of every slice first)."""
    n_slice, sl_pe = geometry(a.pe, a.ctx)
    mem = bytearray(MEMSZ)
    ts = make_tasks(mem, kinds, sl_pe, random.Random(seed))
    refs, bad_solo = [], []
    for t in ts:
        rc, out, w = solo(mem, sl_pe, t)
        refs.append(w)
        if rc:
            bad_solo.append((t['kind'], out[-200:]))
    rc, out, res = rtl_run.run(mem, a.pe, split_script(ts, q, thr, lat, seed), [(0, MEMSZ)])
    same = [window(res[0], t) == r for t, r in zip(ts, refs)]
    gold = check(bytearray(res[0]), ts)
    mode = csr_reads(out).get(0x2C)
    ok = rc == 0 and not bad_solo and all(same) and not gold and mode == 1
    st = (re.search(r'stats (.*)', out) or [None, ''])[1]
    print('ok  ' if ok else 'FAIL', kinds, 'Q', q, 'thr', thr, 'lat', lat, 'same as solo', same, gold[:2], st[:90])
    if not ok:
        print('   ', 'MODE', mode, 'rc', rc, bad_solo[:1], out[-300:])
    return 0 if ok else 1


def mode_slices(a):
    n_slice, sl_pe = geometry(a.pe, a.ctx)
    rng = random.Random(a.seed)
    fails = 0
    n = len(KINDS)
    for r in range(n):
        kinds = [KINDS[(r + s) % n] for s in range(n_slice)]
        fails += run_split(a, kinds, rng.randrange(1 << 30), 65536, 8, (20, 20, 0))
    print('slices failures', fails, 'of', n)
    return fails


def mode_random(a):
    n_slice, sl_pe = geometry(a.pe, a.ctx)
    rng = random.Random(a.seed)
    fails = 0
    for i in range(a.n):
        kinds = [rng.choice(KINDS) for _ in range(n_slice * a.ctx)]
        lat, q, thr = lat_knobs(rng)
        fails += run_split(a, kinds, rng.randrange(1 << 30), q, thr, lat)
    print('random failures', fails, 'of', a.n)
    return fails


def mode_switch(a):
    """J1 (joined) -> S0..S{N-1} (split) -> J2 (joined). J1, S0 and J2 share an image: if the MODE
    change did not drop loader residency, J2 would skip its load and run PEs whose context-0 banks
    other slices overwrote while split."""
    n_slice, sl_pe = geometry(a.pe, a.ctx)
    ng = n_slice * a.ctx
    rng = random.Random(a.seed)
    fails = 0
    for trial in range(a.trials):
        seed = rng.randrange(1 << 30)
        sk = ['nusI16'] + [rng.choice(KINDS) for _ in range(n_slice - 1)]
        kinds = ['nusI16'] + sk + ['nusI16']
        mem = bytearray(MEMSZ)
        ts = make_tasks(mem, kinds, [a.pe] + [sl_pe] * n_slice + [a.pe], random.Random(seed))
        j1, ss, j2 = ts[0], ts[1:-1], ts[-1]
        refs = [solo(mem, sl_pe, t) for t in ss]
        perf = [f'read {0x114 + 0x40 * g:x}' for g in range(ng)]
        sc = ['lat 20 20 0 1', 'read 4', 'read 2c', 'csr 8 1', f'csr 18 {j1["desc"]:x}', 'run 40000000',
              'csr 2c 1', 'read 2c'] + [f'csr 18 {t["desc"]:x}' for t in ss] + \
             ['wait 200', 'csr 2c 0', 'read 2c', 'run 40000000'] + perf + \
             ['csr 2c 0', 'read 2c', f'csr 18 {j2["desc"]:x}', 'run 40000000']
        rc, out, res = rtl_run.run(mem, a.pe, sc, [(0, MEMSZ)])
        m = bytearray(res[0])
        modes = [int(v, 16) for v in re.findall(r'csr 02c = ([0-9a-f]{8})', out)]
        reads = csr_reads(out)
        cfg = reads.get(0x004, 0)
        ran = [g for g in range(ng) if reads.get(0x114 + 0x40 * g, 0)]
        same = [window(m, t) == r[2] for t, r in zip(ss, refs)]
        gold = check(m, ts)
        probs = []
        if (cfg >> 17) & 0xF != n_slice:
            probs.append(f'CFG.N_SLICE {(cfg >> 17) & 0xF}')
        if modes != [0, 1, 1, 0]:
            probs.append(f'MODE reads {modes}, want [0, 1, 1, 0]')
        if ran != [sl * a.ctx for sl in range(n_slice)]:   # context 0 of each slice, global numbering
            probs.append(f'contexts with run cycles {ran}')
        if any(r[0] for r in refs):
            probs.append('solo run failed')
        ok = rc == 0 and all(same) and not gold and not probs
        print('ok  ' if ok else 'FAIL', 'joined -> split -> joined:', kinds, 'same as solo', same, gold[:2], probs)
        if not ok:
            print('   ', out[-300:])
        fails += 0 if ok else 1
    return fails


def fault_images():
    from gmt_asm import Assembler
    from test_rtl import raw_image, NOPB
    asm = lambda src: Assembler().assemble(src)
    ac, ct, co = asm('.ctrl\ngo: li a0, 0x7000\n    mv a1, spm[a0+0]\n    halt\n.ac\n    pestart go\n    pewait\n    halt\n')
    yield 'ILLEGAL_CTRL in the AC', raw_image([NOPB, (25 << 27) | (14 << 59)]), 1, []
    yield 'WINDOW in a PE', raw_image(ac, ct, co), 3, []
    yield 'WATCHDOG', raw_image(asm('.ac\n    mv a0, tail\n    halt\n')[0]), 5, ['csr 28 400']
    yield 'ABORT', raw_image(asm('.ac\nspin: jmp spin\n')[0]), 7, ['wait 3000', 'csr {abort:x} 1']


def mode_faults(a):
    import gmt_cases as C
    n_slice, sl_pe = geometry(a.pe, a.ctx)
    rng = random.Random(a.seed)
    fails = 0
    for i, (name, img, code, extra) in enumerate(fault_images()):
        fs = (i + 1) % n_slice                 # the slice that faults
        g = fs * a.ctx                         # its context 0, global numbering
        seed = rng.randrange(1 << 30)
        kinds = [rng.choice(KINDS) for _ in range(n_slice - 1)]
        mem = bytearray(MEMSZ)
        ts = make_tasks(mem, kinds, sl_pe, random.Random(seed))
        refs = [solo(mem, sl_pe, t) for t in ts]
        ba = 0xC00000
        mem[ba:ba + len(img)] = img
        lay = C.Layout(mem, 0xD00000)
        desc, stat = lay.alloc(64), lay.alloc(32)
        C.descriptor(mem, desc, 300, ba, len(img), 0xD00000, 0x10000, [], stat)
        descs = [t['desc'] for t in ts]
        descs.insert(fs, desc)                 # dispatch order puts push i on slice i
        sc = ['lat 20 20 0 1', 'csr 2c 1', 'csr 8 1'] + [f'csr 18 {d:x}' for d in descs] + \
             [x.format(abort=0x110 + 0x40 * g) for x in extra] + ['run 40000000', f'read {0x10C + 0x40 * g:x}']
        rc, out, res = rtl_run.run(mem, a.pe, sc, [(0, MEMSZ)])
        m = bytearray(res[0]) if 0 in res else mem
        st = struct.unpack_from('<8I', m, stat)
        same = [window(m, t) == r[2] for t, r in zip(ts, refs)]
        gold = check(m, ts)
        cf = csr_reads(out).get(0x10C + 0x40 * g)
        probs = []
        if st[0] != 16 + code:
            probs.append(f'code {st[0]:#x} want {16 + code:#x}')
        if cf != code:
            probs.append(f'CTX_FAULT of context {g} is {cf}')
        ok = rc == 0 and all(same) and not gold and not probs and not any(r[0] for r in refs)
        print('ok  ' if ok else 'FAIL', f'fault in slice {fs}: {name:22s}', 'others', kinds, 'same as solo', same, gold[:2], probs)
        if not ok:
            print('   ', out[-300:])
        fails += 0 if ok else 1
    return fails


def mode_joined(a):
    import eval as E
    fails = 0
    for k in ('nussinov', 'policy F16', 'policy I32', 'bsw', 'pairhmm', 'chain', 'poa'):
        got = []
        for var, defs in (('', ''), ('s1', '-DGMT_N_SLICE=1')):
            os.environ['GMT_VAR'], os.environ['GMT_DEFS'] = var, defs
            mem = bytearray(1 << 23)
            t, _ = E.kernel_task(k, mem, random.Random(4), a.pe)
            sc = ['lat 200 200 0 1', 'csr 8 1', f'csr 18 {t["desc"]:x}', 'run 40000000']
            rc, out, res = rtl_run.run(mem, a.pe, sc, [(0x100000, 0x600000)], timeout=3000)
            st = struct.unpack_from('<8I', res[0x100000], t['status'] - 0x100000)
            stats = (re.search(r'stats (.*)', out) or [None, ''])[1]
            got.append((rc, st, res[0x100000], stats))
        os.environ['GMT_VAR'], os.environ['GMT_DEFS'] = '', ''
        (rc0, st0, m0, s0), (rc1, st1, m1, s1) = got
        ok = rc0 == 0 and rc1 == 0 and st0[0] in (0, 1) and m0 == m1 and s0 == s1
        print('ok  ' if ok else 'FAIL', f'joined vs N_SLICE = 1: {k:10s} cycles {st0[4]} vs {st1[4]}, output same {m0 == m1}, AXI stats same {s0 == s1}')
        if not ok:
            print('   ', s0, '|', s1)
        fails += 0 if ok else 1
    return fails


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pe', type=int, default=16)
    ap.add_argument('--ctx', type=int, default=int(os.environ.get('GMT_CTX', '2')))
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--slices', action='store_true')
    ap.add_argument('--n', type=int, default=0)
    ap.add_argument('--mode', action='store_true')
    ap.add_argument('--trials', type=int, default=3)
    ap.add_argument('--joined', action='store_true')
    ap.add_argument('--faults', action='store_true')
    a = ap.parse_args()
    os.environ['GMT_CTX'] = str(a.ctx)
    if geometry(a.pe, a.ctx)[0] < 2:
        sys.exit(f'N_PE = {a.pe}, N_CTX = {a.ctx} builds one slice: nothing to split')
    f = 0
    if a.slices:
        f += mode_slices(a)
    if a.n:
        f += mode_random(a)
    if a.mode:
        f += mode_switch(a)
    if a.faults:
        f += mode_faults(a)
    if a.joined:
        f += mode_joined(a)
    print('batched total failures', f)
    sys.exit(1 if f else 0)
