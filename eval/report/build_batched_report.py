#!/usr/bin/env python3
"""Builds batched_report.md: GenDP-MT with independent PE arrays, compared with GenDP. Kept separate from
evaluation_report.md (GenDP-MT as first evaluated); only what differs from that report is here. Every number is read from
result files: ../batched/ and, for the first-evaluated design, ../baseline_on_mt/."""
import os, re
E = '/mnt/r/code/570/eval'
out = []
w = out.append


def gtab(name):
    """A gendp_workloads_batched.py result: ({mode label: cycles}, number of groups with a wrong result)."""
    p = f'{E}/batched/{name}'
    if not os.path.exists(p): return None, None
    t = open(p).read()
    if 'wrong result or failure' not in t: return None, None        # run still going
    rows = {}
    for line in t.splitlines():
        c = [x.strip() for x in line.strip().strip('|').split('|')]
        if line.startswith('|') and len(c) == 5 and c[3].replace('.', '').isdigit():
            rows[c[1].split(':')[0]] = float(c[3])
    return rows, int(re.search(r'wrong result or failure: (\d+)', t).group(1))


def brows(name):
    out_ = {}
    for line in open(f'{E}/batched/{name}'):
        c = [x.strip() for x in line.strip().strip('|').split('|')]
        if line.startswith('|') and not line.startswith('|---') and len(c) == 7 and c[0] != 'Kernel':
            out_[c[0]] = [int(v) for v in c[1:5]]
    return out_


def first_eval_cycles(path):
    """GenDP-MT as first evaluated (evaluation_report.md section 9): 64 PEs, one array, whole workload."""
    t = open(f'{E}/baseline_on_mt/{path}').read()
    m = re.search(r'GenDP-MT 64 PEs = one array -> (\d+) cycles', t)
    return int(m.group(1)) if m else None             # Chain: no first-evaluated run


def chain_pe(pe):
    """GenDP-MT one array of pe PEs on the Chain cut (RUN 0177, same build as the batched runs)."""
    for line in open(f'{E}/baseline_on_mt/chain_gendp_kernel.md'):
        c = [v.strip() for v in line.strip().strip('|').split('|')]
        if len(c) == 7 and c[0].startswith('GenDP-MT') and c[1] == str(pe): return int(c[4])


def dv(a, b): return a / b if a and b else None


def x(v): return f'{v:.2f}x' if v is not None else 'not run'


def mtab(name):
    """A gendp_workloads_batched.py result, matched method (each task's own run counter, setup excluded; chip = sum / arrays).
    Returns ({mode: chip cycles}, GenDP chip cycles, {mode: longest task} for POA's 4-task case, groups wrong) or None."""
    p = f'{E}/batched/{name}'
    if not os.path.exists(p) or 'Matched method' not in open(p).read(): return None
    t = open(p).read(); m, g, p4, g4 = {}, None, {}, None
    for line in t[t.index('Matched method'):].splitlines():
        c = [v.strip() for v in line.strip().strip('|').split('|')]
        if len(c) == 6 and c[4].isdigit():
            if c[0].startswith('GenDP ('): g = int(c[4]); m['GSUM'] = int(c[3])
            else: m[c[1]] = int(c[4]); m[('sum', c[1])] = int(c[3])
        if len(c) == 4 and c[2].isdigit():
            if c[0].startswith('GenDP ('): g4 = int(c[2])
            else: p4[c[1].split(',')[0]] = int(c[2])
    return m, g, (p4, g4), int(re.search(r'wrong result or failure: (\d+)', t).group(1))


J, S4, S8 = '1 x 64 (joined)', '4 x 16 slices (split)', '8 x 8 slices (split)'
rows, nbad, MT = [], 0, {}
for k, nm, fe in (('bsw', 'BSW', 'bsw_gendp_kernel.md'), ('phmm', 'PairHMM', 'phmm_gendp_kernel.md'),
                  ('poa', 'POA', 'poa_gendp_kernel.md'), ('chain', 'Chain', 'chain_gendp_kernel.md')):
    m4, m8 = mtab(f'gendp_{k}_matched_lat200.md'), mtab(f'gendp_{k}_matched_8x8_lat200.md')
    MT[nm] = m4; nbad += m4[3] + (m8[3] if m8 else 0)
    chip = m4[1]
    rows.append((nm, dv(chip, first_eval_cycles(fe)), chip / m4[0][J], chip / m4[0][S4], chip / m8[0][S8] if m8 else None))
# POA if only its 4 dependent tasks exist: GenDP uses 4 arrays and its chip time is its longest task
_p4, _g4 = MT['POA'][2]
POA4 = {J: _g4 / _p4[J], S4: _g4 / _p4[S4]}
# per task: one GenDP 4-PE array vs one GenDP-MT array, same tasks (GenDP's summed time / GenDP-MT's summed task times)
PT = []
for k, nm, fe in (('bsw', 'BSW', 'bsw_gendp_kernel.md'), ('phmm', 'PairHMM', 'phmm_gendp_kernel.md'),
                  ('poa', 'POA', 'poa_gendp_kernel.md'), ('chain', 'Chain', 'chain_gendp_kernel.md')):
    m4, m8 = MT[nm][0], mtab(f'gendp_{k}_matched_8x8_lat200.md')
    g = m4['GSUM']
    PT.append((nm, dv(g, first_eval_cycles(fe)), g / m4[('sum', J)], g / m4[('sum', S4)], g / m8[0][('sum', S8)] if m8 else None))
LAT1 = {nm: mtab(f'gendp_{k}_matched_lat1.md') for k, nm in (('bsw', 'BSW'), ('phmm', 'PairHMM'))}
OLD = {nm: gtab(f'gendp_{k}_batched.md')[0] for k, nm in (('bsw', 'BSW'), ('phmm', 'PairHMM'))}   # whole-run timing
FROWS = rows
R = {r[0]: r for r in rows}
HAS8 = any(r[4] for r in rows)


def four_pe(path):
    """(GenDP one 4-PE array cycles, GenDP-MT 4 PEs cycles) from a section-9 result table."""
    g = m = None
    for line in open(f'{E}/baseline_on_mt/{path}'):
        c = [v.strip() for v in line.strip().strip('|').split('|')]
        if len(c) == 7 and c[1].startswith('4') and c[0].startswith('GenDP ('): g = int(c[4])
        if len(c) == 7 and c[1] == '4' and c[0].startswith('GenDP-MT'): m = int(c[4])
    return g, m
F4 = {'BSW': four_pe('bsw_gendp_kernel.md'), 'PairHMM': four_pe('phmm_gendp_kernel.md'), 'POA': four_pe('poa_gendp_kernel.md'),
      'Chain': (MT['Chain'][1] * 16, chain_pe(4))}   # Chain: GenDP's one 64-PE array vs 16 GenDP-MT 4-PE arrays (sum / 16)
b1, b2 = brows('batched_ctx1_8items.md'), brows('batched_ctx2_8items.md')


