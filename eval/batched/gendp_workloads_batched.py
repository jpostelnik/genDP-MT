#!/usr/bin/env python3
"""GenDP's own BSW / PairHMM / POA workloads on the batched design (branch rtl/batched), split into 4 x 16-PE slices and
joined as 1 x 64, with the same kernels as evaluation_report.md section 9 (baseline_on_mt/*_gendp_kernel.py, which compute
exactly what GenDP computes) and every result checked against GenDP's golden output.

How the work is submitted: the design's task queue holds 8 descriptors, so each simulation gets one group of tasks and runs
until all are done (whole-run cycles, image loads included); groups run one after another and their cycles add up. With
N_CTX = 1 the 4 slices each run one task at a time.
  BSW, PairHMM: groups of 8 independent tasks (BSW: 2 pairs per task, one per 16-bit lane, as in section 9).
  POA: GenDP's 4 tasks are 4 chains of dependent alignments; group g holds alignment g of each chain, so no two alignments
  of one chain ever run at once (a barrier between groups). GenDP's chip number is computed under the same rule.
GenDP (its simulator, cycles from eval/gendp_baseline, as in section 9): one 4-PE array; its chip = 16 arrays.

usage: GMT_ROOT=<rtl/batched checkout> GMT_CTX=1 python3 gendp_workloads_batched.py bsw|phmm|poa   (env GMT_JOBS, GMT_MODES)
"""
import os, sys, re, struct, importlib
from multiprocessing import Pool
sys.path.insert(0, '/mnt/r/code/570/eval/baseline_on_mt')
os.environ.setdefault('GMT_CTX', '1')
KIND = sys.argv[1]
M = importlib.import_module({'bsw': 'bsw_gendp_kernel', 'phmm': 'phmm_gendp_kernel', 'poa': 'poa_gendp_kernel',
                             'chain': 'chain_gendp_kernel'}[KIND])
import rtl_run                                     # from GMT_ROOT/sw, put on the path by the kernel module
PE = 64
SL = int(os.environ.get('GMT_SL', '16'))          # PEs per slice; 8 needs a build with GMT_DEFS=-DGMT_N_SLICE=8
MEMSZ = 1 << 24                                    # the testbench's memory
MODES = os.environ.get('GMT_MODES', 'split joined').split()


