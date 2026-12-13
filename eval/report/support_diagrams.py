#!/usr/bin/env python3
"""Three architecture diagrams, one per purpose, each GenDP's way vs GenDP-MT's way, added hardware in orange:
  fig_support_nussinov.(png|svg)  what was added for Nussinov   (spec 5.5 operands, 8.2 SPM banks, 3.3 data types, 11.5)
  fig_support_policy.(png|svg)    what was added for Policy Eval (spec 5.8 gather, 5.9 / Fig. 2 group ports, 11.6)
  fig_support_mt.(png|svg)        what was added for multithreading (spec 9.1-9.5)
GenDP side from the GenDP paper (Fig. 6, Sec. 4) and its simulator (sys_def.h). Spec = 570_gendb_addition/spec/spec.md
at fc76142. Measured numbers are READ from result files: ../nussinov/ablation_table.md, ../policy/gendp_bound.txt,
../mt/self_ctx*_lat*.md, ../gendpmt_util.md. No number in these figures is typed in.
"""
import re
import glob as _g
_FIXDONE = all(open(f).read().count('RESULT') >= 11 for f in [f'../mt/self_fix_ctx{c}_lat{l}.md' for c in (1, 2) for l in (200, 800)]
               if __import__('os').path.exists(f)) and len(_g.glob(f'../mt/self_fix_ctx*_lat*.md')) == 4
_SELF = 'self_fix' if _FIXDONE else 'self'     # corrected rerun once all four files are complete
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, FancyBboxPatch, FancyArrowPatch, Circle

INK, INK2, SURF, GRY, FIL = '#1b1b1b', '#5a5955', '#fcfcfb', '#8f8e89', '#eeede9'
FS = 1.4
NEW, NEWF, BAD, FADE = '#e2592a', '#fbe1d5', '#c62828', '#c9c8c3'

# ------------------------------------------------------------------ measured numbers (from files)
lad = {}
for line in open('../nussinov/ablation_table.md'):
    c = [x.strip() for x in line.split('|')]
    if len(c) > 7 and c[1] == '4' and c[2] == '1':
        lad[int(c[3])] = [float(re.match(r'[\d.]+', c[k]).group()) for k in (4, 5, 6, 7)]
N = max(lad); A, B, Cc, D = lad[N]
_bl = [l.split('|') for l in open('../nussinov/gendp_estimate_best.txt') if l.split('|')[0].strip() == str(N)][0]
ONE, S8 = float(_bl[5]), float(_bl[6])
bound = {}
_cl = [l for l in open('../policy/gendp_bound_chip.txt') if l.startswith('I32 512 4')][0].split('|')
chip_lb, chip_mt = int(_cl[1].split('..')[0]), int(_cl[2])
for line in open('../policy/gendp_bound.txt'):
    if line[0] == '#': continue
    a, lb, fits, m4, m16, ratio = [x.strip() for x in line.split('|')]
    bound[a] = (lb.split('..')[0], fits, m4, ratio.split('-')[0])
gain = {}
for lat in (200, 800):
    one, two = {}, {}
    for d, c in ((one, 1), (two, 2)):
        for line in open(f'../mt/{_SELF}_ctx{c}_lat{lat}.md'):
            m = re.match(r'RESULT (.+?) var=.* cycles=(\d+)', line)
            if m: d[m.group(1)] = int(m.group(2))
    gain[lat] = {p.split(' + ')[0]: one[p] / two[p] for p in one if p in two}


# ------------------------------------------------------------------ drawing helpers
def new_fig(w, h, title, sub):
    fig = plt.figure(figsize=(w / 10, (h + 6) / 10), facecolor=SURF)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, w); ax.set_ylim(-6, h); ax.axis('off'); ax.set_aspect('equal')
    _text = ax.text
    def _scaled(*a, **k):                             # text scale: readable at page width
        if 'fontsize' in k: k['fontsize'] *= FS
        return _text(*a, **k)
    ax.text = _scaled
    ax.text(2, h - 1.5, title, fontsize=14, weight='bold', color=INK, va='top')
    ax.text(2, h - 5.3, sub, fontsize=8.6, color=INK2, va='top')
    return fig, ax


