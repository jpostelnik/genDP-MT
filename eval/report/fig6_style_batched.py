#!/usr/bin/env python3
"""The GenDP-MT row of fig6_style.py, redrawn for the batched design (spec/batched.md, merged in 4cc816d):
the PE array is N_SLICE = 4 slices of 16 PEs. The PE panel on the right is unchanged from fig6_style.py.
RTL lines at 4cc816d:
  gmt_pkg.sv:47-57          N_SLICE = 4, SL_PE = 16, NG_CTX = N_SLICE * N_CTX = 8
  gmt_pkg.sv:122-123        L1 requesters: N_BANK (16) group ports + 2 per slice (HS, TS) = 24
  gmt_csr.sv:98,205         MODE CSR at 0x02C, bit 0 SPLIT (reset 0 = joined)
  gmt_sched.sv:3-5          one switch engine per slice; joined: slices 1-3 idle and frozen
  gmt_top.sv:280-345        per slice: loop FIFO, HS/TS (gmt_hs_ts), AC (gmt_ac)
  gmt_pe_array.sv:131-163   joins: split ? slice s's HEAD : last PE of slice s-1; the last slice's tail is slice 0's tail
No numbers measured in this figure.
"""
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon, FancyArrowPatch

INK, INK2, SURF, GRY, FIL = '#1b1b1b', '#6a6964', '#ffffff', '#555555', '#ffffff'
BLUE, ORG, NEW, NEWF = '#3d6fb4', '#8a8984', '#d9480f', '#fde3d6'   # ORG: control lines (grey dashed)
W, H = 210, 73
fig = plt.figure(figsize=(W / 10, (H + 7) / 10), facecolor=SURF)
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(-7, H); ax.axis('off'); ax.set_aspect('equal')
FS = 1.35
_text = ax.text
def _scaled(*a, **k):
    if 'fontsize' in k: k['fontsize'] = max(k['fontsize'], 6.2) * FS
    return _text(*a, **k)
ax.text = _scaled


def box(x, y, w, h, t, src='', new=False, fs=7.2, tc=INK):
    ax.add_patch(Rectangle((x, y), w, h, fc=NEWF if new else FIL, ec=NEW if new else GRY, lw=1.6 if new else 1.0, zorder=3))
    lines = t.split('\n'); pt = fs * FS
    tw = max(len(l) for l in lines) * 0.58 * pt / 7.2; th = len(lines) * 1.25 * pt / 7.2
    fs *= max(0.9, min(1.3, 0.85 * w / tw, 0.85 * h / th))
    ax.text(x + w / 2, y + h / 2, t, ha='center', va='center', fontsize=fs, color=tc, zorder=4, linespacing=1.15)
    if src: ax.text(x + w / 2, y - 0.5, src, ha='center', va='top', fontsize=5.6, color=NEW if new else INK2, style='italic', zorder=4)


def arr(pts, c=BLUE, lw=1.1, ls='-', ms=8):
    for a, b in zip(pts[:-2], pts[1:-1]): ax.plot([a[0], b[0]], [a[1], b[1]], color=c, lw=lw, ls=ls, zorder=2)
    ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle='-|>', mutation_scale=ms, shrinkA=0, shrinkB=0, color=c, lw=lw, ls=ls, zorder=2))


def mux(x, y, h, new=False):
    ax.add_patch(Polygon([(x, y), (x + 1.6, y + 0.8), (x + 1.6, y + h - 0.8), (x, y + h)], fc=NEWF if new else FIL,
                         ec=NEW if new else GRY, lw=1.4 if new else 1, zorder=3))


def outline(x, y, w, h, t):
    ax.add_patch(Rectangle((x, y), w, h, fc='none', ec=INK, lw=1.1, zorder=1))
    ax.text(x + 1, y + h - 1, t, fontsize=9, weight='bold', va='top', color=INK)


def lab(x, y, t, ha='right', c=INK, fs=6.6):
    ax.text(x, y, t, ha=ha, va='center', fontsize=fs, color=c)


y0 = 8
ax.text(2, y0 + 62.3, 'GenDP-MT, batched', fontsize=11, weight='bold', color=NEW)
ax.text(31, y0 + 62.3, 'blue = data, grey dashed = control, orange = different from GenDP.  Italic: RTL file that implements the block.',
        fontsize=7, color=INK2)

