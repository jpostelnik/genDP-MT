#!/usr/bin/env python3
"""Report/poster figures for the ablation + multithreading results. Every number is parsed from a raw result file:
  ../nussinov/ablation_table.md        Nussinov ladder A->D (RUN 0058/0060/0062 + GenDP estimate)
  ../policy/gendpmt_policy_format.md   Policy F16 vs I32 (RUN 0075)
  ../ablation/bsw_lanes.md             BSW I16 vs I32 (RUN 0083)
  ../mt/self_ctx{1,2}_lat{200,800}.md  multithreading per workload, each type paired with itself (RUN 0079-0082)
  ../gendpmt_util.md                   idle % per kernel, one context (RUN 0055)
Outputs: fig_*.png in this folder. usage: python3 make_figures.py
"""
import re, statistics, textwrap
import glob as _g
_FIXDONE = all(open(f).read().count('RESULT') >= 11 for f in [f'../mt/self_fix_ctx{c}_lat{l}.md' for c in (1, 2) for l in (200, 800)]
               if __import__('os').path.exists(f)) and len(_g.glob(f'../mt/self_fix_ctx*_lat*.md')) == 4
_SELF = 'self_fix' if _FIXDONE else 'self'     # corrected rerun once all four files are complete
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt

INK, INK2, GRID, SURF = '#0b0b0b', '#52514e', '#e4e3df', '#fcfcfb'
C = ['#2a78d6', '#eb6834', '#1baf7a', '#8e5bd6', '#c9a227']


def style(ax, title, ylabel):
    ax.set_facecolor(SURF); ax.set_title(title, loc='left', color=INK, fontsize=11, pad=10)
    ax.set_ylabel(ylabel, color=INK2); ax.grid(axis='y', color=GRID, lw=0.8); ax.set_axisbelow(True)
    for s in ('top', 'right'): ax.spines[s].set_visible(False)
    for s in ('left', 'bottom'): ax.spines[s].set_color('#b9b8b2')
    ax.tick_params(colors=INK2, labelsize=9)


def label_bars(ax, bars, fmt='{:.2f}'):
    for b in bars:
        h = b.get_height()
        if h: ax.text(b.get_x() + b.get_width() / 2, h, fmt.format(h), ha='center', va='bottom', fontsize=8, color=INK)


def rows(path):
    for line in open(path):
        c = [x.strip() for x in line.split('|')]
        if len(c) > 3 and c[1] and c[1][0].isdigit(): yield c


PAGE_W = 6.5                                       # inches: rendered at page width, so text keeps its point size


def save(fig, name, note):
    w, h = fig.get_size_inches(); fig.set_size_inches(PAGE_W, h * PAGE_W / w + 0.25 * note.count('\n'))
    note = '\n'.join(textwrap.fill(par, 105) for par in note.split('\n'))
    nl = note.count('\n') + 1; fh = fig.get_size_inches()[1]
    fig.text(0.01, 0.01, note, fontsize=7.5, color=INK2, va='bottom')
    fig.tight_layout(rect=(0, (0.08 + 0.13 * nl) / fh, 1, 1)); fig.savefig(name, facecolor=SURF, dpi=200); print('wrote', name)


# ---- 1. Nussinov ablation ladder, 4 PEs, ideal memory
lad = {}
for c in rows('../nussinov/ablation_table.md'):
    if c[1] == '4' and c[2] == '1':
        lad[int(c[3])] = [float(re.match(r'[\d.]+', c[k]).group()) for k in (4, 5, 6, 7)]