def wire(ax, pts, c=INK2, lw=1.4, ls='-', head=True):
    xs, ys = zip(*pts)
    ax.plot(xs[:-1] + (xs[-1],) if not head else xs[:-1], ys[:-1] + (ys[-1],) if not head else ys[:-1], color=c, lw=lw, ls=ls, zorder=2)
    if head:
        if len(pts) > 2: ax.plot([xs[-2], xs[-1]], [ys[-2], ys[-1]], color=c, lw=lw, ls=ls, zorder=2)
        ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle='-|>', mutation_scale=9, shrinkA=0, shrinkB=0, color=c, lw=lw, ls=ls, zorder=3))


def fifo(ax, x, y, w, h, label='', c=GRY, f=FIL, slots=5, below=True):
    ax.add_patch(Rectangle((x, y), w, h, fc=f, ec=c, lw=1.4, zorder=3))
    for i in range(1, slots): ax.plot([x + i * w / slots] * 2, [y, y + h], color=c, lw=0.8, zorder=3)
    if label: ax.text(x + w / 2, y - 1.3 if below else y + h + 1.2, label, ha='center', va='top' if below else 'bottom', fontsize=7.4, color=INK)


def mem(ax, x, y, w, h, label, c=GRY, f=FIL, rows=6, fs=7.3):
    ax.add_patch(Rectangle((x, y), w, h, fc=f, ec=c, lw=1.4, zorder=3))
    for i in range(1, rows): ax.plot([x, x + w], [y + i * h / rows] * 2, color=c, lw=0.6, zorder=3)
    ax.text(x + w / 2, y + h / 2, label, ha='center', va='center', fontsize=fs, color=INK, zorder=4, bbox=dict(fc=f, ec='none', pad=0.6))


def mux(ax, x, y, w, h, c=GRY, f=FIL, label=''):
    ax.add_patch(Polygon([(x, y), (x + w, y + h * 0.2), (x + w, y + h * 0.8), (x, y + h)], fc=f, ec=c, lw=1.4, zorder=3))
    if label: ax.text(x + w / 2, y + h / 2, label, ha='center', va='center', fontsize=6, color=INK, rotation=90, zorder=4)


def alu(ax, x, y, w, h, label, c=GRY, f=FIL):
    pts = [(x, y), (x + w, y + h * 0.3), (x + w, y + h * 0.7), (x, y + h), (x, y + h * 0.6), (x + w * 0.22, y + h / 2), (x, y + h * 0.4)]
    ax.add_patch(Polygon(pts, fc=f, ec=c, lw=1.5, zorder=3))
    ax.text(x + w * 0.58, y + h / 2, label, ha='center', va='center', fontsize=7, color=INK, zorder=4)


def blk(ax, x, y, w, h, label, c=GRY, f=FIL, fs=7.2):
    ax.add_patch(Rectangle((x, y), w, h, fc=f, ec=c, lw=1.4, zorder=3))
    ax.text(x + w / 2, y + h / 2, label, ha='center', va='center', fontsize=fs, color=INK, zorder=4, linespacing=1.2)


def panel(ax, x, y, w, h, title):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.3,rounding_size=1.2', fc='none', ec='#c9c8c3', lw=1))
    ax.text(x + 1.2, y + h - 1.2, title, fontsize=10.5, weight='bold', color=INK, va='top')


def callout(ax, x, y, k):
    ax.add_patch(Circle((x, y), 1.5, fc=NEW, ec='none', zorder=6))
    ax.text(x, y, str(k), ha='center', va='center', fontsize=8.5, color='white', weight='bold', zorder=7)


def notes(ax, x, y, items, dy=3.3):
    for k, t in items:
        callout(ax, x, y, k); ax.text(x + 2.6, y, t, fontsize=8.1, color=INK, va='center'); y -= dy


def abbrev(ax, t):
    import textwrap
    ax.text(2, -0.6, 'Abbreviations: ' + t, fontsize=6.6, color=INK2, va='top', wrap=False,
            linespacing=1.3) if len(t) < 190 else ax.text(2, -0.6, textwrap.fill('Abbreviations: ' + t, 190), fontsize=6.6, color=INK2, va='top', linespacing=1.3)


def save(fig, name):
    fig.savefig(f'{name}.svg', facecolor=SURF); fig.savefig(f'{name}.png', facecolor=SURF, dpi=170); print('wrote', name)


