#!/usr/bin/env python3
"""COPY of the design's sw/eval_mix.py (fc76142) with the L2 latency as env GMT_L2LAT (was fixed at 200). See: diff.
Task mixes on 1, 2, or 4 contexts at 64 PEs: makespan, L1 hit rate, and a golden check of every task.

Full-size tasks as in sw/eval.py kernel_task, each in its own 1.5 MB window, L2 latency 200.

  sw/eval_mix.py <build name> <defines> <n_ctx> [mix | pairs | pairs:K/N]

mix is all7, nus510+polF16, or all7fit4. pairs runs every program type with itself and every other, 66 pairs;
pairs:K/N runs every Nth pair starting at K, to split the list across processes; pairs~TEXT runs
the pairs whose name contains TEXT.
The build name keeps each parameter set in its own build directory, as GMT_VAR does elsewhere.
Example: sw/eval_mix.py _l1big -DGMT_L1_BANK_BYTES=65536 2 all7
Results are in spec/pe64-ctx2-evaluation.md, pe64-pairs-evaluation.md, and pe64-ctx4-evaluation.md.
"""
import os, random, re, struct, sys, time
import numpy as np
VAR, DEFS, NCTX = sys.argv[1], sys.argv[2], int(sys.argv[3])
ONLY = sys.argv[4] if len(sys.argv) > 4 else None
os.environ['GMT_VAR'], os.environ['GMT_DEFS'], os.environ['GMT_CTX'] = VAR, DEFS, str(NCTX)
os.environ['GMT_EVAL_PE'] = '64'
sys.path.insert(0, '/mnt/r/code/570/570_gendb_addition/sw')   # copy lives in eval/mt
LAT = int(os.environ.get('GMT_L2LAT', '200'))   # added: L2 latency was fixed at 200
import eval as E
import gmt_cases as C
import rtl_run
import test_mt as M

PE = 64
MEMSZ = 1 << 24          # the testbench memory
WIN = 0x180000
MIXES = [
    ('all7', ['nussinov', 'policy F16', 'policy I32', 'bsw', 'pairhmm', 'chain', 'poa']),
    ('nus510+polF16', ['nussinov510', 'policy F16']),
    # the largest sizes a 4-context SPM window holds: Nussinov n <= 254, Policy V <= 256 words
    ('all7fit4', ['nussinov254', 'policy F16 512', 'policy I32 256', 'bsw', 'pairhmm', 'chain', 'poa']),
]
# The 11 program types of sw/test_mt.py, at full size
# Nussinov I32 holds one value per SPM word, so n <= SPM_SIZE - 2: 254 is its largest at 2 contexts
TYPES = ['nussinov I16', 'nussinov F16', 'nussinov I32 254', 'policy F16', 'policy I16', 'policy I32',
         'bsw I16', 'bsw I32', 'pairhmm', 'chain', 'poa']
PAIRS = [(f'{x} + {y}', [x, y]) for i, x in enumerate(TYPES) for y in TYPES[i:]]


def tasks(mem, kinds):
    ts, ia, seen = [], 0x1000, {}
    for i, k in enumerate(kinds):
        # SAME_IMG (self mode): a kernel that repeats uses the SAME image address, so a 1-context run does not reload the
        # program for the second copy (the loader skips a load only when kernel and address match, rtl/gmt_loader.sv:245)
        reuse = SAME_IMG and k in seen
        ia_next = ia
        if reuse: ia = seen[k]
        base, rng = 0x100000 + i * WIN, random.Random(10 + i)
        if k in ('nussinov510', 'nussinov254'):
            img = C.image_nussinov('I16')
            mem[ia:ia + len(img)] = img
            s = ''.join(rng.choice('ACGU') for _ in range(int(k[8:])))
            t = C.nussinov_task(mem, base, WIN, s, 3, PE, ia, len(img), 'I16')
        elif k.startswith('nussinov '):
            fmt = k.split()[1]
            n = int(k.split()[2]) if len(k.split()) > 2 else 256
            img = C.image_nussinov(fmt)
            mem[ia:ia + len(img)] = img
            s = ''.join(rng.choice('ACGU') for _ in range(n))
            t = C.nussinov_task(mem, base, WIN, s, 3, PE, ia, len(img), fmt)
        elif k.startswith('policy ') and len(k.split()) == 3:
            fmt, S = k.split()[1], int(k.split()[2])
            D = 4 if fmt == 'I32' else 8
            img = C.image_policy(fmt)
            mem[ia:ia + len(img)] = img
            r = np.random.RandomState(S + D)
            idx = r.randint(0, S, size=(S, D))
            t = C.policy_setup(mem, base, WIN, fmt, idx, np.full((S, D), 0.9 / D), r.rand(S), 0, 8, PE, ia, len(img))
        elif k.startswith('bsw '):
            fmt = k.split()[1]
            img = C.image_bsw(fmt)
            mem[ia:ia + len(img)] = img
            refs = [[rng.randrange(4) for _ in range(4 * PE)] for _ in (0, 1)]
            qrys = [[rng.randrange(4) for _ in range(256)] for _ in (0, 1)]
            t = C.bsw_task(mem, base, WIN, refs, qrys, 5, 1, PE, ia, len(img), fmt=fmt)
        else:
            t, img = E.kernel_task(k, mem, rng, PE, base=base, size=WIN, ia=ia)
        if reuse: ia = ia_next
        else: seen[k] = ia; ia += -(-len(img) // 64) * 64
        ts.append(t)
    return ts


SAME_IMG = os.environ.get('GMT_SAME_IMG') == '1'   # added Dec 1 (validation finding); default off = old behaviour
if ONLY == 'self':   # added: each program type paired with itself only (11 pairs)
    todo = [p for p in PAIRS if p[1][0] == p[1][1]]
elif ONLY and ONLY.startswith('pairs~'):
    todo = [p for p in PAIRS if ONLY[6:] in p[0]]
elif ONLY and ONLY.startswith('pairs'):
    k, n = map(int, ONLY.split(':')[1].split('/')) if ':' in ONLY else (0, 1)
    todo = PAIRS[k::n]
else:
    todo = [m for m in MIXES if not ONLY or m[0] == ONLY]
for name, kinds in todo:
    t0 = time.time()
    mem = bytearray(MEMSZ)
    ts = tasks(mem, kinds)
    reads = sum((E.perf_reads(c) for c in range(NCTX)), [])
    sc = [f'lat {LAT} {LAT} 0 1', 'csr 8 1'] + [f'csr 18 {t["desc"]:x}' for t in ts] + ['run 80000000'] + reads
    rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)], n_ctx=NCTX, timeout=7200)
    m = bytearray(res[0]) if 0 in res else mem
    cyc = int((re.search(r'run done cycles=(\d+)', out) or [0, -1])[1])
    cs = [E.counters(out, c) for c in range(NCTX)]
    hit, miss = sum(c['hit'] for c in cs), sum(c['miss'] for c in cs)
    sw = sum(c['switches'] for c in cs)
    bad = M.check(m, ts)
    codes = [struct.unpack_from('<I', m, t['status'])[0] for t in ts]
    print(f'RESULT {name} var={VAR or "default"} defs="{DEFS}" n_ctx={NCTX} rc={rc} cycles={cyc} '
          f'l1_hit={100 * hit / max(1, hit + miss):.1f}% switches={sw} codes={codes} golden_fail={bad} '
          f'wall={time.time() - t0:.0f}s', flush=True)
