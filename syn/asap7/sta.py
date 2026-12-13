#!/usr/bin/env python3
"""Static timing analysis of a flat Yosys netlist against liberty NLDM tables.

A small stand-in for OpenSTA, for one clock with an ideal clock tree. It reads the netlist that
syn/asap7/run.sh writes with `write_json`, the standard-cell liberty files, and the ASAP7 SRAM macro
liberty files, then reports setup slack per path group and the worst paths cell by cell.

Model:
  - Late (max) arrival times only, rise and fall separately, with timing_sense respected.
  - Delay and output slew from cell_rise/cell_fall and rise/fall_transition tables, bilinear with
    linear extrapolation outside the table. The slew on a net is the worst over its arcs.
  - Net load is the sum of sink pin capacitances, plus --wire-cap per sink, plus --output-load on
    top-level outputs. No wire delay.
  - Startpoints: flop and macro clock-to-output arcs (rising_edge), and top-level inputs at
    --input-delay. Endpoints: setup_rising checks on flops and macros, and top-level outputs at
    --output-delay.
  - Path groups: reg2reg, in2reg, reg2out, in2out. Flops and macros both count as registers.

The ASAP7 SRAM liberty files declare ns and pF but write some tables in ps and fF. Each table axis is
read in ps or fF if its values are large for the declared unit (a transition axis above 2 ns, a
capacitance axis above 1 pF), and its values follow the time axis.
"""
import argparse, json, math, re, sys
from collections import defaultdict

# ---------------------------------------------------------------- liberty parsing

TOK = re.compile(r'\\\n|\s+|/\*.*?\*/|//[^\n]*|"(?:[^"\\]|\\.)*"|[{}();:,]|[^\s{}();:,"]+', re.S)
SKIP = {'internal_power', 'leakage_power', 'output_current_rise', 'output_current_fall', 'receiver_capacitance',
        'normalized_driver_waveform', 'power_lut_template', 'output_ccb', 'input_ccb', 'ccsn_first_stage',
        'ccsn_last_stage', 'dynamic_current', 'intrinsic_parasitic', 'leakage_current', 'pg_current'}


class Group:
    __slots__ = ('kind', 'args', 'attrs', 'groups')

    def __init__(self, kind, args):
        self.kind, self.args, self.attrs, self.groups = kind, args, {}, []

    def sub(self, kind):
        return [g for g in self.groups if g.kind == kind]


def unq(s):
    return s[1:-1] if len(s) >= 2 and s[0] == '"' and s[-1] == '"' else s


def parse_liberty(path):
    text = open(path).read()
    toks = [t for t in TOK.findall(text) if t and not t.isspace() and t != '\\\n' and not t.startswith('/*')
            and not t.startswith('//')]
    root = Group('root', [])
    stack = [root]
    i, n = 0, len(toks)
    while i < n:
        t = toks[i]
        if t == '}':
            stack.pop()
            i += 1
            continue
        if t == ';':
            i += 1
            continue
        nxt = toks[i + 1] if i + 1 < n else ''
        if nxt == ':':
            stack[-1].attrs[t] = unq(toks[i + 2])
            i += 3
        elif nxt == '(':
            j = i + 2
            args = []
            while toks[j] != ')':
                if toks[j] != ',':
                    args.append(unq(toks[j]))
                j += 1
            j += 1
            if j < n and toks[j] == '{':
                if t in SKIP:
                    depth, j = 1, j + 1
                    while depth:
                        depth += {'{': 1, '}': -1}.get(toks[j], 0)
                        j += 1
                    i = j
                    continue
                g = Group(t, args)
                stack[-1].groups.append(g)
                stack.append(g)
                i = j + 1
            else:
                stack[-1].attrs[t] = args
                i = j
        else:
            i += 1
    return root.groups[0] if root.groups else root


def floats(s):
    return [float(x) for x in re.split(r'[,\s]+', s.strip()) if x]


class Table:
    """An NLDM table, in ps and fF. lookup(transition, load) for delay; (constrained, related) for checks."""

    def __init__(self, var, idx, vals):
        self.var, self.idx, self.vals = var, idx, vals

    def lookup(self, **kw):
        if not self.idx:
            return self.vals[0][0]
        x = [kw[v] for v in self.var]
        if len(self.idx) == 1:
            return interp1(self.idx[0], self.vals[0] if len(self.vals) == 1 else [r[0] for r in self.vals], x[0])
        i1, i2 = self.idx
        r = seg(i1, x[0])
        a = interp1(i2, self.vals[r], x[1])
        b = interp1(i2, self.vals[r + 1], x[1])
        return a + (b - a) * (x[0] - i1[r]) / (i1[r + 1] - i1[r])