# ---------------- PE array (left): 4 slices of 16 PEs
outline(1.5, y0 + 3, 87, 58, 'PE Array: 4 slices of 16 PEs; MODE splits or joins them')
# shared blocks
SY = y0 + 50.5
box(5.2, SY, 15, 5.5, 'Scheduler: one\nengine per slice', 'gmt_sched.sv', new=True, fs=6.6)
box(23, SY, 15, 5.5, 'MODE CSR 0x02C\nsets the J muxes', 'gmt_csr.sv', new=True, fs=6.6)
box(41, SY, 15, 5.5, 'task queue (8)\n+ loader', 'gmt_csr.sv, gmt_loader.sv', new=True, fs=6.6)
ax.text(58.5, SY + 2.75, 'per slice: its own AC, HEAD / TAIL\nstreams, loop FIFO (6144 words),\nfreeze tree; 2 contexts each',
        fontsize=6.2, color=NEW, va='center', linespacing=1.25)
box(81.3, SY, 5.5, 5.5, 'AXI\n-> L2', new=True, fs=6.4)
ax.text(84.05, SY + 5.9, 'gmt_axi_m.sv', ha='center', va='bottom', fontsize=5.6, color=NEW, style='italic')

# slices
CW, CG, GG = 2.1, 0.25, 1.8                       # PE cell width, gap inside a group, gap between groups
GW = 4 * CW + 3 * CG
C0 = 30.6                                         # first PE cell
L1X, L1W = 81.3, 5.5
ybs = [y0 + 40.5 - 9 * s for s in range(4)]       # slice s occupies [yb, yb + 7]
ax.plot([5.2, 2.9, 2.9], [SY + 2.75, SY + 2.75, ybs[3] + 3.5], color=ORG, lw=1.1, ls='--', zorder=2)   # scheduler -> every AC
for s, yb in enumerate(ybs):
    ax.add_patch(Rectangle((3.8, yb), 74.5, 7, fc='none', ec=NEW, lw=1.0, ls='-', zorder=1))
    yc = yb + 3.5
    box(5.2, yb + 1, 8, 5, f'AC {s}\nctx {2 * s}, {2 * s + 1}', new=True, fs=6.4)
    arr([(2.9, yc), (5.2, yc)], ORG, ls='--', ms=6)
    box(15.6, yb + 1, 6.6, 5, 'loop\nFIFO', new=True, fs=6.4)
    box(23.6, yb + 1, 3.4, 5, 'HS', new=True, fs=6.4)
    if s == 0:
        arr([(27, yc), (C0, yc)])
    else:                                          # first PE of slices 1-3: own HEAD (split) or previous slice (joined)
        mux(28.3, yb + 1, 5, new=True)
        arr([(27, yc), (28.3, yc)], ms=6)
        ax.plot([29.9, C0], [yc, yc], color=BLUE, lw=1.1, zorder=2)
    for g in range(4):
        gx = C0 + g * (GW + GG)
        for k in range(4):
            box(gx + k * (CW + CG), yb + 1, CW, 5, 'PE', fs=6.2)
        if g < 3: arr([(gx + GW, yc), (gx + GW + GG, yc)], ms=6)
    last = C0 + 4 * GW + 3 * GG
    box(74, yb + 1, 3.5, 5, 'TS', new=True, fs=6.4)
    arr([(last, yc), (74, yc)], ms=6)
    arr([(78.3, yc), (L1X, yc)], NEW, 1.5, ms=6); arr([(L1X, yc), (78.3, yc)], NEW, 1.5, ms=6)   # 6 L1 ports per slice
    if s < 3:                                      # join J: last PE of slice s -> first PE of slice s+1 (MODE.SPLIT = 0)
        jx, gy = last - CW / 2, yb - 1
        arr([(jx, yb + 1), (jx, gy), (29.1, gy), (29.1, ybs[s + 1] + 5.6)], NEW, 1.3, ls='--', ms=6)
        ax.text(51, gy, 'J', fontsize=6.2, color=NEW, weight='bold', ha='center', va='center', zorder=5,
                bbox=dict(fc=SURF, ec='none', pad=1.2))
# L1: one bar beside the slices
ax.add_patch(Rectangle((L1X, ybs[3]), L1W, ybs[0] + 7 - ybs[3], fc=NEWF, ec=NEW, lw=1.6, zorder=3))
ax.text(L1X + L1W / 2, (ybs[3] + ybs[0] + 7) / 2, 'L1 cache 256 KB -> L2 (AXI)\n24 ports: 6 per slice (4 groups, HS, TS)',
        rotation=90, ha='center', va='center', fontsize=6.4, color=INK, zorder=4, linespacing=1.2)