# ---- figures (same style as make_figures.py)
import textwrap
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
INK, INK2, GRID, SURF = '#0b0b0b', '#52514e', '#e4e3df', '#fcfcfb'
C = ['#2a78d6', '#eb6834', '#1baf7a', '#8e5bd6', '#c9a227']


def style(ax, title, ylabel):
    ax.set_facecolor(SURF); ax.set_title(title, loc='left', color=INK, fontsize=11, pad=10)
    ax.set_ylabel(ylabel, color=INK2); ax.grid(axis='y', color=GRID, lw=0.8); ax.set_axisbelow(True)
    for s_ in ('top', 'right'): ax.spines[s_].set_visible(False)
    for s_ in ('left', 'bottom'): ax.spines[s_].set_color('#b9b8b2')
    ax.tick_params(colors=INK2, labelsize=9)


def save(fig, name, note):
    w_, h_ = fig.get_size_inches(); fig.set_size_inches(6.5, h_ * 6.5 / w_ + 0.25 * note.count('\n'))
    note = '\n'.join(textwrap.fill(par, 105) for par in note.split('\n'))
    nl = note.count('\n') + 1; fh = fig.get_size_inches()[1]
    fig.text(0.01, 0.01, note, fontsize=7.5, color=INK2, va='bottom')
    fig.tight_layout(rect=(0, (0.08 + 0.13 * nl) / fh, 1, 1)); fig.savefig(name, facecolor=SURF, dpi=200); plt.close(fig)


# Figure 0: the three array organizations (same style as evaluation_report.md Figure A: orange = different from GenDP)
from matplotlib.patches import Rectangle, FancyArrowPatch
OR, ORF, BL, GR = '#d4500f', '#fbe3d6', '#3a6fb0', '#8a8986'


def box(ax, x, y, w, h, txt='', ec=INK2, fc='white', lw=1.0, fs=6.5, tc=INK, bold=False):
    ax.add_patch(Rectangle((x, y), w, h, ec=ec, fc=fc, lw=lw))
    if txt: ax.text(x + w / 2, y + h / 2, txt, ha='center', va='center', fontsize=fs, color=tc, weight='bold' if bold else None)


def arrow(ax, x0, y0, x1, y1, c=BL, ls='-'):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle='-|>', mutation_scale=6, color=c, lw=0.8, ls=ls))


def pes(ax, x, y, n, w=0.42, h=0.55, gap=0.12, ec=INK2):
    for i in range(n):
        box(ax, x + i * (w + gap), y, w, h, 'PE' if w > 0.3 else '', ec=ec, fs=4.5)
        if i: arrow(ax, x + i * (w + gap) - gap, y + h / 2, x + i * (w + gap), y + h / 2)
    return x + n * (w + gap) - gap


def sq(ax, x, y, n, w, h, gap):
    for i in range(n):
        box(ax, x + i * (w + gap), y, w, h, ec=INK2)
        if i: arrow(ax, x + i * (w + gap) - gap, y + h / 2, x + i * (w + gap), y + h / 2)
    return x + n * (w + gap) - gap


FS = 9


def panel(h, title, color, ylim=10):
    fig, ax = plt.subplots(figsize=(9, h), facecolor=SURF)
    ax.set_xlim(0, 20); ax.set_ylim(0, ylim); ax.axis('off'); ax.set_facecolor(SURF)
    ax.set_title(title, loc='left', fontsize=11, color=color)
    return fig, ax


def finish(fig, name, note):
    fig.text(0.02, 0.02, note, fontsize=8.5, color=INK2, va='bottom')
    fig.tight_layout(rect=(0, 0.04 + 0.035 * note.count('\n'), 1, 1)); fig.savefig(name, facecolor=SURF, dpi=200); plt.close(fig)


# (a) GenDP, 16 arrays x 4 PEs
fig, ax = panel(4.6, 'GenDP: 16 independent arrays of 4 PEs (+1 floating-point array)', INK)
for r in range(4):
    for c in range(4):
        x0, y0 = 0.3 + c * 4.9, 7.6 - r * 2.45
        box(ax, x0, y0, 4.5, 1.9, ec=INK2)
        box(ax, x0 + 0.15, y0 + 0.4, 1.2, 1.1, 'ctrl +\nbuffers', fs=7)
        sq(ax, x0 + 1.6, y0 + 0.55, 4, 0.55, 0.8, 0.17)
finish(fig, 'fig_arrays_gendp.png', 'Each array has its own control and input/output buffers and runs its own task. The arrays can also be\n'
       'chained into one 64-PE array (GenDP runs Chain that way). PE internals: evaluation_report.md Figure A.')

# (b) GenDP-MT, first evaluated: one 64-PE array, 2 contexts
fig, ax = panel(4.6, 'GenDP-MT as first evaluated: one array of 64 PEs, 2 thread contexts', OR)
box(ax, 0.3, 8.2, 5.2, 1.5, 'array controller\n+ scheduler (2 contexts)', ec=OR, fc=ORF, lw=1.3, fs=FS)
box(ax, 6.0, 8.2, 4.0, 1.5, 'HEAD / TAIL\nstreams', ec=OR, fc=ORF, lw=1.3, fs=FS)
box(ax, 10.5, 8.2, 9.2, 1.5, 'loop FIFO (ring)', ec=OR, fc=ORF, lw=1.3, fs=FS)
ys = [6.5, 5.1, 3.7, 2.3]
for i, y in enumerate(ys):
    end = sq(ax, 0.6, y, 16, 0.7, 0.85, 0.42)
    if i < 3: arrow(ax, end - 0.35, y, end - 0.35, ys[i + 1] + 0.85, c=BL)
box(ax, 0.3, 0.3, 19.4, 1.3, 'shared: L1 cache 256 KB -> L2 (AXI), task queue (8 tasks)', ec=OR, fc=ORF, lw=1.3, fs=FS)
finish(fig, 'fig_arrays_gendpmt_first.png', 'Orange: different from GenDP. All 64 PEs form one chain (blue arrows) and run one task at a time; the two thread\n'
       'contexts take turns. Each group of 4 PEs also has a port to the L1 (not drawn). PE internals: evaluation_report.md Figure A.')

# (c) GenDP-MT with independent arrays
fig, ax = panel(5.0, 'GenDP-MT with independent arrays: 4 arrays of 16 PEs (or 8 of 8), 1 context each', OR, ylim=10.5)
yy = [8.3, 6.2, 4.1, 2.0]
for i, y in enumerate(yy):
    box(ax, 0.2, y - 0.25, 19.6, 1.8, ec=OR, lw=1.1)
    box(ax, 0.35, y + 0.65, 2.6, 0.75, 'controller', ec=OR, fc=ORF, lw=1.1, fs=8)
    box(ax, 0.35, y - 0.12, 2.6, 0.7, 'streams', ec=OR, fc=ORF, lw=1.1, fs=8)
    box(ax, 3.2, y + 0.9, 16.4, 0.5, 'loop FIFO', ec=OR, fc=ORF, lw=1.1, fs=8)
    sq(ax, 3.2, y - 0.05, 16, 0.62, 0.8, 0.43)
    if i < 3: ax.plot([19.3, 19.3], [y - 0.05, yy[i + 1] + 0.75], color=OR, lw=1.6, ls=(0, (2, 1.5)))