def seg(idx, x):
    if len(idx) < 2:
        return 0
    for k in range(len(idx) - 2):
        if x < idx[k + 1]:
            return k
    return len(idx) - 2


def interp1(idx, row, x):
    if len(idx) == 1:
        return row[0]
    k = seg(idx, x)
    return row[k] + (row[k + 1] - row[k]) * (x - idx[k]) / (idx[k + 1] - idx[k])


VARS = {'input_net_transition': 'slew', 'input_transition_time': 'slew', 'total_output_net_capacitance': 'load',
        'constrained_pin_transition': 'slew', 'related_pin_transition': 'rslew'}


class Lib:
    def __init__(self, path):
        g = parse_liberty(path)
        tu = g.attrs.get('time_unit', '1ps')
        self.tscale = 1000.0 if 'ns' in tu else 1.0
        cu = g.attrs.get('capacitive_load_unit', ['1', 'ff'])
        self.cscale = float(cu[0]) * (1000.0 if cu[1].lower() == 'pf' else 1.0)
        self.templates = {}
        for t in g.sub('lu_table_template'):
            var = [t.attrs[k] for k in ('variable_1', 'variable_2') if k in t.attrs]
            idx = [floats(t.attrs[k][0]) for k in ('index_1', 'index_2') if k in t.attrs]
            self.templates[t.args[0]] = (var, idx)
        self.cells = {}
        for c in g.sub('cell'):
            self.cells[c.args[0]] = self.cell(c)

    def axis(self, var, vals):
        if var in ('total_output_net_capacitance',):
            return [v * 1000 for v in vals] if self.cscale > 1 and max(vals) <= 1.0 else vals, False
        scaled = self.tscale > 1 and max(vals) <= 2.0
        return ([v * 1000 for v in vals] if scaled else vals), scaled

    def table(self, t):
        var, idx = self.templates.get(t.args[0], ([], [])) if t.args else ([], [])
        idx = list(idx)
        for k, key in enumerate(('index_1', 'index_2')):
            if key in t.attrs:
                if k < len(idx):
                    idx[k] = floats(t.attrs[key][0])
                else:
                    idx.append(floats(t.attrs[key][0]))
        rows = [floats(r) for r in t.attrs['values']]
        tscaled = self.tscale > 1 and not idx  # scalar table: trust the declared unit
        names = []
        for k, v in enumerate(var[:len(idx)]):
            idx[k], s = self.axis(v, idx[k])
            tscaled = tscaled or s
            names.append(VARS.get(v, v))
        if tscaled:
            rows = [[x * 1000 for x in r] for r in rows]
        if len(idx) == 1 and len(rows) == 1:
            rows = [rows[0]]
        return Table(names, idx, rows)

    def timing(self, t):
        d = dict(related=t.attrs.get('related_pin', '').split(), type=t.attrs.get('timing_type', 'combinational'),
                 sense=t.attrs.get('timing_sense', 'non_unate'))
        for k in ('cell_rise', 'cell_fall', 'rise_transition', 'fall_transition', 'rise_constraint', 'fall_constraint'):
            s = t.sub(k)
            if s:
                d[k] = self.table(s[0])
        return d

    def pin(self, p, inherit=None):
        a = dict(inherit.attrs) if inherit else {}
        a.update(p.attrs)
        cap = max(float(a.get(k, 0)) for k in ('capacitance', 'rise_capacitance', 'fall_capacitance'))
        tims = [self.timing(t) for t in (inherit.sub('timing') if inherit else []) + p.sub('timing')]
        return dict(dir=a.get('direction', 'input'), cap=cap * self.cscale, timing=tims)

    def cell(self, c):
        pins = {}
        for p in c.sub('pin'):
            pins[p.args[0]] = self.pin(p)
        for b in c.sub('bus'):
            base = b.args[0]
            members = b.sub('pin')
            if members:
                for p in members:
                    pins[p.args[0]] = self.pin(p, b)
            pins[base] = self.pin(Group('pin', [base]), b)  # bus-level view for bits not listed
        # Clock pins are the related pins of setup and hold checks. A cell with any is clocked, even when,
        # as in the ASAP7 SRAM macros, its clock-to-output arc is written as combinational.
        clocks = {r for p in pins.values() for t in p['timing']
                  if t['type'].startswith(('setup_', 'hold_')) for r in t['related']}
        seq = bool(c.sub('ff') or c.sub('latch') or clocks) or any(
            t['type'] in ('rising_edge', 'falling_edge') for p in pins.values() for t in p['timing'])
        return dict(area=float(c.attrs.get('area', 0)), pins=pins, seq=seq, clocks=clocks)