fig, ax = plt.subplots(figsize=(7.2, 4.2), facecolor=SURF)
ns = sorted(lad); w = 0.2
names = ['A  GenDP-MT default (16-bit, 2 rows/PE)', 'B  32-bit, 2 rows/PE', 'C  GenDP-MT, 1 row/PE, 32-bit', 'D  GenDP, 1 row/PE, 32-bit (estimate)']
order = [3, 2, 1, 0]                               # small to big: GenDP -> each GenDP-MT feature added -> GenDP-MT default
labels = {3: names[3], 2: 'C  + stream operands and GenDP-MT\'s other changes (1 row/PE, 32-bit)', 1: 'B  + 2 rows per PE (CU1 / SPM bank 1)', 0: 'A  + 16-bit lanes = GenDP-MT default'}
for pos, k in enumerate(order):
    b = ax.bar([i + (pos - 1.5) * w for i in range(len(ns))], [lad[n][k] for n in ns], w, color=C[k], label=labels[k])
    label_bars(ax, b)
ax.set_xticks(range(len(ns))); ax.set_xticklabels([f'n = {n}' for n in ns])
style(ax, 'Nussinov: features added cumulatively, GenDP to GenDP-MT (4 PEs)', 'add-max operations / cycle / PE')
ax.legend(fontsize=8.5, frameon=False, loc='upper left')
save(fig, 'fig_ablation_nussinov.png', 'A-C: GenDP-MT RTL (Verilator, commit fc76142), L2 latency 1; tables checked against the reference (RUN 0059, 0109, 0110). '
     'D: GenDP estimate from 2 cycles/value measured on GenDP\'s simulator. C is a new kernel variant (eval/nussinov/nussinov_1row.py).')

# ---- 2. 16-bit lanes across workloads
pol = {}
for c in rows('../policy/gendpmt_policy_format.md'):
    pol[(int(c[1]), int(c[2]), int(c[3]), int(c[4]), c[5])] = float(c[6])
bsw = {}
for c in rows('../ablation/bsw_lanes.md'):
    bsw[(int(c[1]), int(c[2]), c[3])] = float(c[7])
def _f(x): return float(re.match(r'\s*([\d.]+)', x).group(1))
abl = {(int(c[1]), int(c[2]), int(c[3])): (_f(c[4]), _f(c[5])) for c in rows('../nussinov/ablation_table.md')}
groups = [('Nussinov, n = 254', [(f'{P} PEs', abl[(P, 1, 254)][0] / abl[(P, 1, 254)][1]) for P in (4, 16, 64) if (P, 1, 254) in abl]),
          ('Policy Evaluation, 16 PEs', [(f'S={S}\nD={D}', pol[(16, 1, S, D, 'I32')] / pol[(16, 1, S, D, 'F16')]) for S in (256, 512) for D in (4, 8)]),
          ('BSW', [(f'{P} PEs', bsw[(P, 1, 'I16')] / bsw[(P, 1, 'I32')]) for P in (4, 16, 64)])]
fig, ax = plt.subplots(figsize=(6.5, 4.2), facecolor=SURF)
ylab, y = [], 0
for g, (gname, items) in enumerate(groups):
    for lbl, v in items:
        ax.plot([1, v], [y, y], color=C[g], lw=1.2, zorder=2)                  # stem from "no change" (1x) to the value
        ax.scatter([v], [y], s=55, color=C[g], zorder=3, label=gname if lbl == items[0][0] else None)
        ax.text(v * 1.015, y, f'{v:.2f}x', va='center', fontsize=8, color=INK)
        ylab.append(f'{gname.split(",")[0]}: {lbl.replace(chr(10), ", ")}'); y -= 1
    y -= 0.6
ax.set_xscale('log'); ax.set_xlim(0.95, 2.3)
ax.set_xticks([1, 1.25, 1.5, 1.75, 2]); ax.set_xticklabels(['1x (no change)', '1.25x', '1.5x', '1.75x', '2x'])
ax.minorticks_off()
ax.axvline(1, color=INK2, lw=1)

ys = []
y = 0
for g, (gname, items) in enumerate(groups):
    for _ in items: ys.append(y); y -= 1
    y -= 0.6
