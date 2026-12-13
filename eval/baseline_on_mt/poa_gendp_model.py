#!/usr/bin/env python3
"""Python model of GenDP's POA kernel, checked against GenDP's golden output (every cell's traceback move).

GenDP's golden POA output comes from poaV2's accelerator_queue_register (GenDP/gendp/kernel/poaV2/align_lpo_po2.cpp:920-1027,
driven by accelerator_outer_loop_queue, :1195-1257). Per cell (row i = sequence position, column j = graph node), with
constants 12 (gap open), 6 (gap extend), 17 (= "no gap penalty", the start border), 16 (gap-length cap), MIN = -999999:
  up:   pen = 0 if gap_y(i-1,j) == 17 else (12 if gap_y(i-1,j) == 0 else 6); t = H(i-1,j) - pen
        ins_y = t if t > MIN else MIN; ymove = 1 if t > MIN else 0; ygap = gap_y(i-1,j) if t > MIN else 0
  for each predecessor u of j (k = 1, 2, ... in GenDP's list order), from row i (left) and row i-1 (diagonal):
        pen = 0 if gap_x(i,u) == 17 else (12 if gap_x(i,u) == 0 else 6); t = H(i,u) - pen
        if t > ins_x: ins_x, xk, xgap = t, k, gap_x(i,u)          (ins_x starts at MIN)
        if H(i-1,u) > match: match, mk, my = H(i-1,u), k, 1        (match starts at 0: local alignment)
  match += BLOSUM-style score[x base][y base] (kernel/poaV2/blosum80_small.mat)
  gx = xgap + 1 if xgap < 16 else xgap;  gy = ygap + 1 if ygap < 16 else ygap
  if ins_x > ins_y: best_ins, g, mvx, mvy = ins_x, gx, xk, 0   else: best_ins, g, mvx, mvy = ins_y, gy, 0, ymove
  if match > best_ins: H = match, gap_x = gap_y = 0, move = (mk, my)   else: H = best_ins, gap_x = gap_y = g, move = (mvx, mvy)
  best: if H > best_score: best_score, best_x, best_y = H, j, i   (scan order: row by row)
Borders: column -1: H = 0, gap_x = 17; row -1: H = 0, gap_y = 17. Predecessor u = j - distance; u = -1 is the column -1 border.
Input: GenDP's simulator inputs gendp-datasets/poa/input/input_N; golden: gendp-datasets/poa/output/output_N.
usage: python3 poa_gendp_model.py [tasks...]   (checks every move of every record in those tasks, and best x/y/score)
"""
import sys

DS = '/mnt/r/code/570/GenDP/gendp-datasets/poa'
MIN = -999999


def score_matrix():
    L = [l.split() for l in open('/mnt/r/code/570/GenDP/gendp/kernel/poaV2/blosum80_small.mat') if l[:1] in 'ACGTN' and l.strip()]
    return [[int(v) for v in r[1:6]] for r in L if len(r) >= 6]


S = score_matrix()


def records(task):
    """GenDP POA simulator input: per record '>', 'len_y_padded len_y', len_y_padded y bases, len_x+3, x bases (+3 pad),
    len_x+3, predecessor counts (+3), n+3, predecessor distances (+3), best_x, best_y, best_score."""
    L = open(f'{DS}/input/input_{task}').read().split('\n'); i = 0; out = []
    while i < len(L) and L[i].startswith('>'):
        lyp, ly = map(int, L[i + 1].split()); i += 2
        y = [int(v) for v in L[i:i + lyp]][:ly]; i += lyp
        lxp = int(L[i]); i += 1; x = [int(v) for v in L[i:i + lxp]][:lxp - 3]; i += lxp
        n = int(L[i]); i += 1; cnt = [int(v) for v in L[i:i + n]][:lxp - 3]; i += n
        n = int(L[i]); i += 1; dist = [int(v) for v in L[i:i + n]][:n - 3]; i += n
        bx, by, bs = int(L[i]), int(L[i + 1]), int(L[i + 2]); i += 3
        preds, p = [], 0
        for c in cnt:
            preds.append(dist[p:p + c]); p += c
        out.append(dict(y=y, x=x, preds=preds, best=(bx, by, bs)))
    return out