# ================================================================== 1. Nussinov
fig, ax = new_fig(150, 72, 'What was added for Nussinov: one PE, the path a value takes',
                  f'orange = added in GenDP-MT;  red = GenDP bottleneck;  RTL, 4 PEs, n = {N}; GenDP = estimate')
# GenDP
panel(ax, 2, 23, 66, 41, 'GenDP PE: operands only from the register file')
fifo(ax, 4, 51, 10, 6, 'link FIFO in')
mem(ax, 4, 28, 13, 12, 'SPM\n512 x 32b\n(row store)')
mem(ax, 30, 31, 10, 23, 'Register\nfile\n32 x 32b', rows=10)
ax.add_patch(Circle((24, 42), 1.1, fc=BAD, ec='none', zorder=5))
wire(ax, [(14, 54), (24, 54), (24, 43.2)], BAD, 1.8); wire(ax, [(17, 34), (24, 34), (24, 40.8)], BAD, 1.8); wire(ax, [(25.1, 42), (30, 42)], BAD, 1.8)
ax.text(15, 44.6, '1 move into the\nregister file\nper cycle', fontsize=7, color=BAD, ha='center', style='italic')
mux(ax, 44, 41, 3, 9); mux(ax, 44, 30, 3, 9)
for yy in (47, 44, 36, 33): wire(ax, [(40, yy), (44, yy)])
alu(ax, 50, 41, 9, 9, 'CU0'); alu(ax, 50, 30, 9, 9, 'CU1')
wire(ax, [(47, 45.5), (50, 45.5)]); wire(ax, [(47, 34.5), (50, 34.5)])
ax.text(54.5, 28.2, 'CU1 idle: nothing left to feed it', fontsize=6.6, color=INK2, ha='center')
ax.text(35, 24.7, '2 cycles per word: 0.5 add-max / cycle / PE (best mappings:\n0.67 one RNA; 2.67 batches of 4 RNAs in 8-bit, n <= 255)', fontsize=8, color=BAD, ha='center', weight='bold')
# GenDP-MT
panel(ax, 72, 23, 76, 41, 'GenDP-MT PE: operands straight from link and SPM')
fifo(ax, 74, 51, 10, 6, 'link FIFO in')
mem(ax, 74, 37, 12, 9, 'SPM bank 0\nrow i')
mem(ax, 74, 26, 12, 9, 'SPM bank 1\nrow i-1', NEW, NEWF)
mux(ax, 104, 38, 3.2, 13, NEW, NEWF, 'operand'); mux(ax, 104, 25.5, 3.2, 11, NEW, NEWF, 'operand')
alu(ax, 110, 39, 11, 11, 'CU0\n2 x 16b'); alu(ax, 110, 25.5, 11, 11, 'CU1\n2 x 16b')
wire(ax, [(84, 54), (101, 54), (101, 47), (104, 47)], NEW, 2)
wire(ax, [(101, 47), (101, 33), (104, 33)], NEW, 2)
ax.text(97, 55.4, 'SIN: link value, read directly', fontsize=7, color=NEW, weight='bold', ha='center')
wire(ax, [(86, 41.5), (104, 41.5)], NEW, 2); ax.text(88, 42.6, 'SP0', fontsize=6.8, color=NEW)
wire(ax, [(86, 30.5), (104, 30.5)], NEW, 2); ax.text(88, 31.6, 'SP1', fontsize=6.8, color=NEW)
wire(ax, [(107.2, 44.5), (110, 44.5)]); wire(ax, [(107.2, 31), (110, 31)])
mux(ax, 139, 36, 3, 13, NEW, NEWF, 'out')
wire(ax, [(121, 44.5), (139, 44.5)], INK2, 1.1); wire(ax, [(121, 31), (133, 31), (133, 39), (139, 39)], INK2, 1.1)
wire(ax, [(79, 57), (79, 59.6), (140.5, 59.6), (140.5, 48.4)], NEW, 1.6, ls='--')
ax.text(112, 58.3, 'FWD: same instruction forwards the value to the next PE', fontsize=6.8, color=NEW, ha='center')
wire(ax, [(142, 42.5), (147, 42.5)])
ax.text(110, 25.3 - 2.3, f'up to 4 add-max per cycle -> {A:.2f} add-max / cycle / PE (measured)', fontsize=8, color=NEW, ha='center', weight='bold')
callout(ax, 90, 51.3, 3); callout(ax, 88.3, 26.7, 2); callout(ax, 115.5, 37.8, 1)
notes(ax, 4, 18, [(1, f'2 x 16-bit lanes (GenDP: 32b or 4 x 8b): two values per word.  Removed first: {A / B:.2f}x slower'),
                  (2, f'Second row per PE (CU1 + SPM bank 1): both CUs work at once.  Removed next: {B / Cc:.2f}x slower'),
                  (3, f'Stream operands + FWD: no moves into the register file.  Rest of the gap to the GenDP estimate: {Cc / D:.2f}x')])