box(ax, 0.2, 0.1, 19.6, 1.2, 'shared by all arrays: L1 cache 256 KB -> L2 (AXI), task queue (8 tasks)', ec=OR, fc=ORF, lw=1.3, fs=FS)
finish(fig, 'fig_arrays_gendpmt_batched.png', 'Orange: different from GenDP. Each array has its own controller, streams and loop FIFO and runs its own task. The MODE\n'
       'register joins the arrays into one 64-PE array (orange dashed links), as in the first-evaluated design, for work such as\n'
       'Nussinov. The PE is unchanged. Extra memory: about 96 KB (design estimate, spec/batched.md section 5).')


# Figure 1: GenDP's workloads vs GenDP's chip
series = [('GenDP-MT, first evaluated (1 x 64)', 1), ('independent arrays, joined (1 x 64)', 2), ('independent arrays, 4 x 16', 3)]
if HAS8: series.append(('independent arrays, 8 x 8', 4))
fig, ax = plt.subplots(figsize=(7.2, 4.2), facecolor=SURF)
nb = len(series) + 1; bw = 0.8 / nb
for i, (lbl, k) in enumerate(series):
    xs = [j + (i - (nb - 1) / 2) * bw for j in range(len(FROWS))]
    vals = [r[k] if r[k] is not None else 0 for r in FROWS]
    b = ax.bar(xs, vals, bw, color=C[i], label=lbl)
    for b_, v in zip(b, vals):
        if v: ax.text(b_.get_x() + b_.get_width() / 2, v, f'{v:.2f}', ha='center', va='bottom', fontsize=5.5, color=INK)
xs = [j + (nb - 1 - (nb - 1) / 2) * bw for j in range(4)]
cv = [F4[n][0] / F4[n][1] for n in ('BSW', 'PairHMM', 'POA', 'Chain')]
b = ax.bar(xs, cv, bw, color='none', edgecolor=INK2, hatch='///', lw=0.8, label='estimate: split into 16 arrays of 4 PEs like GenDP (Table 3, step 3)')
for b_, v in zip(b, cv): ax.text(b_.get_x() + b_.get_width() / 2, v, f'{v:.2f}', ha='center', va='bottom', fontsize=5.5, color=INK2)
ax.axhline(1, color=INK, lw=1, ls='--'); ax.text(1.0, 1.02, 'GenDP = 1', ha='center', va='bottom', fontsize=8, color=INK)
ax.set_xticks(range(len(FROWS))); ax.set_xticklabels([r[0] for r in FROWS])
style(ax, "GenDP's workloads: GenDP-MT relative to GenDP", 'throughput vs GenDP (higher = faster)')
ax.set_ylim(0, 1.95); ax.legend(fontsize=7.5, frameon=False, loc='upper left')
save(fig, 'fig_batched_vs_gendp.png', 'Same pairs and tasks as evaluation_report.md section 9 (Chain: see end of caption), every result equal to GenDP\'s golden output; per cycle, '
     'equal clocks assumed. Both designs timed the same way: each task\'s own time, setup excluded, divided evenly over the arrays '
     '(GenDP = one 4-PE array / 16, as in evaluation_report.md Table 9.1). Hatched: estimate from one 4-PE GenDP-MT array running alone, times 16 (Table 3, step 3); the design cannot be split this way. 8 x 8 not run for POA. Chain: first 500 anchors of 20 reads; GenDP runs Chain on one 64-PE array. '
     'GenDP-MT RTL, L2 latency 200.')


# Figure 2: 8 independent tasks, split vs joined at the same number of contexts per array
ks = list(b1)
fig, ax = plt.subplots(figsize=(7.2, 3.8), facecolor=SURF)
for i, (lbl, vals) in enumerate([('1 context per array (4 x 16 vs 1 x 64)', [b1[k][2] / b1[k][3] for k in ks]),
                                  ('2 contexts per array (8 in total split, 2 joined)', [b2[k][2] / b2[k][3] for k in ks])]):
    b = ax.bar([j + (i - 0.5) * 0.38 for j in range(len(ks))], vals, 0.38, color=C[i], label=lbl)
    for b_, v in zip(b, vals): ax.text(b_.get_x() + b_.get_width() / 2, v, f'{v:.2f}', ha='center', va='bottom', fontsize=7.5, color=INK)
ax.axhline(1, color=INK, lw=1, ls='--')
ax.set_xticks(range(len(ks))); ax.set_xticklabels(ks, fontsize=8.5)
style(ax, '8 independent tasks: 4 arrays of 16 vs one 64-PE array', 'speedup from splitting (higher = faster)')
ax.legend(fontsize=8, frameon=False, loc='upper right')
save(fig, 'fig_batched_items.png', '8 tasks per kernel, 64 PEs, L2 latency 200, every task checked (Table 5). Each bar compares split and joined '
     'with the same number of thread contexts per array. GenDP is not in this test.')


# Nussinov and Policy Evaluation on the batched design (batched/new_kernels_batched.py)
def nus_rows():
    """{(input, lat): {mode: add-max/cycle/PE}}, input order kept."""
    out_, order = {}, []
    for line in open(f'{E}/batched/nussinov_batched.md'):
        c = [v.strip() for v in line.strip().strip('|').split('|')]
        if line.startswith('|') and len(c) == 8 and c[1].isdigit():
            out_[(c[0], int(c[1]))] = {'joined': float(c[3]), '4x16': float(c[5]), '8x8': float(c[7])}
            if c[0] not in order: order.append(c[0])
    return out_, order


def pol_rows():
    out_, order = {}, []
    for line in open(f'{E}/batched/policy_batched.md'):
        c = [v.strip() for v in line.strip().strip('|').split('|')]
        if line.startswith('|') and len(c) == 6 and c[1].isdigit():
            out_[(c[0], int(c[1]))] = {'joined': float(c[2]), '4x16': float(c[3]), '8x8': float(c[4]), 'joined_ss': float(c[5])}
            if c[0] not in order: order.append(c[0])
    return out_, order


NU, NUO = nus_rows()
PO, POO = pol_rows()
GN = {}
for line in open(f'{E}/nussinov/gendp_estimate_best.txt'):
    c = line.split('|')
    if len(c) == 8 and c[0].strip().isdigit():
        GN[int(c[0])] = (float(c[5]), None if c[6].strip() == '-' else float(c[6]))
GP = {}   # evaluation_report.md Table 8.1: (one 4-PE array bound, chip bound for one problem over 16 arrays), cycles per sweep
for line in open(f'{E}/report/evaluation_report.md'):
    c = [v.strip() for v in line.strip().strip('|').split('|')]
    if (line.startswith('| I32, 512') or line.startswith('| F16, ')) and len(c) == 6:
        GP[c[0].replace('1,024', '1024')] = (None if c[2] == 'n/a' else int(c[2].replace(',', '')),
                                              None if c[4] == 'n/a' else int(c[4].replace(',', '')))