# ---- units of work, how to build one, how to check one
if KIND == 'bsw':
    UNITS = [(M.PAIRS[2 * k], M.PAIRS[2 * k + 1], k) for k in range(M.K // 2)]
    def build(mem, base, size, u, n_pe): return M.task(mem, base, size, u[0], u[1], n_pe) + (None,)
    def check(mem, st, u, extra):
        bad = []
        for L in (0, 1):
            sc_, gs = M.s16(st[1] >> 16 * L & 0xFFFF), M.s16(st[2] >> 16 * L & 0xFFFF)
            g = M.GOLD[2 * u[2] + L]
            if (sc_, gs) != (g[0], g[4]): bad.append(f'pair {2 * u[2] + L}: {sc_} {gs}, golden {g[0]} {g[4]}')
        return bad
    def cells(u): return sum(len(p[0]) * len(p[1]) for p in u[:2])
    GROUPS = [UNITS[i:i + 8] for i in range(0, len(UNITS), 8)]
    gl = [l for l in open('/mnt/r/code/570/eval/gendp_baseline/bsw_51200_sim_result.txt') if l.startswith('cycle')][:M.K // 4]
    G_ARRAY = sum(int(l.split()[-1]) - 37 for l in gl); G_CHIP = G_ARRAY / 16; G_NOTE = 'perfect split over 16 arrays'
    NAME, UNIT = "GenDP's BSW", f'{M.K} pairs'
elif KIND == 'phmm':
    UNITS = list(range(M.K))
    def build(mem, base, size, k, n_pe): return M.task(mem, base, size, M.RECS[k], n_pe) + (None,)
    def check(mem, st, k, extra):
        return [] if M.s32(st[1]) == M.GOLD[k] else [f'pair {k}: {M.s32(st[1])}, golden {M.GOLD[k]}']
    def cells(k): return M.RECS[k][0] * M.RECS[k][1]
    GROUPS = [UNITS[i:i + 8] for i in range(0, len(UNITS), 8)]
    gl = re.findall(r'cells (\d+) cycle (\d+)', open('/mnt/r/code/570/eval/gendp_baseline/phmm_100000_sim_result.txt').read())[:M.K]
    G_ARRAY = sum(int(b) for _, b in gl); G_CHIP = G_ARRAY / 16; G_NOTE = 'perfect split over 16 arrays'
    NAME, UNIT = "GenDP's PairHMM", f'{M.K} pairs'
elif KIND == 'chain':
    UNITS = list(range(M.NREADS))
    def build(mem, base, size, k, n_pe): return M.task(mem, base, size, M.RECS[k], n_pe)
    def check(mem, st, k, out): return M.check(mem, st, k, out)
    def cells(k): return M.cells(k)
    GROUPS = [UNITS[i:i + 8] for i in range(0, len(UNITS), 8)]
    G_ARRAY = sum(M.gendp_cycles()); G_CHIP = G_ARRAY; G_NOTE = 'one 64-PE array (GenDP runs Chain on all 64 PEs)'
    NAME, UNIT = "GenDP's Chain", f'{M.NREADS} reads, {sum(r["n"] for r in M.RECS)} anchors ({M.TAG})'
else:
    def build(mem, base, size, j, n_pe): return M.task(mem, base, size, M.RECS[j[0]][j[1]], n_pe)
    def check(mem, st, j, mv): return M.check(mem, st, M.RECS[j[0]][j[1]], mv)
    def cells(j): r = M.RECS[j[0]][j[1]]; return len(r['y']) * len(r['x'])
    streams = {n: [j for j in M.JOBS if j[0] == n] for n in M.TASKS}
    gcyc = {j: g[0] for j, g in zip(M.JOBS, M.GEN)}
    GROUPS = [[s[g] for s in streams.values() if g < len(s)] for g in range(max(len(s) for s in streams.values()))]
    UNITS = [j for g in GROUPS for j in g]
    G_ARRAY = sum(gcyc.values())
    G_CHIP = sum(max(gcyc[j] for j in g) for g in GROUPS)
    G_NOTE = (f'4 dependent chains on 4 arrays, same barrier rule (without the barrier: '
              f'{max(sum(gcyc[j] for j in s) for s in streams.values())})')
    NAME, UNIT = "GenDP's POA", f'{len(UNITS)} alignments in {len(M.TASKS)} dependent chains'


def place(mem, u, base, n_pe):
    """Build one task at base with a window exactly as large as it needs (64 KB granules)."""
    hw = [0]
    orig = M.C.Layout.alloc
    def alloc(self, size, align=64):
        a = orig(self, size, align); hw[0] = max(hw[0], self.cur); return a
    M.C.Layout.alloc = alloc
    try:
        build(mem, base, MEMSZ - base, u, n_pe)
        size = -(-(hw[0] - base) // 0x10000) * 0x10000
        desc, status, extra = build(mem, base, size, u, n_pe)      # same addresses, now with the exact window size
    finally:
        M.C.Layout.alloc = orig
    return desc, status, extra, base + size


def run_group(job):
    mode, gi = job
    units = GROUPS[gi]
    split = mode == 'split'
    n_pe = SL if split else PE
    mem = bytearray(MEMSZ); mem[0x1000:0x1000 + len(M.IMG)] = M.IMG
    base, items = 0x100000, []
    for u in units:
        desc, status, extra, base = place(mem, u, base, n_pe)
        assert base <= MEMSZ, 'tasks do not fit the testbench memory'
        items.append((u, desc, status, extra))
    sc = [f'lat {M.LAT} {M.LAT} 0 1'] + (['csr 2c 1'] if split else []) + ['csr 8 1'] + \
         [f'csr 18 {d:x}' for _, d, _, _ in items] + ['run 400000000']
    rc, out, res = rtl_run.run(mem, PE, sc, [(0, MEMSZ)], timeout=7200)
    m = bytearray(res[0])
    cyc = int((re.search(r'run done cycles=(\d+)', out) or [0, 0])[1])
    bad = [] if rc == 0 and cyc else [f'rc={rc} {out[-200:]}']
    run = []                                       # each task's own run counter (status record words 4-5): setup excluded
    for u, d, s, extra in items:
        st = struct.unpack_from('<8I', m, s)
        bad += check(m, st, u, extra) if st[0] in (0, 1) else [f'status {st[0]}']
        run.append((u if KIND == 'poa' else None, st[4] | st[5] << 32))
    return mode, gi, cyc, sum(cells(u) for u in units), bad, run


if __name__ == '__main__':
    rtl_run.simbin(PE, int(os.environ['GMT_CTX']))   # build once, before the workers start (they would all build at once)
    jobs = [(mode, gi) for mode in MODES for gi in range(len(GROUPS))]
    with Pool(int(os.environ.get('GMT_JOBS', '6'))) as p:
        res = p.map(run_group, jobs, chunksize=1)
    nbad = sum(1 for r in res if r[4])
    print(f"{NAME} ({UNIT}) on the batched design (GMT_ROOT {os.environ.get('GMT_ROOT')}), N_CTX = {os.environ['GMT_CTX']}, "
          f"L2 latency {M.LAT}. {len(GROUPS)} groups of at most 8 tasks. Every result checked against GenDP's golden output. "
          f"Groups with a wrong result or failure: {nbad}")
    for r in res:
        if r[4]: print('  BAD', r[:4], r[4][:3])
    print('\n| design | mode | PEs | cycles | vs GenDP chip (higher = faster) |')
    print('|---|---|---|---|---|')
    print(f'| GenDP (its simulator) | one 4-PE array | 4 | {G_ARRAY} | {G_CHIP / G_ARRAY:.3f}x |')
    print(f'| GenDP (its simulator) | chip: {G_NOTE} | 64 | {G_CHIP:.0f} | 1.000x |')
    for mode in MODES:
        cyc = sum(r[2] for r in res if r[0] == mode)
        lbl = f'{PE // SL} x {SL} slices (split)' if mode == 'split' else '1 x 64 (joined)'
        print(f'| GenDP-MT batched (RTL) | {lbl} | 64 | {cyc} | {G_CHIP / cyc:.3f}x |')

    # Matched method (as evaluation_report.md section 9 and GenDP's own throughput script): each task's own run counter,
    # setup between tasks excluded; a chip of A arrays = sum of task times / A (a perfect split, as GenDP's chip = one array / 16).
    # Arrays still share the L1 and memory port while their tasks run, so that contention stays in the counters.
    print('\nMatched method: per-task run counters (setup excluded), chip = sum / number of arrays, as GenDP\'s chip = one array / 16.')
    print('\n| design | mode | arrays | sum of task run counters | chip cycles | vs GenDP chip (higher = faster) |')
    print('|---|---|---|---|---|---|')
    GM, GL, GA = (G_ARRAY, '1 x 64', 1) if KIND == 'chain' else (G_ARRAY / 16, '16 x 4', 16)
    print(f'| GenDP (its simulator) | {GL} | {GA} | {G_ARRAY} | {GM:.0f} | 1.000x |')
    for mode in MODES:
        tot = sum(c for r in res if r[0] == mode for _, c in r[5])
        na = PE // SL if mode == 'split' else 1
        lbl = f'{PE // SL} x {SL} slices (split)' if mode == 'split' else '1 x 64 (joined)'
        print(f'| GenDP-MT batched (RTL) | {lbl} | {na} | {tot} | {tot / na:.0f} | {GM / (tot / na):.3f}x |')
    if KIND == 'poa':
        print('\nPOA if only these 4 dependent tasks exist: chip time = the longest task (each task\'s alignments in order, one array each).')
        print('\n| design | mode | chip cycles (longest task) | vs GenDP (higher = faster) |')
        print('|---|---|---|---|')
        gmax = max(sum(gcyc[j] for j in s_) for s_ in streams.values())
        print(f'| GenDP (its simulator) | 4 of 16 arrays | {gmax} | 1.000x |')
        for mode in MODES:
            per = {}
            for r in res:
                if r[0] == mode:
                    for j, c in r[5]: per[j[0]] = per.get(j[0], 0) + c
            lbl = f'{PE // SL} x {SL} slices (split)' if mode == 'split' else '1 x 64 (joined)'
            if mode == 'joined':
                t = sum(per.values()); note = 'all tasks on one array, in sequence'
            else:
                t = max(per.values()); note = 'one task per array'
            print(f'| GenDP-MT batched (RTL) | {lbl}, {note} | {t} | {gmax / t:.3f}x |')