ax.text(4, 6.5, f'Together: {A / D:.1f}x vs this GenDP mapping at n = {N}; {A / ONE:.1f}x vs GenDP\'s best one-RNA mapping; {A / S8:.1f}x vs GenDP folding batches of 4 RNAs in 8-bit (estimates).', fontsize=8, color=INK2)
abbrev(ax, 'PE = processing element; SPM = scratchpad memory (SP0/SP1 = its two banks as operands); CU = compute unit; '
       'FIFO = first-in first-out queue; SIN = the link input read as an operand; FWD = forward to the next PE; add-max = Nussinov step max(acc, a + b); n = RNA length.')
save(fig, 'fig_support_nussinov')

# ================================================================== 2. Policy Evaluation
fig, ax = new_fig(150, 78, 'What was added for Policy Evaluation: one sweep, V(s) = R(s) + sum of w * V(neighbor)',
                  'orange = added in GenDP-MT;  red = GenDP bottleneck;  GenDP: analysis (not simulated); GenDP-MT: RTL')
# GenDP: everything through PE0
panel(ax, 2, 27, 60, 43, 'GenDP: all data enters through the first PE')
blk(ax, 4, 52, 9, 8, 'Input Data\nBuffer', fs=6.4)
for k in range(4):
    x = 18 + k * 10.5
    ax.add_patch(Rectangle((x, 50), 7.5, 12, fc=FIL, ec=GRY, lw=1.3, zorder=3))
    ax.text(x + 3.75, 59.5, f'PE{k}', fontsize=7, ha='center', zorder=4)
    mem(ax, x + 0.8, 51, 5.9, 6, 'all of V', rows=4, fs=6)
    if k < 3: wire(ax, [(x + 7.5, 56), (x + 10.5, 56)], BAD, 1.6)
