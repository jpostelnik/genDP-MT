#!/usr/bin/env python3
"""GenDP paper Figure 6 redrawn, then the same figure for GenDP-MT with the SAME block positions, so the
differences are the orange blocks. Every block is labelled with where it is implemented:
  GenDP:    simulator files in GenDP/gendp/ (pe.cpp, regfile.cpp, compute_unit_32.cpp, FIFO.cpp, data_buffer.cpp,
            pe_array.cpp, comp_decoder.cpp) and sys_def.h (PE_NUM 64, FIFO_GROUP_SIZE 4, SPM_ADDR_NUM 512).
  GenDP-MT: RTL files in 570_gendb_addition/rtl/ at fc76142. Key lines:
            gmt_pe.sv:68-150      PE instances (link FIFO, SQ, RF, SPM, LUT, CU0, CU1, compute + control engines)
            gmt_rf.sv:8-19        RF: 12 compute read ports, 2 compute write ports, +1R/1W control; [N_CTX] copies
            gmt_spm.sv:1-12,36    SPM: two single-port banks of SPM_BANK_WORDS (512) x 32b
            gmt_comp_ctrl.sv:470-494  operand select: address < 32 -> RF; else SIN, SP0, SP1, SQ, SGW, SGV, SLAST, ACC
            gmt_gather.sv         gather: SPM index from the SQ head entry {weight, col}; SGW, SGV
            gmt_link_fifo.sv:16   link FIFO: [N_CTX][LINK_DEPTH=20] words
            gmt_pe_array.sv:34-39,123  one L1 group port per 4 PEs, round robin
            gmt_top.sv            sched, loop_fifo, hs_ts (HEAD/TAIL), ac (array controller), l1, axi_m
No numbers in this figure.
"""
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon, FancyArrowPatch

INK, INK2, SURF, GRY, FIL = '#1b1b1b', '#6a6964', '#ffffff', '#555555', '#ffffff'
BLUE, ORG, NEW, NEWF = '#3d6fb4', '#8a8984', '#d9480f', '#fde3d6'   # ORG: control lines (grey dashed)
W, H = 182, 142
fig = plt.figure(figsize=(W / 10, (H + 7) / 10), facecolor=SURF)
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(-7, H); ax.axis('off'); ax.set_aspect('equal')
FS = 1.35                                          # text scale: readable at page width
_text = ax.text
def _scaled(*a, **k):
    if 'fontsize' in k: k['fontsize'] = max(k['fontsize'], 6.2) * FS     # no caption below 6.2 pt before scaling
    return _text(*a, **k)
ax.text = _scaled


def box(x, y, w, h, t, src='', new=False, fs=7.2, tc=INK):
    ax.add_patch(Rectangle((x, y), w, h, fc=NEWF if new else FIL, ec=NEW if new else GRY, lw=1.6 if new else 1.0, zorder=3))
    # block labels: 1.3x larger, shrunk only where that would not fit the block
    lines = t.split('\n'); pt = fs * FS                          # 1 data unit = 0.1 in = 7.2 pt
    tw = max(len(l) for l in lines) * 0.58 * pt / 7.2; th = len(lines) * 1.25 * pt / 7.2
    fs *= max(0.9, min(1.3, 0.85 * w / tw, 0.85 * h / th))     # one larger size everywhere, shrunk only where it would not fit
    ax.text(x + w / 2, y + h / 2, t, ha='center', va='center', fontsize=fs, color=tc, zorder=4, linespacing=1.15)
    if src: ax.text(x + w / 2, y - 0.5, src, ha='center', va='top', fontsize=5.6, color=NEW if new else INK2, style='italic', zorder=4)


def arr(pts, c=BLUE, lw=1.1, ls='-'):
    for a, b in zip(pts[:-2], pts[1:-1]): ax.plot([a[0], b[0]], [a[1], b[1]], color=c, lw=lw, ls=ls, zorder=2)
    ax.add_patch(FancyArrowPatch(pts[-2], pts[-1], arrowstyle='-|>', mutation_scale=8, shrinkA=0, shrinkB=0, color=c, lw=lw, ls=ls, zorder=2))


def mux(x, y, h, new=False):
    ax.add_patch(Polygon([(x, y), (x + 1.6, y + 0.8), (x + 1.6, y + h - 0.8), (x, y + h)], fc=NEWF if new else FIL,
                         ec=NEW if new else GRY, lw=1.4 if new else 1, zorder=3))


def outline(x, y, w, h, t):
    ax.add_patch(Rectangle((x, y), w, h, fc='none', ec=INK, lw=1.1, zorder=1))
    ax.text(x + 1, y + h - 1, t, fontsize=9, weight='bold', va='top', color=INK)