def find_pin(cell, port, bit, width):
    pins = cell['pins']
    if width > 1 or f'{port}[{bit}]' in pins:
        name = f'{port}[{bit}]'
        if name in pins:
            return pins[name]
    return pins.get(port)


# ---------------------------------------------------------------- netlist and timing

class Sta:
    def __init__(self, a):
        self.a = a
        self.cells = {}
        for path in a.lib + a.sram_lib:
            lib = Lib(path)
            self.cells.update(lib.cells)
        nl = json.load(open(a.netlist))
        mod = nl['modules'][a.top]
        self.names = {}
        for name, info in mod['netnames'].items():
            for k, b in enumerate(info['bits']):
                if isinstance(b, int):
                    label = name if len(info['bits']) == 1 else f'{name}[{k}]'
                    old = self.names.get(b)
                    if old is None or self.better(label, old, info.get('hide_name', 0)):
                        self.names[b] = label
        self.build(mod)

    @staticmethod
    def better(new, old, hidden):
        if hidden:
            return False
        return (old.startswith('$'), len(old)) > (new.startswith('$'), len(new))

    def build(self, mod):
        a = self.a
        self.sinks = defaultdict(list)    # net -> [(inst, pin_name, pin)]
        self.driver = {}                  # net -> (inst, pin_name) or ('<in>', port)
        self.insts = {}                   # inst -> (type, cell, {pin_name: (net, pin)})
        self.unknown = defaultdict(int)
        self.clock_nets = set()
        self.pi, self.po = {}, {}
        for pname, p in mod['ports'].items():
            for k, b in enumerate(p['bits']):
                if not isinstance(b, int):
                    continue
                label = pname if len(p['bits']) == 1 else f'{pname}[{k}]'
                if p['direction'] == 'input':
                    if pname == a.clock:
                        self.clock_nets.add(b)
                    else:
                        self.pi[b] = label
                        self.driver[b] = ('<in>', label)
                else:
                    self.po[b] = label
        for iname, c in mod['cells'].items():
            cell = self.cells.get(c['type'])
            if cell is None:
                self.unknown[c['type']] += 1
                continue
            conn = {}
            for port, bits in c['connections'].items():
                for k, b in enumerate(bits):
                    pin = find_pin(cell, port, k, len(bits))
                    if pin is None:
                        continue
                    pn = port if len(bits) == 1 else f'{port}[{k}]'
                    conn[pn] = (b, pin)
                    if not isinstance(b, int):
                        continue
                    if pin['dir'] == 'output':
                        self.driver[b] = (iname, pn)
                    else:
                        self.sinks[b].append((iname, pn, pin))
            self.insts[iname] = (c['type'], cell, conn)
        self.load = {}
        for b in set(self.driver) | set(self.sinks):
            ss = self.sinks.get(b, [])
            self.load[b] = sum(p['cap'] for _, _, p in ss) + a.wire_cap * len(ss) + (a.output_load if b in self.po else 0)

    def run(self):
        a = self.a
        R, F = 0, 1
        arr = {}      # net -> [rise, fall]
        slew = {}
        pred = {}     # (net, edge) -> (from_net, from_edge, inst, desc)
        kind = {}     # net -> 'reg' or 'in': what kind of startpoint feeds the worst arrival
        for b, label in self.pi.items():
            arr[b] = [a.input_delay, a.input_delay]
            slew[b] = [a.input_slew, a.input_slew]
            kind[b] = ['in', 'in']
        # launches
        comb = []
        for iname, (typ, cell, conn) in self.insts.items():
            if not cell['seq']:
                comb.append(iname)
                continue
            for pn, (b, pin) in conn.items():
                if pin['dir'] != 'output' or not isinstance(b, int):
                    continue
                for t in pin['timing']:
                    launch = t['type'] == 'rising_edge' or (t['type'].startswith('combinational') and
                                                           set(t['related']) & cell['clocks'])
                    if not launch:
                        continue
                    ld = self.load.get(b, 0)
                    kw = dict(slew=a.clock_slew, load=ld)
                    r = t['cell_rise'].lookup(**kw) if 'cell_rise' in t else 0
                    f = t['cell_fall'].lookup(**kw) if 'cell_fall' in t else 0
                    rs = t['rise_transition'].lookup(**kw) if 'rise_transition' in t else a.clock_slew
                    fs = t['fall_transition'].lookup(**kw) if 'fall_transition' in t else a.clock_slew
                    if b not in arr or max(r, f) > max(arr[b]):
                        arr[b], slew[b], kind[b] = [r, f], [rs, fs], ['reg', 'reg']
                        pred[(b, R)] = (None, None, iname, f'{typ} {t["related"][0]}->{pn}')
                        pred[(b, F)] = pred[(b, R)]
        # topological order of combinational instances
        out_of = {}
        indeg = {}
        users = defaultdict(list)
        for iname in comb:
            typ, cell, conn = self.insts[iname]
            ins = {b for b, p in conn.values() if p['dir'] != 'output' and isinstance(b, int)}
            drivers = {self.driver.get(b, (None,))[0] for b in ins}
            deps = {d for d in drivers if d in self.insts and not self.insts[d][1]['seq']}
            indeg[iname] = len(deps)
            for d in deps:
                users[d].append(iname)
        ready = [i for i in comb if indeg[i] == 0]
        order = []
        while ready:
            i = ready.pop()
            order.append(i)
            for u in users[i]:
                indeg[u] -= 1
                if indeg[u] == 0:
                    ready.append(u)
        self.loops = len(comb) - len(order)
        for iname in order:
            typ, cell, conn = self.insts[iname]
            for pn, (b, pin) in conn.items():
                if pin['dir'] != 'output' or not isinstance(b, int):
                    continue
                best = [-math.inf, -math.inf]
                bslew = [0.0, 0.0]
                for t in pin['timing']:
                    if not t['type'].startswith('combinational'):
                        continue
                    for rp in t['related']:
                        src = conn.get(rp)
                        if src is None or not isinstance(src[0], int) or src[0] not in arr:
                            continue
                        sb = src[0]
                        ld = self.load.get(b, 0)
                        for oe, tab, ttab in ((R, 'cell_rise', 'rise_transition'), (F, 'cell_fall', 'fall_transition')):
                            if tab not in t:
                                continue
                            if t['sense'] == 'positive_unate':
                                ies = [oe]
                            elif t['sense'] == 'negative_unate':
                                ies = [1 - oe]
                            else:
                                ies = [R, F]
                            for ie in ies:
                                kw = dict(slew=slew[sb][ie], load=ld)
                                at = arr[sb][ie] + t[tab].lookup(**kw)
                                sl = t[ttab].lookup(**kw) if ttab in t else slew[sb][ie]
                                bslew[oe] = max(bslew[oe], sl)
                                if at > best[oe]:
                                    best[oe] = at
                                    pred[(b, oe)] = (sb, ie, iname, f'{typ} {rp}->{pn}')
                                    kind.setdefault(b, ['in', 'in'])[oe] = kind[sb][ie]
                if best[R] > -math.inf or best[F] > -math.inf:
                    arr[b] = [x if x > -math.inf else 0.0 for x in best]
                    slew[b] = bslew
        self.arr, self.slew, self.pred, self.kind = arr, slew, pred, kind
        # endpoint checks
        ends = []
        for iname, (typ, cell, conn) in self.insts.items():
            for pn, (b, pin) in conn.items():
                if pin['dir'] == 'output' or not isinstance(b, int) or b not in arr:
                    continue
                for t in pin['timing']:
                    if t['type'] != 'setup_rising':
                        continue
                    for e, tab in ((R, 'rise_constraint'), (F, 'fall_constraint')):
                        if tab not in t:
                            continue
                        su = t[tab].lookup(slew=slew[b][e], rslew=a.clock_slew)
                        req = a.period - a.uncertainty - su
                        grp = ('reg' if kind[b][e] == 'reg' else 'in') + '2reg'
                        ends.append((req - arr[b][e], grp, f'{iname}/{pn}', typ, b, e, su))
        for b, label in self.po.items():
            if b in arr:
                for e in (R, F):
                    req = a.period - a.uncertainty - a.output_delay
                    grp = ('reg' if kind[b][e] == 'reg' else 'in') + '2out'
                    ends.append((req - arr[b][e], grp, f'<out> {label}', 'port', b, e, 0.0))
        ends.sort(key=lambda x: x[0])
        self.ends = ends

    def path(self, b, e):
        """Points from startpoint to endpoint: (net, edge, instance, arc description)."""
        pts = []
        while True:
            if (b, e) not in self.pred:
                pts.append((b, e, '<in>', f'input {self.pi.get(b, "?")}'))
                break
            sb, se, inst, desc = self.pred[(b, e)]
            pts.append((b, e, inst, desc))
            if sb is None:
                break
            b, e = sb, se
        return pts[::-1]

    def report(self):
        a = self.a
        out = []
        p = out.append
        area = sum(c['area'] for _, c, _ in self.insts.values())
        n_seq = sum(1 for _, c, _ in self.insts.values() if c['seq'])
        p(f'Timing of {a.top}: period {a.period:.0f} ps, uncertainty {a.uncertainty:.0f} ps, clock slew '
          f'{a.clock_slew:.0f} ps, input/output delay {a.input_delay:.0f}/{a.output_delay:.0f} ps, wire cap '
          f'{a.wire_cap} fF per sink')
        p(f'Instances {len(self.insts)} (sequential {n_seq}), liberty area {area:.1f} um2 (macros report 0)')
        if self.unknown:
            p('Cells with no liberty entry, ignored: ' + ', '.join(f'{k} x{v}' for k, v in sorted(self.unknown.items())))
        if self.loops:
            p(f'WARNING: {self.loops} combinational instances on loops were not timed')
        p('')
        p('| Group | Endpoints | Worst slack (ps) | Worst arrival + setup (ps) | Fmax (MHz) | Failing |')
        p('|---|---|---|---|---|---|')
        groups = defaultdict(list)
        ends = self.ends
        if a.through:
            # only paths that pass through a net whose name matches (start and end included)
            rx = re.compile(a.through)
            ends = [x for x in ends
                    if any(rx.search(str(self.names.get(nb, nb))) for nb, _, _, _ in self.path(x[4], x[5]))]
            p(f'Paths through nets matching `{a.through}` only: {len(ends)} endpoints')
            p('')
        for x in ends:
            groups[x[1]].append(x)
        for g in ('reg2reg', 'in2reg', 'reg2out', 'in2out'):
            xs = groups.get(g)
            if not xs:
                continue
            ws = xs[0][0]
            need = a.period - ws
            fmax = f'{1e6 / need:.0f}' if need > 0 else '-'   # a wire straight through has no delay
            p(f'| {g} | {len(xs)} | {ws:.1f} | {need:.1f} | {fmax} | {sum(1 for x in xs if x[0] < 0)} |')
        p('')
        shown = set()
        for g in ('reg2reg', 'in2reg', 'reg2out', 'in2out'):
            k = 0
            for x in groups.get(g, []):
                if k >= (a.paths if g == 'reg2reg' else a.paths_other):
                    break
                slack, grp, end, typ, b, e, su = x
                if end in shown:
                    continue
                shown.add(end)
                k += 1
                self.report_path(p, slack, grp, end, typ, b, e, su)
        return '\n'.join(out)

    def report_path(self, p, slack, grp, end, typ, b, e, su):
        pts = self.path(b, e)
        start = pts[0]
        p(f'### {grp}: slack {slack:.1f} ps, endpoint {end} ({typ}), setup {su:.1f} ps')
        p('')
        p('| Net | Edge | Through | Fanout | Load (fF) | Slew (ps) | Delay (ps) | Arrival (ps) |')
        p('|---|---|---|---|---|---|---|---|')
        prev = 0.0
        for nb, ne, inst, desc in pts:
            at = self.arr[nb][ne]
            p(f'| {self.names.get(nb, nb)} | {"RF"[ne]} | {desc} | {len(self.sinks.get(nb, []))} | '
              f'{self.load.get(nb, 0):.2f} | {self.slew[nb][ne]:.1f} | {at - prev:.1f} | {at:.1f} |')
            prev = at
        p(f'\nLogic levels {len(pts) - 1}, data arrival {self.arr[b][e]:.1f} ps, required '
          f'{self.a.period - self.a.uncertainty - su:.1f} ps.\n')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--netlist', required=True)
    ap.add_argument('--top', required=True)
    ap.add_argument('--lib', nargs='+', default=[])
    ap.add_argument('--sram-lib', nargs='*', default=[])
    ap.add_argument('--clock', default='clk_i')
    ap.add_argument('--period', type=float, default=1000.0)
    ap.add_argument('--uncertainty', type=float, default=0.0)
    ap.add_argument('--clock-slew', type=float, default=20.0)
    ap.add_argument('--input-delay', type=float, default=0.0)
    ap.add_argument('--input-slew', type=float, default=20.0)
    ap.add_argument('--output-delay', type=float, default=0.0)
    ap.add_argument('--output-load', type=float, default=1.0)
    ap.add_argument('--wire-cap', type=float, default=0.0)
    ap.add_argument('--paths', type=int, default=5)
    ap.add_argument('--paths-other', type=int, default=1)
    ap.add_argument('--through', default='', help='report only paths through a net matching this regex')
    a = ap.parse_args(argv)
    s = Sta(a)
    s.run()
    print(s.report())


if __name__ == '__main__':
    main()