def nlen(name): return int(name.rsplit('n = ', 1)[1])


def gendp_nus(name):
    one, b4 = GN[nlen(name)]
    return (b4, 'batch of 4, 8-bit') if b4 and b4 > one else (one, 'one RNA, 32-bit')


def gendp_pol(name):
    """GenDP lower bound, cycles per sweep per problem for the chip with many independent problems: the better of one
    problem per 4-PE array (bound / 16) and one problem split over all 16 arrays (chip bound)."""
    a, chip = GP[name]
    return None if a is None else min(a / 16, chip)


# Figure 3: Nussinov and Policy on the batched design vs GenDP
MODES3 = [('joined', 'GenDP-MT, joined (1 x 64)'), ('4x16', 'GenDP-MT, 4 x 16'), ('8x8', 'GenDP-MT, 8 x 8')]
def short(nm):
    n = nlen(nm)
    return f'random\nn = {n}' if nm.startswith('random') else nm.split(' ')[0].replace('rfam_', '').split('_')[0] + f'\nn = {n}'


fig, ax = plt.subplots(figsize=(9, 4.4), facecolor=SURF)
for i, (mo, lbl) in enumerate(MODES3):
    vals = [NU[(nm, 200)][mo] / gendp_nus(nm)[0] for nm in NUO]
    b = ax.bar([j + (i - 1) * 0.27 for j in range(len(NUO))], vals, 0.27, color=C[i], label=lbl)
    for b_, v in zip(b, vals): ax.text(b_.get_x() + b_.get_width() / 2, v + 0.02, f'{v:.2f}', ha='center', va='bottom', fontsize=6.5, color=INK, rotation=90)
ax.axhline(1, color=INK, lw=1, ls='--'); ax.text(-0.45, 1.04, 'GenDP = 1', ha='left', va='bottom', fontsize=8, color=INK)
ax.set_xticks(range(len(NUO))); ax.set_xticklabels([short(nm) for nm in NUO], fontsize=8.5)
ax.set_ylim(0, 3.6)
style(ax, 'Nussinov, 8 RNAs: GenDP-MT relative to GenDP', 'vs GenDP (higher = faster)')
ax.legend(fontsize=8, frameon=False, loc='upper left')
save(fig, 'fig_batched_nussinov.png', 'Table 6. L2 latency 200, 8 RNAs per input, one context per array, every result checked against the golden model. '
     'GenDP: its best form per length (evaluation_report.md Table 4.1); 4 RNAs per PE in 8-bit up to n = 255, one 32-bit RNA above.')

fig, ax = plt.subplots(figsize=(5.2, 4.2), facecolor=SURF)
pk = [nm for nm in POO if gendp_pol(nm)]
for i, (mo, lbl) in enumerate(MODES3):
    vals = [gendp_pol(nm) / PO[(nm, 200)][mo] for nm in pk]
    b = ax.bar([j + (i - 1) * 0.27 for j in range(len(pk))], vals, 0.27, color=C[i], label=lbl)
    for b_, v in zip(b, vals): ax.text(b_.get_x() + b_.get_width() / 2, v + 0.01, f'{v:.2f}', ha='center', va='bottom', fontsize=7.5, color=INK)
ax.axhline(1, color=INK, lw=1, ls='--'); ax.text(-0.45, 1.02, 'GenDP lower bound = 1', ha='left', va='bottom', fontsize=8, color=INK)
ax.set_xticks(range(len(pk))); ax.set_xticklabels(['I32\n512 states, 4 nz', 'F16\n256 states, 4 nz'], fontsize=8.5)
ax.set_ylim(0, 1.25)
style(ax, 'Policy Evaluation, 8 problems', 'throughput vs GenDP (higher = faster)')
ax.legend(fontsize=7.5, frameon=False, loc='upper right', bbox_to_anchor=(1, 0.93))
save(fig, 'fig_batched_policy.png', 'Table 7. L2 latency 200. GenDP: lower bound (compute ignored); its real time is higher, so these ratios '
     'favour GenDP. The 1,024-state problems do not fit on GenDP and are not shown.')


def sixteen_pe(path):
    for line in open(f'{E}/baseline_on_mt/{path}'):
        c = [v.strip() for v in line.strip().strip('|').split('|')]
        if len(c) == 7 and c[1] == '16' and c[0].startswith('GenDP-MT'): return int(c[4])
KN = ('BSW', 'PairHMM', 'POA', 'Chain')
CH = {nm: MT[nm][1] for nm in KN}
M4 = {nm: MT[nm][0][S4] for nm in KN}
S16 = {'BSW': sixteen_pe('bsw_gendp_kernel.md'), 'PairHMM': sixteen_pe('phmm_gendp_kernel.md'), 'POA': sixteen_pe('poa_gendp_kernel.md'),
       'Chain': sixteen_pe('chain_gendp_kernel.md')}
D = {}
for nm in KN:
    ideal4 = CH[nm] / (S16[nm] / 4)             # four 16-PE arrays, each at its first-evaluated per-task throughput
    ceil = F4[nm][0] / F4[nm][1]                # sixteen 4-PE arrays, same
    D[nm] = dict(meas=CH[nm] / M4[nm], ideal4=ideal4, ceil=ceil, share=M4[nm] / (S16[nm] / 4), under=ceil / ideal4,
                 slow=F4[nm][1] / F4[nm][0], loss=dv(ceil, R[nm][1]), rec=dv(R[nm][3], R[nm][1]),
                 lat1=CH[nm] / LAT1[nm][0][S4] if nm in LAT1 else None,
                 whole=OLD[nm][[k_ for k_ in OLD[nm] if k_.startswith('chip')][0]] / OLD[nm][S4] if nm in OLD else None)
POAsplit = sixteen_pe('poa_gendp_kernel.md') / first_eval_cycles('poa_gendp_kernel.md')   # one task alone, 16 vs 64 PEs
CH64 = chain_pe(64) / MT['Chain'][1]          # Chain, same array size (64 PEs): GenDP-MT cycles / GenDP cycles
VER = {nm: MT[nm][0][J] / first_eval_cycles(fe) for nm, fe in (('BSW', 'bsw_gendp_kernel.md'), ('PairHMM', 'phmm_gendp_kernel.md'))}
jn = {k: b1[k][2] / b2[k][2] for k in ks}
ceil3 = {k: 4 * b1[k][0] / b1[k][1] for k in ks}

