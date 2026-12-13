#!/usr/bin/env python3
"""Buffer trees for high-fanout nets in a flat Yosys JSON netlist, for MAPPER=yosys in run.sh.

In the ABC flow, ABC's `buffer` command does this. Without it, one gate driving hundreds of pins
(a mux select, a context index) would be timed against the whole load. This gives every net with
more than --fanout sink pins a tree of buffers, each driving at most --fanout pins. The clock is
left alone, since sta.py takes an ideal clock.

  buftree.py --netlist in.json --out out.json --top gmt_pe --buf BUFx4_ASAP7_6t_R \\
             --lib <liberty>... --sram-lib <liberty>...
"""
import argparse, json, os, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sta import Lib, find_pin  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--netlist', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--top', required=True)
    ap.add_argument('--buf', required=True, help='buffer cell, with pins A and Y')
    ap.add_argument('--fanout', type=int, default=8)
    ap.add_argument('--clock', default='clk_i')
    ap.add_argument('--lib', nargs='+', default=[])
    ap.add_argument('--sram-lib', nargs='*', default=[])
    a = ap.parse_args(argv)

    cells = {}
    for path in a.lib + a.sram_lib:
        cells.update(Lib(path).cells)
    if a.buf not in cells:
        sys.exit(f'buftree: {a.buf} is not in the liberty files')
    nl = json.load(open(a.netlist))
    mod = nl['modules'][a.top]

    top = 0
    for p in mod['ports'].values():
        top = max([top] + [b for b in p['bits'] if isinstance(b, int)])
    for n in mod['netnames'].values():
        top = max([top] + [b for b in n['bits'] if isinstance(b, int)])

    sinks = defaultdict(list)          # net -> [(cell, port, bit index)]
    for cname, c in mod['cells'].items():
        cell = cells.get(c['type'])
        if cell is None:
            continue
        for port, bits in c['connections'].items():
            for k, b in enumerate(bits):
                if not isinstance(b, int):
                    continue
                pin = find_pin(cell, port, k, len(bits))
                if pin is not None and pin['dir'] != 'output':
                    sinks[b].append((cname, port, k))
    clock = set(mod['ports'].get(a.clock, {}).get('bits', []))

    nbuf = 0
    levels = defaultdict(int)
    for net, pins in list(sinks.items()):
        if net in clock or len(pins) <= a.fanout:
            continue
        depth = 0
        while len(pins) > a.fanout:
            depth += 1
            nxt = []
            for i in range(0, len(pins), a.fanout):
                top += 1
                name = f'$buftree${nbuf}'
                nbuf += 1
                mod['cells'][name] = {'hide_name': 1, 'type': a.buf, 'parameters': {}, 'attributes': {},
                                      'port_directions': {'A': 'input', 'Y': 'output'},
                                      'connections': {'A': [net], 'Y': [top]}}
                mod['netnames'][f'{name}_y'] = {'hide_name': 1, 'bits': [top], 'attributes': {}}
                for cn, port, k in pins[i:i + a.fanout]:
                    mod['cells'][cn]['connections'][port][k] = top
                nxt.append((name, 'A', 0))
            pins = nxt
        levels[depth] += 1

    json.dump(nl, open(a.out, 'w'))
    print(f'buftree: {nbuf} {a.buf} added on {sum(levels.values())} nets with fanout over {a.fanout}; '
          f'nets by tree depth {dict(sorted(levels.items()))}')


if __name__ == '__main__':
    main()