ax.set_yticks(ys); ax.set_yticklabels(ylab, fontsize=8)
style(ax, 'Speedup from 16-bit lanes (vs 32-bit, same work)', '')
ax.grid(axis='y', visible=False); ax.grid(axis='x', color=GRID, lw=0.8)
ax.set_xlabel('speedup (log scale: equal distances = equal factors)', color=INK2)
save(fig, 'fig_ablation_lanes.png', 'GenDP-MT RTL, ideal memory (L2 latency 1); every result exact. Policy: 16 PEs, S = states, D = nonzeros per row. '
     'Data: Table 5.2.')
# ---- 3. Multithreading per workload (each type paired with itself), 2 contexts vs 1
def mix(path):
    d = {}
    for line in open(path):
        m = re.match(r'RESULT (.+?) var=.* cycles=(\d+)', line)
        if m: d[m.group(1)] = int(m.group(2))
    return d
fig, ax = plt.subplots(figsize=(6.5, 5.4), facecolor=SURF)
res = {}
for k, lat in enumerate((200, 800)):
    one, two = mix(f'../mt/{_SELF}_ctx1_lat{lat}.md'), mix(f'../mt/{_SELF}_ctx2_lat{lat}.md')   # corrected rerun (same image address)
    keys = [p for p in one if p in two]
    res[lat] = {p: one[p] / two[p] for p in keys}
keys = [p for p in res[200] if p in res[800]][::-1]       # horizontal bars, first workload on top
lab = [p.split(' + ')[0] for p in keys]
for k, lat in enumerate((200, 800)):
    b = ax.barh([i - (k - 0.5) * 0.4 for i in range(len(keys))], [100 * (res[lat][p] - 1) for p in keys], 0.4, color=C[k],
                label=f'L2 latency {lat} cycles')
    for bb in b:
        w_ = bb.get_width(); y_ = bb.get_y() + bb.get_height() / 2
        ax.text(w_ + (0.4 if w_ >= 0 else -0.4), y_, f'{w_:+.0f}%', va='center', ha='left' if w_ >= 0 else 'right', fontsize=8, color=INK)
ax.axvline(0, color=INK2, lw=1)
ax.set_yticks(range(len(keys))); ax.set_yticklabels(lab)
style(ax, 'Gain from a 2nd thread context, per workload', '')
ax.grid(axis='y', visible=False); ax.grid(axis='x', color=GRID, lw=0.8)
ax.set_xlabel('% faster with 2 contexts (below 0 = slower)', color=INK2); ax.set_xlim(-11, 40)
h_, l_ = ax.get_legend_handles_labels(); ax.legend(h_, l_, fontsize=8.5, frameon=False, loc='lower right')
save(fig, 'fig_mt_per_workload.png', 'GenDP-MT RTL, 64 PEs, each workload paired with a copy of itself (task sizes of the design\'s multi-program '
     'evaluation); gain = cycles on 1 context / cycles on 2. Every task matched its reference.')

# ---- 4. Idle % per kernel (room for a second thread), one context, 16 PEs
idle = {}
lat = None
for line in open('../gendpmt_util.md'):
    m = re.match(r'## N_PE = (\d+), L2 latency = (\d+)', line)
    if m: pe, lat = int(m.group(1)), int(m.group(2)); continue
    c = [x.strip() for x in line.split('|')]
    if len(c) > 5 and c[3].endswith('%') and lat:
        idle[(pe, lat, c[1])] = float(c[3][:-1])
ks = ['nussinov', 'policy F16', 'policy I32', 'bsw', 'pairhmm', 'chain', 'poa']
fig, ax = plt.subplots(figsize=(8.0, 3.8), facecolor=SURF)
for k, lat in enumerate((50, 200, 800)):
    b = ax.bar([i + (k - 1) * 0.27 for i in range(len(ks))], [idle[(64, lat, x)] for x in ks], 0.27, color=C[k], label=f'L2 latency {lat}')
    label_bars(ax, b, '{:.0f}')