arr([(L1X + L1W / 2, ybs[0] + 7), (L1X + L1W / 2, SY)], NEW, 1.3, ms=6)
# file names, once, under the bottom slice
for x, t in ((9.2, 'gmt_ac.sv'), (18.9, 'gmt_loop_fifo.sv'), (C0 + (4 * GW + 3 * GG) / 2, 'gmt_pe_array.sv: 4 groups of 4 PEs'),
             (75.75, 'gmt_hs_ts.sv'), (L1X + L1W / 2, 'gmt_l1.sv')):
    ax.text(x, ybs[3] - 0.5, t, ha='center', va='top', fontsize=5.6, color=NEW, style='italic')
ax.text(45, y0 + 7.4, 'MODE = 1 (split): 4 independent arrays, each runs its own task.  MODE = 0 (joined, reset): the J links\n'
        'chain the slices into ONE 64-PE array run by slice 0, as in the first-evaluated design; slice 3\'s tail feeds slice 0\'s TS.',
        ha='center', va='center', fontsize=6.6, color=NEW, linespacing=1.35)

# ---------------- one PE (right): unchanged from fig6_style.py (GenDP-MT row)
X = 100
outline(X, y0 + 3, 96, 58, 'PE')
lab(X - 1, y0 + 55, 'link in\n(PE i-1)')
lab(X - 1, y0 + 47, 'Control\nInstruction'); lab(X - 1, y0 + 40, 'Set PC')
lab(X - 1, y0 + 30, 'L1 group port\n(new)', c=NEW)
lab(X - 1, y0 + 8, 'Compute\nInstruction')
box(X + 4, y0 + 38, 3.5, 4, 'PC', fs=6)
box(X + 10, y0 + 39, 10, 10, 'Control\nInstr.\nBuffer', 'gmt_ctrl_core.sv', new=True, fs=6.5)
box(X + 22, y0 + 44, 9, 5, 'Control\nDecoder', fs=6.2)
box(X + 4, y0 + 16, 3.5, 4, 'PC', fs=6)
box(X + 10, y0 + 5, 10, 11, 'Compute\nInstr.\nBuffer', 'gmt_comp_ctrl.sv', new=True, fs=6.5)
box(X + 22, y0 + 17, 9, 5, 'Compute\nDecoder', fs=6.2)
arr([(X - 0.5, y0 + 47), (X + 10, y0 + 47)], ORG, ls='--'); arr([(X - 0.5, y0 + 40), (X + 4, y0 + 40)], ORG, ls='--')
arr([(X - 0.5, y0 + 9), (X + 10, y0 + 9)], ORG, ls='--')
arr([(X + 20, y0 + 46.5), (X + 22, y0 + 46.5)], ORG, ls='--'); arr([(X + 20, y0 + 14), (X + 26.5, y0 + 14), (X + 26.5, y0 + 17)], ORG, ls='--')
box(X + 30, y0 + 53, 16.5, 4, 'SPM bank 0', fs=6.6)
box(X + 47.5, y0 + 53, 16.5, 4, 'SPM bank 1 (new)', new=True, fs=6.6)
ax.text(X + 47, y0 + 57.6, 'gmt_spm.sv: 2 x 512 x 32b, one window per context', ha='center', va='bottom', fontsize=5.6, color=NEW, style='italic')
box(X + 34, y0 + 14, 10, 30, 'Register\nfile\n32 x 32b\n\nx2 contexts', 'gmt_rf.sv', new=True, fs=6.6)
box(X + 1, y0 + 52, 9, 6, 'link FIFO\nx2 contexts', '', new=True, fs=6)
ax.text(X + 5.5, y0 + 51.6, 'gmt_link_fifo.sv', ha='center', va='top', fontsize=5.6, color=NEW, style='italic')
arr([(X + 10, y0 + 55), (X + 30, y0 + 55)])
arr([(X + 36, y0 + 53), (X + 36, y0 + 44)], BLUE)
arr([(X + 42, y0 + 44), (X + 42, y0 + 53)], BLUE)
arr([(X + 31, y0 + 46.5), (X + 32, y0 + 46.5), (X + 32, y0 + 41.5), (X + 34, y0 + 41.5)], ORG, ls='--')
arr([(X + 31, y0 + 19.5), (X + 34, y0 + 19.5)], ORG, ls='--')
MX = X + 56.5
ax.add_patch(Rectangle((X + 55.3, y0 + 9), 27.2, 37, fc='none', ec=GRY, lw=1, zorder=1))
ax.text(X + 69, y0 + 10.2, 'Compute Unit Array', ha='center', fontsize=6.6)
for k, yy in enumerate((y0 + 32, y0 + 16)):
    box(X + 61, yy, 16, 9, f'CU{k}\n32b or 2 x 16b\n(I16, F16)', 'gmt_cu.sv', new=True, fs=5.9)
    mux(MX, yy, 9, new=True)
    arr([(MX + 1.6, yy + 4.5), (X + 61, yy + 4.5)])
    arr([(X + 44, yy + 6), (MX, yy + 6)])
    arr([(X + 77, yy + 4.5), (X + 80, yy + 4.5), (X + 80, y0 + 11.3), (X + 39, y0 + 11.3), (X + 39, y0 + 14)], BLUE, 0.9)