w(f"""# GenDP-MT with independent PE arrays

This report evaluates one change to GenDP-MT: running its 64 PEs as several independent arrays instead of one 64-PE array.
What is not repeated here (the kernels, how results are checked against GenDP, GenDP's own numbers) is as in
`evaluation_report.md`, which evaluated GenDP-MT with one 64-PE array.

## Verdict: is the design worth it?

**What it is good for:**
- **Nussinov on long RNAs (256 to 1,022 bases): GenDP-MT is much faster than GenDP, and the gap grows with length.** GenDP's
  fast 8-bit mode only holds n <= 255; above that it folds one 32-bit RNA per array at about 0.46-0.47 add-max per cycle per PE.
  GenDP-MT is 1.7x faster at n = 256 and 2.75x at n = 350 (8 RNAs, Table 6), and 4.4x at n = 510 (one RNA on 64 PEs,
  `evaluation_report.md` section 4). Many real RNAs fall in this range, for example bacterial RNase P RNA (the 350-base RNA
  here) and other structural RNAs of a few hundred bases. Ribosomal RNAs (16S, about 1,500 bases) and longer RNAs exceed
  GenDP-MT's 1,022-base limit as well.
- **Policy Evaluation with 1,024 states**, which does not fit in GenDP's 512-word scratchpad (Table 7). This is a memory-capacity
  win more than a performance one: a 16-core CPU sweeps these problems at about the same speed (GenDP-MT 0.9x to 1.9x at an
  assumed 2 GHz, `evaluation_report.md` section 10.2).
- It handles both small and large tasks: 4 x 16 for many small tasks, one 64-PE array for one large task. On GenDP's
  own workloads, splitting is 1.6x to 2.7x faster than the first-evaluated design on BSW and PairHMM (Table 1).

**What it costs:**
- On GenDP's own workloads GenDP is 1.9x to 7.7x faster (BSW 7.7x, PairHMM 3.6x, POA 1.9x,
  Chain 5.3x; Table 1), mainly because each GenDP-MT PE takes more cycles per cell (BSW 4.5x, of which an estimated 1.85x is from
  having no 8-bit mode, section 2.1).
- Small instances of the new algorithms: GenDP is 2.4x to 5.7x faster on RNAs up to n = 255, and at least 3.7x faster on the
  Policy problems GenDP can hold (Tables 6 and 7; GenDP's Policy numbers are a lower bound on its time).
- About 1.8x GenDP's area (estimate, 1.4x to 2.0x; `evaluation_report.md` section 11), plus about 96 KB for the independent
  arrays. Clock speed not known.
- A 16-core CPU is faster on Nussinov than a 16-PE GenDP-MT (0.16x to 0.57x at an assumed 2 GHz) and close on Policy
  Evaluation (`evaluation_report.md` section 10). The design's synthesis so far reaches 215 to 483 MHz (section 11), not 2 GHz.
- The second thread context gains 1.01x to 1.10x (`evaluation_report.md` section 6).

**Bottom line:** as a replacement for GenDP this is a negative result: it is slower on everything GenDP already runs and on
short RNAs. Its clear win is Nussinov on long RNAs, 1.7x to 4.4x faster than GenDP from 256 to 510 bases, growing with length.
For Policy Evaluation it adds capacity, not speed. Of the two additions, independent arrays are worth keeping (cheap, and they
recover part of the loss on small tasks); multithreading is not.

## 1. What changes

GenDP has 16 independent arrays of 4 PEs, each with its own control, and can chain them into one 64-PE array. GenDP-MT, as
first evaluated, has only the chained form: one 64-PE array, shared in time by two thread contexts. On GenDP's BSW and PairHMM
workloads it fell far behind GenDP (`evaluation_report.md` section 9) for two reasons of similar weight: one 64-PE array
cannot be kept busy by one short alignment while GenDP runs 16 at once ({D['BSW']['loss']:.1f}x lost on BSW, {D['PairHMM']['loss']:.1f}x on PairHMM), and
each PE is slower than GenDP's ({D['BSW']['slow']:.1f}x and {D['PairHMM']['slow']:.1f}x; Table 4 below). Independent arrays address only the first.

The 64 PEs run as 4 arrays of 16 (8 arrays of 8 in a second build), each with its own control unit, stream engines and loop
FIFO, each running its own task. A mode register joins them back into one 64-PE array for work that needs it (Nussinov,
section 4). Multithreading is off: one context per array (section 5).

![GenDP's arrays](fig_arrays_gendp.png)

*Figure 0a: GenDP.*

![GenDP-MT, first evaluated](fig_arrays_gendpmt_first.png)

*Figure 0b: GenDP-MT as first evaluated in `evaluation_report.md`.*

![GenDP-MT, independent arrays](fig_arrays_gendpmt_batched.png)

*Figure 0c: GenDP-MT with independent arrays, the version evaluated here. Only the grouping and control of the 64 PEs change.*

| | GenDP-MT, first evaluated | With independent arrays |
|---|---|---|
| Arrays | 1 x 64 PEs | 4 x 16 (or 8 x 8), or joined 1 x 64 |
| Control unit, stream engines, loop FIFO | 1 | 1 per array |
| Tasks running at once | 1 (2 contexts take turns) | 1 per array |
| Shared by all PEs | L1, memory port, task queue (8 tasks) | the same |
| Kernels | | unchanged (they read the array size at run time) |
| Extra memory | | about 96 KB: three more loop FIFOs and control-unit instruction memories (design estimate, not synthesized) |

## 2. GenDP's workloads, compared with GenDP

The same pairs and tasks as `evaluation_report.md` section 9 (BSW: 2,048 pairs, PairHMM: 1,024 pairs, POA: GenDP's tasks 1-4),
run by kernels that produce exactly GenDP's results; every result was checked against GenDP's golden output: {nbad} wrong.
The remaining differences in the work done (padding, early stops) are listed in `evaluation_report.md` section 9.
GenDP-MT is timed as in `evaluation_report.md` section 9, the same way as GenDP: each task's own run time, setup excluded,
divided evenly over the arrays (for GenDP, one 4-PE array's time divided by 16). The arrays still share the L1 and the
memory port while their tasks run, so any slowdown from that is included.

| GenDP workload | GenDP-MT, first evaluated (1 x 64) | Independent arrays, joined (1 x 64) | **4 x 16** | **8 x 8** |
|---|---|---|---|---|
""" + ''.join(f'| {r[0]} | {x(r[1])} | {x(r[2])} | **{x(r[3])}** | {"**" + x(r[4]) + "**" if r[4] else "not run"} |\n' for r in rows) + f"""
*Table 1: throughput relative to GenDP (GenDP = 1) on the same work; higher is faster. Per cycle, equal clocks assumed.
GenDP-MT at L2 latency 200; GenDP's simulator has no memory latency, which favours GenDP (section 2.1). The first-evaluated
column is the earlier version of GenDP-MT; with the same single 64-PE array, the later version used for the other columns
takes {(VER['BSW'] - 1) * 100:.0f}% (BSW) and {(VER['PairHMM'] - 1) * 100:.0f}% (PairHMM) more cycles; Chain was not run on the earlier version. Chain: the
first 500 anchors of each of GenDP's first 20 reads (10,000 anchors), both sides; GenDP runs Chain on its 64 PEs as one array.*

![GenDP's workloads vs GenDP](fig_batched_vs_gendp.png)

*Figure 1: Table 1 as bars. Hatched: step 3 of Table 3 (sixteen 4-PE arrays, each running alone), the most any split can reach.*

- **Splitting the array helps BSW and PairHMM: 4 x 16 runs them {R['BSW'][3] / R['BSW'][2]:.1f}x and {R['PairHMM'][3] / R['PairHMM'][2]:.1f}x as fast as the joined array,
  and 8 x 8 a little faster again ({x(R['BSW'][4])} and {x(R['PairHMM'][4])} of GenDP).** Both stay well below GenDP; section 2.1
  breaks the gap down.
- **POA is about 0.5x of GenDP in both arrangements measured**, as in `evaluation_report.md`. One POA task keeps a 64-PE array
  busy (one task alone takes {POAsplit:.1f}x longer on 16 PEs than on 64), so splitting gains little.
- **Chain is GenDP-MT's weakest workload and gains most from splitting** ({R['Chain'][3] / R['Chain'][2]:.1f}x with 4 x 16, {R['Chain'][4] / R['Chain'][2]:.1f}x with 8 x 8):
  GenDP-MT's Chain runs faster on a smaller array (one read takes {chain_pe(64) / chain_pe(16):.1f}x longer on 64 PEs than on 16), unlike
  GenDP's, which uses all 64 PEs.
- **Setup is excluded on both sides, but GenDP-MT's is much larger, so this favours GenDP-MT.** GenDP's excluded setup is 37
  cycles per batch of 4 pairs; GenDP-MT's (fetching the task, loading the kernel program) is about 1,000 cycles per task
  (`evaluation_report.md` section 9). Timed over whole runs, which also includes waiting for each group of 8 tasks (the task
  queue's size) before submitting the next, 4 x 16 drops to {D['BSW']['whole']:.2f}x and {D['PairHMM']['whole']:.2f}x.

Table 1 assumes there are enough independent tasks to keep every array busy, as GenDP's numbers do. Table 2 instead
compares one array with one array: how fast a single GenDP-MT array gets through a task, against a single GenDP 4-PE array.

| GenDP workload | GenDP-MT, first evaluated: one 64-PE array | Joined: one 64-PE array | **4 x 16: one 16-PE array** | **8 x 8: one 8-PE array** |
|---|---|---|---|---|
""" + ''.join(f'| {r[0]} | {x(r[1])} | {x(r[2])} | **{x(r[3])}** | {"**" + x(r[4]) + "**" if r[4] else "not run"} |\n' for r in PT) + f"""
*Table 2: per task, relative to one GenDP 4-PE array (= 1), higher is faster: GenDP's total time for all tasks on one array,
divided by GenDP-MT's summed task times on one array of the given size. Same tasks, setup excluded, L2 latency 200. The 4 x 16
and 8 x 8 columns include the slowdown from the arrays sharing the L1 and memory port. Chain: relative to GenDP's one 64-PE
array, the only arrangement GenDP runs it in.*

- **Array for array, GenDP-MT finishes a task faster on PairHMM and POA, because its arrays have more PEs.** On BSW even a
  64-PE array is slower than GenDP's 4-PE array ({x(PT[0][2])}); on Chain every GenDP-MT array is far slower than GenDP's 64-PE array.
- **This is what matters when there are fewer tasks than arrays.** POA's data has only 4 tasks (the alignments inside a task
  depend on each other), so GenDP can use only 4 of its 16 arrays and its total time is its longest task. On those 4 tasks
  GenDP-MT is {POA4[S4]:.1f}x faster than GenDP with 4 x 16 and {POA4[J]:.1f}x with the joined array (`evaluation_report.md` section 9 states
  the same case).

### 2.1 Why 4 x 16 is still below GenDP

Table 3 starts from the measured 4 x 16 result and removes one cause at a time. Each row is GenDP-MT's throughput relative to
GenDP; the factor in brackets is how much that step gains. What is left after step 3 is the gap in per-PE throughput.

| | BSW | PairHMM | POA | Chain | What the step removes |
|---|---|---|---|---|---|
| 1. 4 x 16, as measured (Table 1) | {D['BSW']['meas']:.2f}x | {D['PairHMM']['meas']:.2f}x | {D['POA']['meas']:.2f}x | {D['Chain']['meas']:.2f}x | |
| 2. Each 16-PE array as if it ran alone | {D['BSW']['ideal4']:.2f}x ({D['BSW']['share']:.2f}x) | {D['PairHMM']['ideal4']:.2f}x ({D['PairHMM']['share']:.2f}x) | {D['POA']['ideal4']:.2f}x ({D['POA']['share']:.2f}x) | {D['Chain']['ideal4']:.2f}x ({D['Chain']['share']:.2f}x) | The 4 arrays slowing each other through the shared L1 and memory port |
| 3. Split further, into 16 arrays of 4 PEs like GenDP | {D['BSW']['ceil']:.2f}x ({D['BSW']['under']:.2f}x) | {D['PairHMM']['ceil']:.2f}x ({D['PairHMM']['under']:.2f}x) | {D['POA']['ceil']:.2f}x ({D['POA']['under']:.2f}x) | {D['Chain']['ceil']:.2f}x ({D['Chain']['under']:.2f}x) | PEs left idle because one task cannot keep 16 PEs busy |
| **Remaining gap: per-PE throughput** | **{D['BSW']['slow']:.1f}x** | **{D['PairHMM']['slow']:.1f}x** | **{D['POA']['slow']:.1f}x** | **{D['Chain']['slow']:.1f}x** | GenDP-MT's PE needs more cycles for the same work (Table 4) |

*Table 3: rows 2 and 3 are GenDP-MT's time for all tasks on one 16-PE (or 4-PE) array with nothing else running, divided by 4
(or 16), from `evaluation_report.md` section 9. Those runs used the earlier version of GenDP-MT, which is {(VER['BSW'] - 1) * 100:.0f}% (BSW) and
{(VER['PairHMM'] - 1) * 100:.0f}% (PairHMM) faster on a single 64-PE array, so part of step 2 may be the version change rather than sharing.
Chain: rows 2 and 3 from the same build as row 1 (RUN 0177); GenDP runs Chain as one 64-PE array, so its remaining gap compares
GenDP-MT's sixteen 4-PE arrays with that array.*

- **Step 2: sharing costs up to {(D['BSW']['share'] - 1) * 100:.0f}% (BSW), {(D['PairHMM']['share'] - 1) * 100:.0f}% (PairHMM) and {(D['POA']['share'] - 1) * 100:.0f}% (POA)** (see the caption). Memory latency costs
  more on top: with an ideal memory (L2 latency 1, closest to GenDP's simulator, which has none), 4 x 16 as measured reaches
  {D['BSW']['lat1']:.2f}x (BSW) and {D['PairHMM']['lat1']:.2f}x (PairHMM).
- **Step 3: after it, splitting has no more to give,** since that is GenDP's own layout. It matters for BSW and PairHMM, whose short
  pairs leave PEs idle, and most for Chain; POA already keeps them busy. 8 x 8 recovers part of it ({x(R['BSW'][4])}, {x(R['PairHMM'][4])}). 16 x 4 cannot be built
  without RTL changes: each array needs at least one thread context of its own, and the design has at most 8.
- **The remaining gap, per-PE throughput, is the largest factor, and no way of splitting the array changes it.** At GenDP's own
  array size, 4 PEs, the same tasks take GenDP-MT more cycles than GenDP:

| GenDP workload | Values per PE, GenDP | Values per PE, GenDP-MT | GenDP, 4 PEs (cycles) | GenDP-MT, 4 PEs (cycles) | GenDP-MT slower by |
|---|---|---|---|---|---|
| BSW | 4 pairs at once (8-bit) | 2 pairs at once (16-bit) | {F4['BSW'][0]:,} | {F4['BSW'][1]:,} | {D['BSW']['slow']:.1f}x |
| PairHMM | 1 pair (32-bit) | 1 pair (32-bit) | {F4['PairHMM'][0]:,} | {F4['PairHMM'][1]:,} | {D['PairHMM']['slow']:.1f}x |
| POA | 1 alignment (32-bit) | 1 alignment (32-bit) | {F4['POA'][0]:,} | {F4['POA'][1]:,} | {D['POA']['slow']:.1f}x |
| Chain, 64 PEs | 1 anchor (32-bit) | 1 anchor (32-bit) | {MT['Chain'][1]:,} | {chain_pe(64):,} | {CH64:.1f}x |

*Table 4: same tasks, setup excluded, L2 latency 200 (`evaluation_report.md` section 9). GenDP's widths from its host code
(`bsw.cpp`: batches of `SIMD_WIDTH8` pairs; `phmm.cpp`, `poa.cpp`, `chain.cpp`: `simd = 0`); GenDP-MT has 32-bit, 2 x 16-bit and
2 x 16-bit float modes, and no 8-bit mode. Chain at 64 PEs, the only array size GenDP runs it on (Chain rows: RUN 0176, 0177).*

**Estimated effect of 16-bit instead of 8-bit values (BSW only).** GenDP packs four BSW pairs into each PE using 8-bit values;
GenDP-MT has no 8-bit mode, so it packs two. `evaluation_report.md` section 5 measured what doubling the lanes is worth on
GenDP-MT's BSW: going from one 32-bit pair to two 16-bit pairs per PE made it 1.84x to 1.86x faster. Assuming a further
doubling to four 8-bit pairs would gain the same, an 8-bit mode would make BSW about 1.85x faster (at most 2x), and BSW's
per-PE gap would shrink from {D['BSW']['slow']:.1f}x to about {D['BSW']['slow'] / 1.85:.1f}x. The rest is GenDP-MT's kernel taking more
cycles per cell. This is an estimate: GenDP-MT has no 8-bit mode to measure (its fourth data format is reserved).

For PairHMM, POA and Chain both designs use 32-bit
values, so all of their gap is more cycles per cell. On Chain GenDP takes {MT['Chain'][1] / 10000:.1f} cycles per anchor and GenDP-MT {chain_pe(64) / 10000:.0f}. Which parts of GenDP-MT's PE cause the extra cycles was not measured.

## 3. Throughput on 8 independent tasks per kernel

A second test with 8 independent tasks per kernel; a task is one complete problem (Nussinov: one RNA of n = 256; Policy Evaluation: 1,024 states x 8 nonzeros
(F16) and 512 x 4 (I32), 8 sweeps; BSW and PairHMM: a 64-row reference against a 256-long query; POA: a 300-node graph against
a 64-long sequence), every task checked. GenDP is not in this test.

| Kernel | 4 x 16 vs 1 x 64, 1 context per array | 1 context, if arrays never slowed each other | 4 x 16 vs 1 x 64, 2 contexts per array | One task alone: time on 16 PEs vs 64 |
|---|---|---|---|---|
""" + ''.join(f'| {k} | {b1[k][2] / b1[k][3]:.2f}x | {ceil3[k]:.2f}x | {b2[k][2] / b2[k][3]:.2f}x | {b1[k][1] / b1[k][0]:.2f}x |\n' for k in ks) + f"""
*Table 5: speedup from splitting, higher is faster, at the same number of contexts per array (2-context column: 8 contexts
split vs 2 joined). Column 2: 4 x (one task on 64 PEs) / (one task on 16 PEs).
Last column: how many times longer a single task takes on one 16-PE array than on all 64 PEs.*

![8 independent tasks](fig_batched_items.png)

*Figure 2: columns 1 and 3 of Table 5.*

- With one context per array, splitting gains up to {max(b1[k][2] / b1[k][3] for k in ks):.2f}x (Policy I32) and never loses.
- BSW gains only {b1['bsw'][2] / b1['bsw'][3]:.2f}x here against {R['BSW'][3] / R['BSW'][2]:.1f}x on GenDP's pairs (Table 1): each task here is large enough to
  keep a 64-PE array busy, so there is little to recover (at most {ceil3['bsw']:.2f}x); GenDP's pairs are short and leave most of it idle.

## 4. Nussinov and Policy Evaluation, compared with GenDP

The workloads of `evaluation_report.md` sections 4 and 8, now with 8 independent tasks: 8 RNAs per
Nussinov size and 8 problems per Policy Evaluation case, each task on one array, one context per array, every result checked
against the golden model. GenDP's numbers are those of the main report.

| input | GenDP, best form | GenDP-MT joined (1 x 64) | 4 x 16 | 8 x 8 | 4 x 16 vs joined | 4 x 16 vs GenDP | 4 x 16 vs GenDP, ideal memory |
|---|---|---|---|---|---|---|---|
""" + ''.join(f"| {nm} | {gendp_nus(nm)[0]:.2f} ({gendp_nus(nm)[1]}) | {NU[(nm, 200)]['joined']:.2f} | {NU[(nm, 200)]['4x16']:.2f} | "
              f"{NU[(nm, 200)]['8x8']:.2f} | {NU[(nm, 200)]['4x16'] / NU[(nm, 200)]['joined']:.2f}x | **{NU[(nm, 200)]['4x16'] / gendp_nus(nm)[0]:.2f}x** | "
              f"{NU[(nm, 1)]['4x16'] / gendp_nus(nm)[0]:.2f}x |\n" for nm in NUO) + f"""
*Table 6: Nussinov, add-max operations per cycle per PE (n(n^2 - 1) / 6 per RNA; higher is faster),
L2 latency 200 except the last column (latency 1). GenDP: its best form at each length (`evaluation_report.md` Table 4.1;
8-bit batches of 4 RNAs only up to n = 255). Random inputs: 8 different sequences; real RNAs: the same RNA 8 times (cycles
depend only on n).*

| problem | GenDP, many problems: at least | GenDP-MT joined (1 x 64) | 4 x 16 | 8 x 8 | 4 x 16 vs joined | 4 x 16 vs GenDP |
|---|---|---|---|---|---|---|
""" + ''.join(f"| {nm} | {(f'{gendp_pol(nm):.0f}') if gendp_pol(nm) else 'does not fit'} | {PO[(nm, 200)]['joined']:.0f} | {PO[(nm, 200)]['4x16']:.0f} | "
              f"{PO[(nm, 200)]['8x8']:.0f} | {PO[(nm, 200)]['joined'] / PO[(nm, 200)]['4x16']:.2f}x | "
              f"{('**' + x(gendp_pol(nm) / PO[(nm, 200)]['4x16']) + '**') if gendp_pol(nm) else '-'} |\n" for nm in POO) + f"""
*Table 7: Policy Evaluation, cycles per sweep per problem (lower is better), from the whole 8-sweep run
including the first sweep, L2 latency 200. GenDP: lower bound from its input rate with compute ignored (`evaluation_report.md`
Table 8.1), the better of one problem per 4-PE array (bound / 16) and one problem split over all 16 arrays; its real time is
higher, so the last column favours GenDP. The main report's steady-state difference between an 8- and a 4-sweep run is not used:
with independent arrays the tasks share the L1 and one task's time varies by up to 4x between runs, so the difference is noise.*

![Nussinov vs GenDP](fig_batched_nussinov.png)

*Figure 3: Nussinov, the "vs GenDP" columns of Table 6 for all three array forms.*

![Policy Evaluation vs GenDP](fig_batched_policy.png)

*Figure 4: Policy Evaluation, the same for Table 7 (problems GenDP can hold).*

- **Splitting helps both new kernels against the first-evaluated design.** Short RNAs gain the most ({NU[(NUO[0], 200)]['4x16'] / NU[(NUO[0], 200)]['joined']:.1f}x at n = 64,
  {NU[(NUO[4], 200)]['4x16'] / NU[(NUO[4], 200)]['joined']:.1f}x on tRNA): one short RNA leaves most of a 64-PE array idle. From n = 254 up the gain is gone
  ({NU[(NUO[2], 200)]['4x16'] / NU[(NUO[2], 200)]['joined']:.2f}x to {NU[(NUO[6], 200)]['4x16'] / NU[(NUO[6], 200)]['joined']:.2f}x), because one RNA already fills the array and the four arrays then compete for the L1/L2
  (at ideal memory 4 x 16 still gains {NU[(NUO[3], 1)]['4x16'] / NU[(NUO[3], 1)]['joined']:.1f}x at n = 256). Policy Evaluation gains {min(PO[(n, 200)]['joined'] / PO[(n, 200)]['4x16'] for n in POO):.2f}x to {max(PO[(n, 200)]['joined'] / PO[(n, 200)]['4x16'] for n in POO):.2f}x.
- **Against GenDP, Nussinov wins clearly on long RNAs.** GenDP's 8-bit form holds only n <= 255; above that it runs one
  32-bit RNA per array; there 4 x 16 is {NU[(NUO[3], 200)]['4x16'] / gendp_nus(NUO[3])[0]:.2f}x (n = 256) and {NU[(NUO[6], 200)]['4x16'] / gendp_nus(NUO[6])[0]:.2f}x (RNaseP, n = 350) faster than GenDP, and `evaluation_report.md` section 4 measured 4.4x at n = 510. For shorter RNAs GenDP packs 4 RNAs per PE in 8-bit
  and is 2.4x to 5.7x faster than the best GenDP-MT form here.
- These numbers are below the per-PE numbers of `evaluation_report.md` Table 4.1 (for example 0.85 add-max/cycle/PE at
  n = 64 on 4 PEs). Those came from one small array alone; GenDP-MT cannot be split into 16 independent arrays of 4 (at most 8
  arrays), and arrays that run at the same time slow each other through the shared L1 (16 PEs alone: 0.42 at n = 64; one of four 16-PE arrays: {NU[(NUO[0], 200)]['4x16']:.2f}).
- **Policy Evaluation stays below GenDP's bound** on the problems GenDP can hold ({min(gendp_pol(n) / PO[(n, 200)]['4x16'] for n in POO if gendp_pol(n)):.2f}x to {max(gendp_pol(n) / PO[(n, 200)]['4x16'] for n in POO if gendp_pol(n)):.2f}x): with many independent problems, each
  GenDP array takes its own, which is GenDP's best case. GenDP-MT's advantage remains the 1,024-state problems, which do not fit in GenDP's SPM.
- 8 x 8 is slower than 4 x 16 in every case here, and slower than joined except on the shortest RNAs (n <= 76) and on all Policy problems.

## 5. Multithreading

With 2 contexts per array, splitting loses on some kernels (Table 5): Policy Evaluation F16 runs at
{b2['policy F16'][2] / b2['policy F16'][3]:.2f}x and I32 at {b2['policy I32'][2] / b2['policy I32'][3]:.2f}x of the joined array, Nussinov at
{b2['nussinov'][2] / b2['nussinov'][3]:.2f}x. The cause is not identified; Policy F16 split runs {b2['policy F16'][3] / b1['policy F16'][3]:.1f}x slower with 2 contexts per array than with 1,
large enough that a design or harness problem has not been ruled out. On the joined array a second context changes these runs
by {min(jn.values()):.2f}x to {max(jn.values()):.2f}x (BSW {jn['bsw']:.2f}x). That disagrees with `evaluation_report.md` Table 6.1 (+1% to +10% at the same
latency), which paired a task with a copy of itself sharing one program image; here the 8 tasks are all different, each
loading its own image, on a later version of the design. The difference was not isolated. One context per array is the
configuration evaluated in section 2.

## 6. Not measured
- Clock and area of this configuration.
- POA with 16 or more independent tasks.
- A host that keeps the task queue full instead of submitting groups of 8.
- The cause of the 2-context slowdowns in section 5.
- Chain on more than the first 500 anchors of 20 reads (GenDP-MT's Chain takes about 500 cycles per anchor, too slow to
  simulate whole reads), and Chain at L2 latency 1.

## Reproducibility
GenDP-MT branch `rtl/batched`, commit `9d93b54` (the later `53feb34` changes only a figure in its documentation, `spec/batched.md`,
which is also the source of the 96 KB estimate); 8 x 8 built with `-DGMT_N_SLICE=8`. L2 latency 200 unless stated.
Script `batched/gendp_workloads_batched.py` with the kernels of `baseline_on_mt/`. Table 1: RUN 0163, 0164 and 0166;
its 8 x 8 column: RUN 0167 and 0168; L2 latency 1: RUN 0169 and 0170; whole-run timing: RUN 0155 and 0156.
Chain: GenDP RUN 0176 (its golden output and simulator on the cut input, `chain/gendp_chain.sh`); GenDP-MT RUN 0177
(one array of 4, 16 and 64 PEs, `baseline_on_mt/chain_gendp_kernel.py`), RUN 0178 (4 x 16 and joined) and RUN 0179 (8 x 8).
Tables 6 and 7: RUN 0181 (Nussinov) and 0185 (Policy Evaluation), `batched/new_kernels_batched.py`; RUN 0184 is the per-task check behind the Table 7 note, and RUN 0183 a failed attempt at it. First-evaluated column, Table 3 rows 2-3 and Table 4 from RUN 0139, 0142 and 0144. Table 5: RUN 0152 and 0153 (1 and 2 contexts per array), the
design's `sw/eval_batched.py`, unchanged. Raw tables in `batched/`.
""")

open('batched_report.md', 'w').write('\n'.join(out) + '\n')
print('wrote batched_report.md')