ax.set_xticks(range(len(ks))); ax.set_xticklabels(ks)
style(ax, 'Idle cycles with one context, 64 PEs', '% of cycles idle')
ax.legend(fontsize=8.5, frameon=False)
save(fig, 'fig_idle.png', 'GenDP-MT RTL, 64 PEs. Idle = cycles in which neither the PEs nor the array controller issue (hardware stall counter) / all cycles, one task alone. Source: gendpmt_util.md (RUN 0055).')

# ---- 5. GenDP's own BSW data: cycles to finish the same pairs
bl = [l for l in open('../baseline_on_mt/bsw_gendp_kernel.md') if l.startswith('| GenDP')]
whole = open('../baseline_on_mt/bsw_gendp_kernel.md').read()
gchip = float(re.search(r'GenDP = 16 arrays in parallel -> ~(\d+) cycles', whole).group(1))
K = int(re.search(r'First (\d+) pairs', whole).group(1))
g4 = int([x.strip() for x in [l for l in bl if l.startswith('| GenDP (')][0].split('|')][5])
lab, val, col = ['GenDP\none 4-PE\narray', 'GenDP chip\n64 PEs\n(16 x 4)'], [g4, gchip], [C[1], C[1]]
for l in bl:
    c = [x.strip() for x in l.split('|')]
    if c[1].startswith('GenDP-MT'):
        lab.append(f'GenDP-MT\n{c[2]} PEs\n(one array)'); val.append(int(c[5])); col.append(C[0])
fig, ax = plt.subplots(figsize=(7.2, 3.8), facecolor=SURF)
b = ax.bar(lab, [v / 1e6 for v in val], 0.55, color=col); label_bars(ax, b, '{:.2f}M')
style(ax, f"GenDP's BSW data, {K} pairs: cycles (lower is better)", 'million cycles')
save(fig, 'fig_bsw_gendp_data.png', 'GenDP: its simulator. The chip bar assumes 16 arrays share the pairs evenly (one array / 16). GenDP-MT: RTL, a kernel computing GenDP\'s BSW '
     '(every score and gscore equal to GenDP\'s golden output), pairs one after another, L2 latency 200. Per cycle; clocks unknown.')

# ---- 6. Idle % (one context) vs measured 2-context gain, same 64-PE task sizes
name = {'nussinov': 'nussinov I16 + nussinov I16', 'policy F16': 'policy F16 + policy F16', 'policy I32': 'policy I32 + policy I32',
        'bsw': 'bsw I16 + bsw I16', 'pairhmm': 'pairhmm + pairhmm', 'chain': 'chain + chain', 'poa': 'poa + poa'}
OFF = {('poa', 200): (-4, -12), ('nussinov', 200): (-2, 9), ('pairhmm', 200): (4, -11), ('bsw', 200): (4, 4),
       ('chain', 200): (4, -12), ('pairhmm', 800): (-4, 5), ('policy F16', 200): (4, -11), ('policy I32', 200): (-4, 5)}
fig, ax = plt.subplots(figsize=(7.2, 4.4), facecolor=SURF)
with open('idle_vs_gain.csv', 'w') as f:
    f.write('kernel,L2_latency,idle_pct_one_context_64PE,gain_2ctx_self_pair_64PE\n')
    for k, lat in enumerate((200, 800)):
        xs, ys = [], []
        for kern, pair in name.items():
            if (64, lat, kern) in idle and pair in res[lat]:
                xs.append(idle[(64, lat, kern)]); ys.append(100 * (res[lat][pair] - 1))
                f.write(f'{kern},{lat},{idle[(64, lat, kern)]},{res[lat][pair]:.4f}\n')
                off = OFF.get((kern, lat), (4, 3)); kern = {'nussinov': 'nussinov I16', 'bsw': 'bsw I16'}.get(kern, kern)           # hand-placed only to stop labels overlapping
                ax.annotate(kern, (xs[-1], ys[-1]), fontsize=8, color=C[k], xytext=off, textcoords='offset points',
                            arrowprops=dict(arrowstyle='-', color=C[k], lw=0.6, shrinkA=0, shrinkB=3),
                            ha='right' if off[0] < 0 else 'left')
        ax.scatter(xs, ys, s=40, color=C[k], label=f'L2 latency {lat}', zorder=3, edgecolor=SURF)