def gendp_poa(y, x, preds):
    """Returns move[i][j] = (x, y) and (best_x, best_y, best_score), exactly as GenDP's kernel computes them."""
    lx = len(x)
    pH, pgy = [0] * lx, [17] * lx                      # row -1
    move = []; best = (-1, -1, -999999)
    for i, yb in enumerate(y):
        H, gx, gy = [0] * lx, [0] * lx, [0] * lx
        row = []
        for j in range(lx):
            pen = 0 if pgy[j] == 17 else (12 if pgy[j] == 0 else 6)
            t = pH[j] - pen
            ins_y, ymove, ygap = (t, 1, pgy[j]) if t > MIN else (MIN, 0, 0)
            ins_x, xk, xgap, match, mk, my = MIN, 0, 0, 0, 0, 0
            for k, d in enumerate(preds[j], 1):
                u = j - d
                lgap, lH, dH = (17, 0, 0) if u < 0 else (gx[u], H[u], pH[u])
                pen = 0 if lgap == 17 else (12 if lgap == 0 else 6)
                t = lH - pen
                if t > ins_x: ins_x, xk, xgap = t, k, lgap
                if dH > match: match, mk, my = dH, k, 1
            match += S[x[j]][yb]
            gxx = xgap + 1 if 16 > xgap else xgap
            gyy = ygap + 1 if 16 > ygap else ygap
            if ins_x > ins_y: bi, g, mvx, mvy = ins_x, gxx, xk, 0
            else: bi, g, mvx, mvy = ins_y, gyy, 0, ymove
            if match > bi: H[j], g2, mv = match, 0, (mk, my)
            else: H[j], g2, mv = bi, g, (mvx, mvy)
            gx[j] = gy[j] = g2
            row.append(mv)
            if H[j] > best[2]: best = (j, i, H[j])
        move.append(row); pH, pgy = H, gy
    return move, best


def golden_moves(task):
    """Parse output_N: per record 'Dimension: (len_y len_x) cells', then groups of 4 rows, len_x+3 lines each; on line j of
    group g, pair p (0..3) is cell (4g + 3 - p, j - (3 - p)); 'x' = no cell."""
    out = []; cur = None
    for line in open(f'{DS}/output/output_{task}'):
        if line.startswith('Dimension'):
            ly, lx = map(int, line.split('(')[1].split(')')[0].split())
            cur = dict(ly=ly, lx=lx, mv={}, n=0); out.append(cur); continue
        t = line.split(); g, j = divmod(cur['n'], cur['lx'] + 3); cur['n'] += 1
        for p in range(4):
            a, b = t[2 * p], t[2 * p + 1]
            r, c = 4 * g + 3 - p, j - (3 - p)
            if a != 'x' and r < cur['ly'] and 0 <= c < cur['lx']:
                cur['mv'][(r, c)] = (int(a), int(b))
    return out


if __name__ == '__main__':
    tasks = [int(t) for t in sys.argv[1:]] or [1, 2, 3, 4]
    nrec = ncell = bad = badbest = 0
    for tk in tasks:
        R, G = records(tk), golden_moves(tk)
        assert len(R) == len(G), (tk, len(R), len(G))
        for k, (r, g) in enumerate(zip(R, G)):
            mv, best = gendp_poa(r['y'], r['x'], r['preds'])
            assert (g['ly'], g['lx']) == (len(r['y']), len(r['x'])), (tk, k)
            nb = sum(1 for (i, j), v in g['mv'].items() if mv[i][j] != v)
            bad += nb; ncell += len(g['mv']); nrec += 1
            if best != r['best']: badbest += 1; print('best differs', tk, k, best, r['best'])
            if nb: print('moves differ', tk, k, nb)
    print(f'tasks {tasks}: {nrec} records, {ncell} golden moves compared, {bad} differ; best (x, y, score) differs in {badbest} records')