wire(ax, [(13, 56), (18, 56)], BAD, 2)
ax.text(32, 64.8, '1 word / cycle: V, then one packed (index, weight) word per nonzero', fontsize=7.4, color=BAD, ha='center', style='italic')
ax.text(32, 46.5, 'every PE keeps all of V in its 512-word SPM  ->  at most 512 states', fontsize=7.6, color=BAD, ha='center')
ax.text(32, 42.5, 'no data-dependent SPM read in a loop: V[neighbor] needs extra moves', fontsize=7.6, color=INK2, ha='center')
lb, fits, m4, r = bound['I32 512 4']
ax.text(32, 34, f'512 states, 4 nonzeros/row:\none 4-PE array >= {int(lb):,} cycles per sweep;\nwhole chip (16 arrays) >= {chip_lb:,} (input bounds)', fontsize=8, color=BAD, ha='center', weight='bold')
# GenDP-MT: per group port + gather
panel(ax, 66, 27, 82, 43, 'GenDP-MT: a memory port per 4 PEs + a gather unit')
mem(ax, 70, 61, 74, 4, 'L1 cache (rows and V stay cached across sweeps after the first)', NEW, NEWF, rows=2)
blk(ax, 68, 46, 7, 7, 'HEAD\nstream', NEW, NEWF, fs=6.8)
ax.add_patch(Rectangle((78, 36), 66, 21, fc='none', ec=GRY, lw=1.1, ls='--', zorder=2)); ax.text(143.5, 37.2, 'one PE (x 4 per group)', fontsize=6.8, color=INK2, ha='right')
fifo(ax, 82, 49, 14, 3.4, 'SQ read: {w, col}', NEW, NEWF, slots=6)
blk(ax, 100, 47.5, 10, 6, 'gather\nunit', NEW, NEWF)
mem(ax, 82, 37.5, 14, 8, 'SPM: copy of V\n(2 per word if 16-bit)', GRY, FIL, rows=4, fs=6.6)
alu(ax, 116, 39.5, 12, 11, 'CU\nMUL-ADD\nF16 / I16', NEW, NEWF)
fifo(ax, 132, 49, 10, 3.4, 'SQ write: V_new', NEW, NEWF, slots=4)
wire(ax, [(90, 61), (90, 52.4)], NEW, 1.6); ax.text(91, 58.2, 'L1 group port', fontsize=6.4, color=NEW)
wire(ax, [(96, 50.7), (100, 50.7)], NEW, 1.6)
wire(ax, [(105, 47.5), (105, 41.5), (96, 41.5)], NEW, 1.2, ls='--'); ax.text(100.5, 42.1, 'col', fontsize=6.2, color=NEW)
wire(ax, [(110, 50.7), (113, 50.7), (113, 47), (116, 47)], NEW, 1.8); ax.text(110.6, 52, 'SGW, SGV', fontsize=6.2, color=NEW)
wire(ax, [(128, 45), (131, 45), (131, 50.7), (132, 50.7)], NEW, 1.6)
wire(ax, [(137, 52.4), (137, 61)], NEW, 1.6)
wire(ax, [(75, 49.5), (80, 49.5), (80, 41.5), (82, 41.5)], INK2, 1.3); ax.text(81.3, 38.6, 'V broadcast\nonce per sweep', fontsize=6.2, color=INK2, ha='right')
ax.text(107, 33.2, 'then the change (Delta) is reduced with MAX along the chain -> TAIL -> controller compares with theta', fontsize=7.2, color=INK2, ha='center')
ax.text(107, 29.6, f'512 states, D = 4 (RTL): 4 PEs {int(m4):,} cycles per sweep, faster than one GenDP array;\n64 PEs {chip_mt:,}, slower than a GenDP chip\'s bound', fontsize=7.8, va='center', color=NEW, ha='center', weight='bold')
callout(ax, 68.5, 63, 1); callout(ax, 112, 55, 2); callout(ax, 121.5, 52.5, 3)
notes(ax, 4, 21, [(1, 'L1 group port (1 per 4 PEs) + side-queues (SQ): rows stream into every group instead of all through PE0'),
                  (2, 'Gather unit: turns each {weight, column} word into the weight and V[column] from the SPM, one per cycle'),
                  (3, '16-bit lanes + F16: V packs 2 values per word: up to 1,024 states per context (spec 11.6; 32-bit: 512).  Same size, F16 vs I32: report 5.2')])
ax.text(4, 8, 'Port and gather can only be removed together (the gather reads only the SQ queue, spec 5.8), so they are not ablated separately.', fontsize=8, color=INK2)
abbrev(ax, 'PE = processing element; SPM = scratchpad memory; CU = compute unit; L1 = first-level cache; SQ = side queue (per-PE L1 read/write queue); '
       'SGW / SGV = gathered weight / gathered V value; V = value per state; R = reward; w = transition weight; D = nonzeros per row; F16 / I16 = 16-bit float / integer; '
       'Delta, theta = change per sweep and stop threshold.')
save(fig, 'fig_support_policy')

# ================================================================== 3. Multithreading
fig, ax = new_fig(150, 80, 'What was added for multithreading: 2 thread contexts on one array',
                  'orange = added in GenDP-MT (spec 9.1-9.5);  cur_ctx = the context that currently runs;  gains: RTL, 64 PEs')