def lab(x, y, t, ha='right', c=INK, fs=6.6):
    ax.text(x, y, t, ha=ha, va='center', fontsize=fs, color=c)


ax.text(2, H - 1.5, 'GenDP Figure 6, and the same figure for GenDP-MT (same positions; orange = different from GenDP)',
        fontsize=12.5, weight='bold', va='top')
ax.text(2, H - 5.2, 'blue = data, grey dashed = control, orange = different from GenDP.  Italic: where each block is implemented (GenDP: simulator file; GenDP-MT: RTL file).', fontsize=8, color=INK2, va='top')


def row(y0, mt):
    t = 'GenDP-MT' if mt else 'GenDP (paper Fig. 6)'
    ax.text(2, y0 + 61, t, fontsize=11, weight='bold', color=NEW if mt else INK)
    # ---------------- PE array (left)
    outline(12, y0 + 18, 50, 40, 'PE Array' if not mt else 'PE Array: one chain of 64 PEs')
    if not mt:
        box(14, y0 + 40, 10, 6, 'Control\nInstr.\nBuffer', 'pe_array.cpp'); box(14, y0 + 32, 10, 5, 'Decoder')
        box(14, y0 + 22, 10, 6, 'Input Data\nBuffer', 'data_buffer.cpp')
        box(30, y0 + 50, 22, 3.5, 'FIFO', 'FIFO.cpp')
        for k in range(4):
            box(28 + k * 6, y0 + 26, 4.6, 16, 'PE', fs=6.5)
            if k < 3: arr([(32.6 + k * 6, y0 + 34), (34 + k * 6, y0 + 34)])
        box(53.5, y0 + 26, 7, 16, 'Output\nData\nBuffer', fs=6.2)
        arr([(24, y0 + 27), (28, y0 + 27)]); arr([(52.6, y0 + 34), (53.5, y0 + 34)])
        arr([(41, y0 + 50), (41, y0 + 42)], ORG, ls='--')
        lab(11, y0 + 43, 'Control\nInstruction'); lab(11, y0 + 25, 'Data Buffer')
        ax.text(37, y0 + 13.5, 'x 16 arrays of 4 PEs (+1 FP): independent tasks;\ndata enters an array only through its input buffer',
                ha='center', fontsize=6.6, color=INK2)
    else:
        box(14, y0 + 40, 10, 6, 'Array\nController', 'gmt_ac.sv', new=True); box(14, y0 + 32, 10, 5, 'Scheduler\n2 contexts', 'gmt_sched.sv', new=True, fs=6.2)
        box(14, y0 + 22, 10, 6, 'HEAD / TAIL\nstreams', 'gmt_hs_ts.sv', new=True)
        box(30, y0 + 50, 22, 3.5, 'loop FIFO (ring)', 'gmt_loop_fifo.sv', new=True, fs=6.4)
        box(26, y0 + 19.5, 34, 3.6, 'L1 cache 256 KB -> L2 (AXI)', 'gmt_l1.sv, gmt_axi_m.sv', new=True, fs=6.4)
        for k in range(4):
            box(28 + k * 6, y0 + 26, 4.6, 16, 'PE', fs=6.5)
            if k < 3: arr([(32.6 + k * 6, y0 + 34), (34 + k * 6, y0 + 34)])
        ax.text(57, y0 + 34, '...\nx16\ngroups', ha='center', va='center', fontsize=6.4, color=INK2)
        arr([(39.7, y0 + 23.1), (39.7, y0 + 26)], NEW, 1.5); arr([(39.7, y0 + 26), (39.7, y0 + 23.1)], NEW, 1.5)
        ax.text(41, y0 + 24.4, 'L1 group port (1 per 4 PEs)', fontsize=5.8, color=NEW)
        arr([(24, y0 + 27), (28, y0 + 27)])
        arr([(41, y0 + 50), (41, y0 + 42)], ORG, ls='--')
        ax.text(37, y0 + 13.5, 'the 4-PE groups are chained into ONE array; one task at a time\n(gmt_pe_array.sv); each group also reads the L1 directly',
                ha='center', fontsize=6.6, color=NEW)
    # zoom lines

    # ---------------- one PE (right)
    X = 72
    outline(X, y0 + 3, 96, 58, 'PE')
    # left-edge inputs
    lab(X - 1, y0 + 55, 'link in\n(PE i-1)')
    lab(X - 1, y0 + 47, 'Control\nInstruction'); lab(X - 1, y0 + 40, 'Set PC')
    lab(X - 1, y0 + 30, 'link in\n(to reg. file)' if not mt else 'L1 group port\n(new)', c=INK if not mt else NEW)
    lab(X - 1, y0 + 8, 'Compute\nInstruction')
    # control + compute engines
    box(X + 4, y0 + 38, 3.5, 4, 'PC', fs=6)
    box(X + 10, y0 + 39, 10, 10, 'Control\nInstr.\nBuffer', 'pe.cpp' if not mt else 'gmt_ctrl_core.sv', new=mt, fs=6.5)
    box(X + 22, y0 + 44, 9, 5, 'Control\nDecoder', fs=6.2)
    box(X + 4, y0 + 16, 3.5, 4, 'PC', fs=6)
    box(X + 10, y0 + 5, 10, 11, 'Compute\nInstr.\nBuffer', 'comp_decoder.cpp' if not mt else 'gmt_comp_ctrl.sv', new=mt, fs=6.5)
    box(X + 22, y0 + 17, 9, 5, 'Compute\nDecoder', fs=6.2)
    arr([(X - 0.5, y0 + 47), (X + 10, y0 + 47)], ORG, ls='--'); arr([(X - 0.5, y0 + 40), (X + 4, y0 + 40)], ORG, ls='--')
    arr([(X - 0.5, y0 + 9), (X + 10, y0 + 9)], ORG, ls='--')
    arr([(X + 20, y0 + 46.5), (X + 22, y0 + 46.5)], ORG, ls='--'); arr([(X + 20, y0 + 14), (X + 26.5, y0 + 14), (X + 26.5, y0 + 17)], ORG, ls='--')
    # scratchpad
    if not mt:
        box(X + 30, y0 + 53, 34, 4, 'SPM 512 x 32b', 'pe.cpp (SPM_ADDR_NUM 512)', fs=6.8)
    else:
        box(X + 30, y0 + 53, 16.5, 4, 'SPM bank 0', fs=6.6)
        box(X + 47.5, y0 + 53, 16.5, 4, 'SPM bank 1 (new)', new=True, fs=6.6)
        ax.text(X + 47, y0 + 57.6, 'gmt_spm.sv: 2 x 512 x 32b, one window per context', ha='center', va='bottom', fontsize=5.6, color=NEW, style='italic')
    # register file
    box(X + 34, y0 + 14, 10, 30, 'Register\nfile\n32 x 32b' + ('\n\nx2 contexts' if mt else ''),
        'regfile.cpp' if not mt else 'gmt_rf.sv', new=mt, fs=6.6)
    # store data -> RF / SPM  (control moves)
    if not mt:
        arr([(X - 0.5, y0 + 55), (X + 30, y0 + 55)])
        arr([(X - 0.5, y0 + 30), (X + 34, y0 + 30)])
    else:
        box(X + 1, y0 + 52, 9, 6, 'link FIFO\nx2 contexts', '', new=True, fs=6)
        ax.text(X + 5.5, y0 + 51.6, 'gmt_link_fifo.sv', ha='center', va='top', fontsize=5.6, color=NEW, style='italic')
        arr([(X + 10, y0 + 55), (X + 30, y0 + 55)])
    arr([(X + 36, y0 + 53), (X + 36, y0 + 44)], BLUE)          # SPM -> RF (move)
    arr([(X + 42, y0 + 44), (X + 42, y0 + 53)], BLUE)          # RF -> SPM (move)
    arr([(X + 31, y0 + 46.5), (X + 32, y0 + 46.5), (X + 32, y0 + 41.5), (X + 34, y0 + 41.5)], ORG, ls='--')  # control decoder drives RF/SPM moves
    arr([(X + 31, y0 + 19.5), (X + 34, y0 + 19.5)], ORG, ls='--')
    # compute unit array. Every wire is horizontal/vertical, ends with a horizontal segment >= 2.5 units into its target,
    # and runs on its own track: x = X+46 RF->out, X+48.5 SIN, X+50.5 SP0, X+52.2 SP1, X+54 gather; muxes at X+56.5.
    MX = X + 56.5
    ax.add_patch(Rectangle((X + 55.3, y0 + 9), 27.2, 37, fc='none', ec=GRY, lw=1, zorder=1))
    ax.text(X + 69, y0 + 10.2, 'Compute Unit Array', ha='center', fontsize=6.6)
    cu_t = '32b or 4 x 8b SIMD' if not mt else '32b or 2 x 16b\n(I16, F16)'
    for k, yy in enumerate((y0 + 32, y0 + 16)):
        box(X + 61, yy, 16, 9, f'CU{k}\n{cu_t}', 'compute_unit_32.cpp' if not mt else 'gmt_cu.sv', new=mt, fs=5.9)
        mux(MX, yy, 9, new=mt)
        arr([(MX + 1.6, yy + 4.5), (X + 61, yy + 4.5)])
        arr([(X + 44, yy + 6), (MX, yy + 6)])                # RF read -> operand select
        arr([(X + 77, yy + 4.5), (X + 80, yy + 4.5), (X + 80, y0 + 11.3), (X + 39, y0 + 11.3), (X + 39, y0 + 14)], BLUE, 0.9)  # writeback
    ax.text(X + 47, y0 + 11.9, 'results -> register file', fontsize=5.6, color=BLUE, va='bottom')
    # outputs
    OM = X + 88
    mux(OM, y0 + 26, 10)
    arr([(X + 44, y0 + 42), (X + 46, y0 + 42), (X + 46, y0 + 48), (X + 83.5, y0 + 48), (X + 83.5, y0 + 33), (OM, y0 + 33)], BLUE, 0.9)
    arr([(X + 64, y0 + 55), (X + 85.5, y0 + 55), (X + 85.5, y0 + 29), (OM, y0 + 29)], BLUE, 0.9)
    arr([(OM + 1.6, y0 + 31), (X + 98, y0 + 31)]); lab(X + 99, y0 + 31, 'link out\n(PE i+1)', 'left')
    if not mt:
        ax.text(X + 66, y0 + 4.6, 'CU operands come ONLY from the register file; link and SPM data must be moved into it first',
                ha='center', fontsize=6.6, color=INK, style='italic')
    else:
        # new direct operand paths into the operand muxes
        arr([(X + 10, y0 + 54), (X + 25, y0 + 54), (X + 25, y0 + 50.3), (X + 48.5, y0 + 50.3), (X + 48.5, y0 + 40), (MX, y0 + 40)], NEW, 1.5)
        arr([(X + 48.5, y0 + 40), (X + 48.5, y0 + 24), (MX, y0 + 24)], NEW, 1.5)
        ax.add_patch(plt.Circle((X + 48.5, y0 + 40), 0.35, color=NEW, zorder=4))
        ax.text(X + 28, y0 + 50.9, 'SIN', fontsize=6, color=NEW, weight='bold')
        arr([(X + 45, y0 + 53), (X + 45, y0 + 51.5), (X + 50.5, y0 + 51.5), (X + 50.5, y0 + 34.5), (MX, y0 + 34.5)], NEW, 1.3)
        arr([(X + 52.2, y0 + 53), (X + 52.2, y0 + 19.6), (MX, y0 + 19.6)], NEW, 1.3)
        ax.text(X + 53, y0 + 35.1, 'SP0', fontsize=5.6, color=NEW, va='bottom'); ax.text(X + 53, y0 + 20.2, 'SP1', fontsize=5.6, color=NEW, va='bottom')
        # SQ + gather
        box(X + 31, y0 + 5.5, 11, 4.6, 'SQ x2 contexts\n(gmt_sq.sv)', new=True, fs=5.8)
        box(X + 44, y0 + 5.5, 9, 4.6, 'gather\nunit\n(gmt_gather.sv)', new=True, fs=5.4)
        arr([(X - 0.5, y0 + 30), (X + 3, y0 + 30), (X + 3, y0 + 3.6), (X + 36.5, y0 + 3.6), (X + 36.5, y0 + 5.5)], NEW, 1.2)
        arr([(X + 42, y0 + 7.8), (X + 44, y0 + 7.8)], NEW, 1.3)
        arr([(X + 53, y0 + 7.8), (X + 54, y0 + 7.8), (X + 54, y0 + 17.3), (MX, y0 + 17.3)], NEW, 1.3)
        ax.text(X + 54.6, y0 + 7.8, 'SQ, SGW, SGV', fontsize=5.4, color=NEW, va='center')
        ax.text(X + 66, y0 - 2.3, 'operand select (gmt_comp_ctrl.sv:470-494): address < 32 reads the register file as in GenDP; 32+ reads SIN (link), SP0/SP1 (SPM),\n'
                'SQ / SGW / SGV (side queue, gather unit), ACC0/1.  A move can also forward the link word to link out (FWD, gmt_pe.sv:149-152).',
                ha='center', va='top', fontsize=6.4, color=NEW)


ax.text(2, -1.2, 'Abbreviations: PE = processing element; SPM = scratchpad memory; CU = compute unit; PC = program counter; '
        'FIFO = first-in first-out queue; ctx = thread context; L1 / L2 = cache levels; AXI = memory bus; SQ = side queue (per-PE L1 read/write queue);\n'
        'operand sources: SIN = link input, SP0 / SP1 = SPM bank 0 / 1, SGW / SGV = gathered weight / value, ACC = accumulator; FWD = forward to the next PE; '
        'I16 / F16 = 16-bit integer / float; HEAD / TAIL = array input / output streams.', fontsize=6.6, color=INK2, va='top', linespacing=1.4)
row(72, False)
row(8, True)
fig.savefig('fig6_style.png', facecolor=SURF, dpi=170); fig.savefig('fig6_style.svg', facecolor=SURF)
print('wrote fig6_style.png/.svg')
