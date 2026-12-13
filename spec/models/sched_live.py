"""Exhaustive liveness check of the miss-driven scheduler in spec Section 9.4.

Check 1: every reachable state can still reach all-DONE (no deadlock), over all program mixes.
Check 2: with an endless competitor that may evict lines, context 0 cannot be scheduled forever
         without making progress (no starvation).
Negative controls switch off the three rules the argument depends on:
  background  fills complete while the owner is not running
  delivery    a demand miss returns data to the requester, not only to the cache
  first issue a selected context issues one bundle before Quantum can fire
"""
from collections import deque
from itertools import product

PROGS = {
    'ld_comp': ['ld', 'comp', 'halt'],
    'ld_ld': ['ld', 'ld', 'halt'],
    'comp_ld': ['comp', 'ld', 'comp', 'halt'],
    'yielder': ['comp', 'yield', 'ld', 'halt'],
    'no_mem': ['comp', 'comp', 'halt'],
}
# context: (state, pc, miss_in_flight, line_present, data_in_queue)
# state: R ready, U running, B blocked, D done


def succ(state, progs, loop, background, delivery, evict, quantum_any_time):
    ctxs, cur, fresh = state
    out = []

    def put(base, i, v):
        l = list(base)
        l[i] = v
        return tuple(l)

    def to_run(base, o):
        return put(base, o, ('U',) + base[o][1:])

    for i, c in enumerate(ctxs):
        st, pc, m, pres, q = c
        if m and (background or st == 'U'):
            out.append((put(ctxs, i, (st, pc, 0, 1, 1 if delivery else q)), cur, fresh))
        if st == 'B' and not m:
            out.append((put(ctxs, i, ('R', pc, m, pres, q)), cur, fresh))
        if evict and pres and st != 'U' and cur is not None:
            out.append((put(ctxs, i, (st, pc, m, 0, q)), cur, fresh))
    if cur is None:
        for i, c in enumerate(ctxs):
            if c[0] == 'R':
                out.append((to_run(ctxs, i), i, True))
        return out
    st, pc, m, pres, q = ctxs[cur]
    prog = progs[cur]
    op = prog[pc]
    nxt = (pc + 1) % len(prog) if loop[cur] else pc + 1
    others = [i for i, o in enumerate(ctxs) if o[0] == 'R' and i != cur]
    if op == 'ld':
        if q or pres:
            out.append((put(ctxs, cur, ('U', nxt, m, 0, 0)), cur, False))
        elif not m:
            out.append((put(ctxs, cur, ('U', pc, 1, 0, 0)), cur, False))
    elif op == 'comp':
        out.append((put(ctxs, cur, ('U', nxt, m, pres, q)), cur, False))
    elif op == 'yield':
        if others:
            for o in others:
                out.append((to_run(put(ctxs, cur, ('R', nxt, m, pres, q)), o), o, True))
        else:
            out.append((put(ctxs, cur, ('U', nxt, m, pres, q)), cur, False))
    elif op == 'halt':
        if loop[cur]:
            out.append((put(ctxs, cur, ('U', 0, m, pres, q)), cur, False))
        else:
            out.append((put(ctxs, cur, ('D', pc, 0, 0, 0)), None, False))
    if m:                                     # Stall: demand miss outstanding
        for o in others:
            out.append((to_run(put(ctxs, cur, ('B', pc, m, pres, q)), o), o, True))
    if not fresh or quantum_any_time:         # Quantum: only after one issue since selection
        for o in others:
            out.append((to_run(put(ctxs, cur, ('R', pc, m, pres, q)), o), o, True))
    return out


def explore(progs, loop, background, delivery, evict, quantum_any_time=False):
    s0 = (tuple(('R', 0, 0, 0, 0) for _ in progs), None, False)
    seen, q, edges = {s0}, deque([s0]), {}
    while q:
        s = q.popleft()
        nx = succ(s, progs, loop, background, delivery, evict, quantum_any_time)
        edges[s] = nx
        assert sum(c[0] == 'U' for c in s[0]) <= 1
        for t in nx:
            if t not in seen:
                seen.add(t)
                q.append(t)
    return seen, edges


def deadlocks(names, background, delivery):
    progs = [PROGS[n] for n in names]
    seen, edges = explore(progs, [False] * len(progs), background, delivery, False)
    can = {s for s in seen if all(c[0] == 'D' for c in s[0])}
    rev = {}
    for s, ns in edges.items():
        for t in ns:
            rev.setdefault(t, []).append(s)
    q = deque(can)
    while q:
        s = q.popleft()
        for r in rev.get(s, []):
            if r not in can:
                can.add(r)
                q.append(r)
    return len(seen), len(seen) - len(can)


def starvation(background, delivery, quantum_any_time=False):
    """Is there a cycle on which context 0 is selected but its pc never advances?"""
    progs = [['ld', 'halt'], ['ld', 'comp']]
    seen, edges = explore(progs, [False, True], background, delivery, True, quantum_any_time)
    sub = {s: [t for t in ns if t[0][0][1] == s[0][0][1]] for s, ns in edges.items()}
    for s, ns in sub.items():
        for t in ns:
            if t[1] == 0 and s[1] != 0 and t[0][0][0] == 'U':      # ctx0 gets the array
                seen2, q = {t}, deque([t])
                while q:
                    u = q.popleft()
                    if u == s:
                        return True
                    for w in sub.get(u, []):
                        if w not in seen2:
                            seen2.add(w)
                            q.append(w)
    return False


names = list(PROGS)
for label, bg, dl in [('all rules on', True, True),
                      ('fills need the array', False, True),
                      ('no delivery to requester', True, False)]:
    mixes = bad = states = 0
    for a, b in product(names, names):
        n, k = deadlocks([a, b], bg, dl)
        mixes, states, bad = mixes + 1, states + n, bad + (1 if k else 0)
    for a, b, c in product(names[:3], repeat=3):
        n, k = deadlocks([a, b, c], bg, dl)
        mixes, states, bad = mixes + 1, states + n, bad + (1 if k else 0)
    print(f'{label:26} mixes={mixes} states={states} deadlocking_mixes={bad} '
          f'starvation={starvation(bg, dl)}')
print(f"{'quantum before first issue':26} starvation={starvation(True, True, True)}")
