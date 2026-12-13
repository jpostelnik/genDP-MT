#!/usr/bin/env python3
"""Summarize Genus runs of genus_block.tcl or genus_chip.tcl: worst slack per cost group, the period
it implies, the worst path, area, and macro counts (docs/synth-tsmcn22.md).

usage: flow/summarize_runs.py <run_dir> [...]     (each run_dir holds genus.log and out/)
Min period = target period - worst slack, so it carries the flow's 5% setup uncertainty (5% of the
target, not of the result).
"""
import re, sys, os, glob

def first_path(rpt):
    if not os.path.exists(rpt):
        return None
    txt = open(rpt).read()
    m = re.search(r'Path 1: (MET|VIOLATED) \((-?\d+) ps\)[^\n]*', txt)
    if not m:
        return 'none'
    sp = re.search(r'Startpoint: \([RF]\) (\S+)', txt[m.end():])
    ep = re.search(r'Endpoint: \([RF]\) (\S+)', txt[m.end():])
    return int(m.group(2)), sp.group(1) if sp else '?', ep.group(1) if ep else '?'

for run in sys.argv[1:]:
    log = os.path.join(run, 'genus.log')
    info = re.search(r"INFO: block '(\w+)' defines=\{([^}]*)\} period=([\d.]+) ns", open(log).read()) if os.path.exists(log) else None
    if not info:
        print(f'{run}: no INFO line'); continue
    top, defs, period = info.group(1), info.group(2), float(info.group(3))
    T = period * 1000
    print(f'== {os.path.basename(run.rstrip("/"))}: {top} {{{defs}}} target {T:.0f} ps')
    for stage in ('map', 'opt'):
        worst = None
        for cg in ('I2C', 'C2C', 'C2O', 'I2O'):
            r = first_path(os.path.join(run, 'out', f'{top}_{stage}_timing_{cg}.rpt'))
            if r is None:
                continue
            if r == 'none':
                print(f'   {stage} {cg}: no paths'); continue
            slack, sp, ep = r
            mp = T - slack
            tag = ''
            if cg in ('I2C', 'C2C') and (worst is None or mp > worst[0]):
                worst = (mp, cg)
            print(f'   {stage} {cg}: slack {slack:6d} ps -> min period {mp:6.0f} ps ({1e6/mp:5.0f} MHz)   {sp} -> {ep}')
        if worst:
            print(f'   {stage} CLOCK (worst into a register, {worst[1]}): {worst[0]:.0f} ps, {1e6/worst[0]:.0f} MHz')
    area = os.path.join(run, 'out', f'{top}_opt_area.rpt')
    if os.path.exists(area):
        # top row: "<top> [module] <cells> <cell area> <net area> <total>"
        m = re.search(rf'^{top}\s+(?:\S+\s+)??(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*$', open(area).read(), re.M)
        if m:
            print(f'   area: {int(m.group(1))} cells, cell {float(m.group(2)):.0f} um2, total {float(m.group(4)):.0f} um2')
    gates = os.path.join(run, 'out', f'{top}_opt_gates.rpt')
    if os.path.exists(gates):
        macs = [x for x in re.findall(r'^(gmt_(?:rf|sp)\S+)\s+(\d+)\s+([\d.]+)', open(gates).read(), re.M)
                if not re.search(r'_(ssg|tt|ffg)_', x[0])]   # skip the per-library summary rows
        if macs:
            print('   macros: ' + ', '.join(f'{n} x{c}' for n, c, _ in macs))
