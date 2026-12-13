"""Randomized memory-ordering check of the L1 rules in spec Section 8.

Models tags, MSHRs, the write-combining buffer (WCB), a prefetcher, flash invalidate, and an AXI
port whose reads and writes are unordered against each other. Every load is compared with a
sequential shadow memory. Each rule is then switched off to prove the test can detect its absence.
"""
import random

LINE = 4          # words per line, small to force conflicts
SETS, WAYS = 4, 2
WORDS = 64


class Sim:
    def __init__(s, rng, rules):
        s.r, s.rules = rng, rules
        s.mem = [0] * WORDS       # L2
        s.shadow = [0] * WORDS    # sequential truth
        s.tags = [[None] * WAYS for _ in range(SETS)]    # each way: [line, data list]
        s.mshr = {}               # line -> dict(data, ready, sample, no_install, waiters)
        s.wcb = {}                # line -> {word: value}
        s.axi_w = []              # [line, {word: value}, land, ack], in order
        s.t = 0
        s.bad = 0
        s.loads = 0

    def lookup(s, line):
        for w in s.tags[line % SETS]:
            if w and w[0] == line:
                return w
        return None

    def write_pending(s, line):
        return line in s.wcb or any(e[0] == line for e in s.axi_w)

    def start_fill(s, line, waiter):
        ready = s.t + s.r.randint(2, 12)
        s.mshr[line] = dict(ready=ready, sample=s.r.randint(s.t, ready), data=None,
                            no_install=False, waiters=[waiter] if waiter else [])

    def load(s, m):
        """Returns True if the load was accepted (hit, merged, or new miss)."""
        a = m['addr']
        line, w = a // LINE, a % LINE
        hit = s.lookup(line)
        if hit:
            s.check(hit[1][w], m)
            return True
        if line in s.mshr:
            if s.mshr[line]['no_install'] and s.rules['no_merge_after_store']:
                return False                  # retry after this fill leaves
            s.mshr[line]['waiters'].append(m)
            return True
        if s.rules['read_after_write_hold'] and s.write_pending(line):
            return False                      # hold until write is acknowledged
        s.start_fill(line, m)
        return True

    def store(s, a, v):
        line, w = a // LINE, a % LINE
        s.shadow[a] = v
        hit = s.lookup(line)
        if hit:
            hit[1][w] = v
        if line in s.mshr and s.rules['no_install']:
            s.mshr[line]['no_install'] = True
        s.wcb.setdefault(line, {})[w] = v

    def prefetch(s, line):
        if s.lookup(line) or line in s.mshr:
            return
        if s.rules['read_after_write_hold'] and s.write_pending(line):
            return                            # hint is dropped
        s.start_fill(line, None)

    def invalidate(s):
        s.tags = [[None] * WAYS for _ in range(SETS)]
        for f in s.mshr.values():
            f['no_install'] = True

    def check(s, got, m):
        s.loads += 1
        if got != m['want']:
            s.bad += 1
        m['busy'] = False

    def tick(s):
        s.t += 1
        for line, f in list(s.mshr.items()):
            if f['data'] is None and s.t >= f['sample']:
                f['data'] = s.mem[line * LINE:(line + 1) * LINE]
            if s.t >= f['ready']:
                for m in f['waiters']:
                    s.check(f['data'][m['addr'] % LINE], m)
                if not f['no_install']:
                    ways = s.tags[line % SETS]
                    ways[s.r.randrange(WAYS)] = [line, list(f['data'])]
                del s.mshr[line]
        if s.wcb and s.r.random() < 0.3:      # flush one entry; timeout or full
            line = s.r.choice(list(s.wcb))
            land = max([e[2] for e in s.axi_w] + [s.t]) + s.r.randint(1, 10)
            s.axi_w.append([line, s.wcb.pop(line), land, land + s.r.randint(0, 6)])
        for e in s.axi_w:
            if e[1] is not None and s.t >= e[2]:
                for w, v in e[1].items():
                    s.mem[e[0] * LINE + w] = v
                e[1] = None
        s.axi_w = [e for e in s.axi_w if not (e[1] is None and s.t >= e[3])]


def run(rules, seed, steps=6000):
    r = random.Random(seed)
    s = Sim(r, rules)
    ms = [dict(busy=False, addr=0, want=0, ready=False, base=i * (WORDS // 2)) for i in range(2)]
    v = 1
    for _ in range(steps):
        s.tick()
        for m in ms:
            if m['busy']:
                if m['ready']:
                    continue
                if s.load(m):
                    m['ready'] = True
                continue
            if r.random() < 0.45:
                a = m['base'] + r.randrange(WORDS // 2)
                s.store(a, v)
                v += 1
            else:
                a = m['base'] + r.randrange(WORDS // 2)
                m.update(busy=True, addr=a, want=s.shadow[a], ready=False)
                if s.load(m):
                    m['ready'] = True
        if r.random() < 0.2:
            s.prefetch(r.randrange(WORDS // LINE))
        if r.random() < 0.002 and rules['invalidate']:
            s.invalidate()
    return s.loads, s.bad


ALL = dict(read_after_write_hold=True, no_install=True, no_merge_after_store=True, invalidate=True)
CASES = [('all rules on', {}),
         ('no read-after-write hold', dict(read_after_write_hold=False)),
         ('no no-install on store', dict(no_install=False)),
         ('merge after store allowed', dict(no_merge_after_store=False))]
for name, off in CASES:
    rules = dict(ALL, **off)
    loads = bad = 0
    for seed in range(40):
        n, b = run(rules, seed)
        loads += n
        bad += b
    print(f'{name:28} loads={loads} stale={bad}')