ax.axhline(0, color=INK2, lw=1)
fx = [i * 0.5 for i in range(0, 71)]
ax.plot(fx, [100 * (1 / (1 - f / 100) - 1) for f in fx], color='#b9b8b2', lw=1, ls='--')
ax.text(16, 44, 'if the 2nd copy filled every\nfully idle cycle: 1/(1-idle) - 1', fontsize=8, color=INK2)
style(ax, 'Is multithreading worth it? Idle time vs gain', '% faster with 2 contexts')
ax.set_xlabel('% of cycles the array is idle with 1 context', color=INK2)
ax.legend(fontsize=8.5, frameon=False, loc='upper left')
save(fig, 'fig_idle_vs_gain.png', 'GenDP-MT RTL, 64 PEs. Idle: cycles in which neither the PEs nor the array controller issue, one task alone (RUN 0055). '
     'Gain: RUN 0135-0138 (two copies sharing one program image, on 2 contexts vs 1). Below the dashed curve: the second copy did not fill all idle time; below 0: it slowed things down.')

# ---- 7. Nussinov: GenDP (32-bit and 8-bit SIMD estimates) vs GenDP-MT (RTL, ideal memory), add-max per cycle per PE
est = {}
for line in open('../nussinov/gendp_estimate.txt'):
    if line.startswith('#') or not line.strip(): continue
    n_, P_, c_, cyc_, ops_ = line.split(); est[(int(n_), int(P_))] = float(ops_)
esm, one = {}, {}
for line in open('../nussinov/gendp_estimate_best.txt'):
    if line.startswith('#') or not line.strip(): continue
    c_ = [x.strip() for x in line.split('|')]
    one[(int(c_[0]), 4)] = float(c_[5])
    if c_[6] != '-': esm[(int(c_[0]), 4)] = float(c_[6])
mt = {}
for c in rows('../nussinov/gendpmt_rtl_sweep.md'):
    mt[(int(c[1]), int(c[2]), int(c[3]))] = float(c[7])
for c in rows('../nussinov/ablation_table.md'):
    mt.setdefault((int(c[3]), int(c[1]), int(c[2])), _f(c[4]))
fig, axs = plt.subplots(1, 2, figsize=(6.5, 3.6), facecolor=SURF, sharey=True)
for ax, P in zip(axs, (4, 16)):
    ns = [64, 128, 254]
    g = ax.bar([i - 0.27 for i in range(3)], [one[(n, 4)] for n in ns], 0.27, color=C[1], label='GenDP, one RNA (32-bit)')
    s8 = ax.bar([i for i in range(3)], [esm[(n, 4)] for n in ns], 0.27, color=C[4], label='GenDP, batch of 4 RNAs (8-bit)')
    m = ax.bar([i + 0.27 for i in range(3)], [mt[(n, P, 1)] for n in ns], 0.27, color=C[0], label='GenDP-MT (RTL)')
    for bars in (g, s8, m):
        for b_ in bars:
            if b_.get_height(): ax.text(b_.get_x() + b_.get_width() / 2, b_.get_height(), f'{b_.get_height():.2f}', ha='center', va='bottom', fontsize=6.8)
    ax.set_xticks(range(3)); ax.set_xticklabels([f'n = {n}' for n in ns])
    style(ax, f'{P} PEs', 'add-max / cycle / PE' if P == 4 else '')
    ax.set_ylim(0, 3.1)
axs[0].legend(fontsize=7.5, frameon=False, loc='upper left')
save(fig, 'fig_nussinov_vs_gendp.png', 'Higher is better. GenDP: estimates for its best measured mappings (Table 2.1b), as 4-PE arrays (16 PEs = four independent arrays). '
     'GenDP-MT: RTL, ideal memory, one RNA at a time. Ratios: Table 4.1.')