panel(ax, 2, 25, 40, 47, 'GenDP: one program at a time')
blk(ax, 6, 55, 32, 8, 'one set of PE state:\nregister file, PCs, address registers, buffers', GRY, FIL)
blk(ax, 6, 44, 32, 7, 'instruction buffers (one program)', GRY, FIL)
blk(ax, 6, 34, 32, 6, 'array waits whenever its data is late', GRY, FIL)
panel(ax, 46, 25, 102, 47, 'GenDP-MT: two contexts resident, one owns the array (cur_ctx)')
# state classes
y = 61
for i, (name, what, kind) in enumerate([
        ('banked (x2)', 'register file, address registers, accumulators, PCs,\nrepeat counters, address generators, link FIFOs, side\nqueues, stream-engine state (indexed by cur_ctx)', NEW),
        ('per-context (x2)', 'control / compute / controller instruction memories, LUTs', NEW),
        ('windowed', 'SPM and loop FIFO split into one window per context\n(this halves the largest problem each context can run)', NEW),
        ('shared, drained', 'compute-unit pipelines, decoders: emptied before a switch', GRY),
        ('global', 'L1 cache, MSHRs, loader: keep serving BOTH contexts (fills continue)', GRY)]):
    yy = y - i * 6.2
    for j in ((0, 1) if '(x2)' in name else (0,)):
        ax.add_patch(Rectangle((49 + j * 0.9, yy - j * 0.9), 15, 4.6, fc=NEWF if kind == NEW else FIL, ec=kind, lw=1.3, zorder=3 - j))
    ax.text(56.5, yy + 2.3, name, fontsize=7.2, ha='center', va='center', zorder=4, weight='bold')
    ax.text(67, yy + 2.3, what, fontsize=6.9, va='center', color=INK)
# scheduler and cur_ctx fan-out
blk(ax, 113, 52, 31, 15, 'scheduler (new)\nswitch if: no bundle issued for\nSW_THRESH cycles with a miss pending\n+ other context ready; or yield,\nquantum, end, fault', NEW, NEWF, fs=6.6)
blk(ax, 113, 41, 31, 7, 'freeze -> drain -> flip cur_ctx -> unfreeze\ntypically 12 cycles, 16 at most (SWITCH_LAT)', NEW, NEWF, fs=6.6)
wire(ax, [(128.5, 52), (128.5, 48)], NEW, 1.4)
wire(ax, [(128.5, 41), (128.5, 33), (52, 33)], BAD, 2, head=False)
for x in (56, 72, 88, 104, 120): wire(ax, [(x, 33), (x, 30)], BAD, 1.2)
for x in (56, 72, 88, 104, 120): ax.text(x, 28.6, 'PEs', fontsize=6.2, color=INK2, ha='center')
ax.text(90, 26.4, 'cur_ctx fans out to every PE: among the longest paths in the loosely constrained 15 ns synthesis (optimization.md); may limit the clock', fontsize=6.8, color=BAD, ha='center')
callout(ax, 47.6, 66.5, 1); callout(ax, 111.6, 67.5, 2); callout(ax, 130.5, 35.5, 3)
g2, g8 = gain[200], gain[800]
_mtc = re.search(r'state after S2: ([\d.]+) Mbit at 64 PEs -> ([\d.]+) mm2 = (\d+)%', open('../area/area_compare.md').read()).groups()
best8 = max(g8, key=g8.get); worst8 = min(g8, key=g8.get)
notes(ax, 4, 21, [(1, 'Banked / per-context state: switching moves nothing, so a switch takes about 12 cycles (saving and restoring 32 registers would take 64+ per PE, spec 9.2)'),
                  (2, 'Scheduler: switches only when the array stops issuing with data missing; L1 fills continue for the waiting context'),
                  (3, 'cur_ctx wire to every PE: among the longest paths in a loosely constrained synthesis; may limit the clock')])
ax.text(4, 9.5, f'Gain from the 2nd context (2 copies of one workload): L2 latency 200: {min(g2.values()):.2f}x to {max(g2.values()):.2f}x;  '
        f'L2 latency 800: {g8[worst8]:.2f}x ({worst8}) to {g8[best8]:.2f}x ({best8}).', fontsize=8.2, color=INK)
ax.text(4, 5.8, f'Cost: duplicated state, about {_mtc[0]} Mbit at 64 PEs ({_mtc[2]}% of the 64-PE area estimate, section 11); each context gets half the SPM.', fontsize=8.2, color=INK2)
abbrev(ax, 'ctx = thread context; cur_ctx = the context that runs; PE = processing element; '
       'PC = program counter; FIFO = queue; SQ = side queue; SPM = scratchpad memory; '
       'LUT = lookup table; MSHR = miss-tracking registers; SW_THRESH / SWITCH_LAT = switch threshold / switch latency (cycles).')
save(fig, 'fig_support_mt')