ax.text(X + 47, y0 + 11.9, 'results -> register file', fontsize=5.6, color=BLUE, va='bottom')
OM = X + 88
mux(OM, y0 + 26, 10)
arr([(X + 44, y0 + 42), (X + 46, y0 + 42), (X + 46, y0 + 48), (X + 83.5, y0 + 48), (X + 83.5, y0 + 33), (OM, y0 + 33)], BLUE, 0.9)
arr([(X + 64, y0 + 55), (X + 85.5, y0 + 55), (X + 85.5, y0 + 29), (OM, y0 + 29)], BLUE, 0.9)
arr([(OM + 1.6, y0 + 31), (X + 98, y0 + 31)]); lab(X + 99, y0 + 31, 'link out\n(PE i+1)', 'left')
arr([(X + 10, y0 + 54), (X + 25, y0 + 54), (X + 25, y0 + 50.3), (X + 48.5, y0 + 50.3), (X + 48.5, y0 + 40), (MX, y0 + 40)], NEW, 1.5)
arr([(X + 48.5, y0 + 40), (X + 48.5, y0 + 24), (MX, y0 + 24)], NEW, 1.5)
ax.add_patch(plt.Circle((X + 48.5, y0 + 40), 0.35, color=NEW, zorder=4))
ax.text(X + 28, y0 + 50.9, 'SIN', fontsize=6, color=NEW, weight='bold')
arr([(X + 45, y0 + 53), (X + 45, y0 + 51.5), (X + 50.5, y0 + 51.5), (X + 50.5, y0 + 34.5), (MX, y0 + 34.5)], NEW, 1.3)
arr([(X + 52.2, y0 + 53), (X + 52.2, y0 + 19.6), (MX, y0 + 19.6)], NEW, 1.3)
ax.text(X + 53, y0 + 35.1, 'SP0', fontsize=5.6, color=NEW, va='bottom'); ax.text(X + 53, y0 + 20.2, 'SP1', fontsize=5.6, color=NEW, va='bottom')
box(X + 31, y0 + 5.5, 11, 4.6, 'SQ x2 contexts\n(gmt_sq.sv)', new=True, fs=5.8)
box(X + 44, y0 + 5.5, 9, 4.6, 'gather\nunit\n(gmt_gather.sv)', new=True, fs=5.4)
arr([(X - 0.5, y0 + 30), (X + 3, y0 + 30), (X + 3, y0 + 3.6), (X + 36.5, y0 + 3.6), (X + 36.5, y0 + 5.5)], NEW, 1.2)
arr([(X + 42, y0 + 7.8), (X + 44, y0 + 7.8)], NEW, 1.3)
arr([(X + 53, y0 + 7.8), (X + 54, y0 + 7.8), (X + 54, y0 + 17.3), (MX, y0 + 17.3)], NEW, 1.3)
ax.text(X + 54.6, y0 + 7.8, 'SQ, SGW, SGV', fontsize=5.4, color=NEW, va='center')
ax.text(X + 48, y0 - 2.3, 'operand select (gmt_comp_ctrl.sv): address < 32 reads the register file as in GenDP; 32+ reads SIN (link),\n'
        'SP0/SP1 (SPM), SQ / SGW / SGV (side queue, gather unit), ACC0/1.  A move can also forward the link word to link out (FWD).',
        ha='center', va='top', fontsize=6.4, color=NEW)

ax.text(2, -1.2, 'Abbreviations: PE = processing element; AC = array controller; HS / TS = HEAD / TAIL stream engines (array input / output); '
        'J = join link; CSR = control register; SPM = scratchpad memory; CU = compute unit;\nPC = program counter; FIFO = first-in first-out queue; '
        'ctx = thread context; L1 / L2 = cache levels; AXI = memory bus; SQ = side queue (per-PE L1 read/write queue); SIN = link input, '
        'SP0 / SP1 = SPM bank 0 / 1,\nSGW / SGV = gathered weight / value, ACC = accumulator; FWD = forward to the next PE; '
        'I16 / F16 = 16-bit integer / float.', fontsize=6.6, color=INK2, va='top', linespacing=1.4)
fig.savefig('fig6_style_batched.png', facecolor=SURF, dpi=170); fig.savefig('fig6_style_batched.svg', facecolor=SURF)
print('wrote fig6_style_batched.png/.svg')
