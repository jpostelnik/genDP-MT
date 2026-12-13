#!/usr/bin/env python3
"""Checks for syn/asap7/sta.py on hand-built netlists, against numbers read from the liberty files.

    python3 syn/asap7/test_sta.py <dir with ASAP7 RVT TT .lib files> <asap7_sram_0p0 checkout>
"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sta

LIBDIR, SRAM = sys.argv[1], sys.argv[2]
LIBS = [f'{LIBDIR}/asap7sc6t_{k}_RVT_TT_nldm_211010.lib' for k in ('SEQ', 'INVBUF')]
SRAMLIB = f'{SRAM}/generated/LIB/srambank_128x4x32_6t122.lib'
fails = 0


def check(name, got, want, tol=1e-3):
    global fails
    ok = abs(got - want) <= tol
    fails += 0 if ok else 1
    print('ok  ' if ok else 'FAIL', f'{name}: got {got:.4f} want {want:.4f}')


def netlist(cells, ports):
    """cells: name -> (type, {port: [bits]}); ports: name -> (direction, [bits])."""
    mod = dict(ports={n: dict(direction=d, bits=b) for n, (d, b) in ports.items()},
               cells={n: dict(type=t, connections=c) for n, (t, c) in cells.items()},
               netnames={f'n{b}': dict(bits=[b], hide_name=0) for _, (_, c) in cells.items() for bs in c.values() for b in bs})
    f = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
    json.dump(dict(modules=dict(t=mod)), f)
    f.close()
    return f.name


def run(path, *extra):
    a = sta.argparse.Namespace(netlist=path, top='t', lib=LIBS, sram_lib=[SRAMLIB], clock='clk', period=1000.0,
                               uncertainty=0.0, clock_slew=20.0, input_delay=0.0, input_slew=20.0, output_delay=0.0,
                               output_load=1.44, wire_cap=0.0, paths=1, paths_other=1)
    for k, v in extra:
        setattr(a, k, v)
    s = sta.Sta(a)
    s.run()
    return s


INV = 'INVx1_ASAP7_6t_R'
DFF = 'DFFHQNx1_ASAP7_6t_R'

# 1. One inverter on a table grid point: input slew 20 ps, load 1.44 fF. INVx1 cell_rise row 20 ps,
#    column 1.44 fF reads 18.421 ps in asap7sc6t_INVBUF_RVT_TT_nldm_211010.lib.
p = netlist({'u1': (INV, dict(A=[2], Y=[3]))}, dict(a=('input', [2]), y=('output', [3])))
s = run(p)
check('INVx1 rise at grid point (20 ps, 1.44 fF)', s.arr[3][0], 18.421)
# 2. Halfway between load columns 0.72 and 1.44: (13.732 + 18.421) / 2
s = run(p, ('output_load', 1.08))
check('INVx1 rise, linear between load columns', s.arr[3][0], (13.732 + 18.421) / 2)

# 3. Two inverters: the second stage's rise comes from the first stage's fall (negative unate)
p = netlist({'u1': (INV, dict(A=[2], Y=[3])), 'u2': (INV, dict(A=[3], Y=[4]))}, dict(a=('input', [2]), y=('output', [4])))
s = run(p)
inv = s.cells[INV]['pins']['Y']['timing'][0]
cin = s.cells[INV]['pins']['A']['cap']
f1 = inv['cell_fall'].lookup(slew=20.0, load=cin)
fs1 = inv['fall_transition'].lookup(slew=20.0, load=cin)
check('INV-INV rise = fall of stage 1 + rise of stage 2', s.arr[4][0], f1 + inv['cell_rise'].lookup(slew=fs1, load=1.44))
check('stage 1 load is the stage 2 input cap', s.load[3], cin)

# 4. Flop to inverter to flop: reg2reg, launch from CLK->QN, setup from the D pin table
p = netlist({'f1': (DFF, dict(CLK=[1], D=[5], QN=[2])), 'u1': (INV, dict(A=[2], Y=[3])),
             'f2': (DFF, dict(CLK=[1], D=[3], QN=[4]))},
            dict(clk=('input', [1]), d=('input', [5]), q=('output', [4])))
s = run(p)
ff = s.cells[DFF]
launch = [t for t in ff['pins']['QN']['timing'] if t['type'] == 'rising_edge'][0]
q_fall = launch['cell_fall'].lookup(slew=20.0, load=cin)
q_fs = launch['fall_transition'].lookup(slew=20.0, load=cin)
d_rise = q_fall + inv['cell_rise'].lookup(slew=q_fs, load=ff['pins']['D']['cap'])
check('flop launch then inverter, D rise arrival', s.arr[3][0], d_rise)
rr = [x for x in s.ends if x[2] == 'f2/D' and x[5] == 0][0]
setup = [t for t in ff['pins']['D']['timing'] if t['type'] == 'setup_rising'][0]
su = setup['rise_constraint'].lookup(slew=s.slew[3][0], rslew=20.0)
check('reg2reg slack = period - arrival - setup', rr[0], 1000.0 - d_rise - su)
print('ok  ' if rr[1] == 'reg2reg' else 'FAIL', 'path group', rr[1])
fails += rr[1] != 'reg2reg'

# 5. SRAM macro liberty units. dataout cell_rise row 20, column 23.04 reads 119.7467, written in ps
#    and fF although the file declares ns and pF. banksel setup_rising fall_constraint row 0.02 ns,
#    column 0.001 ns reads 0.0498438 ns. banksel capacitance 0.000318915 pF.
m = s.cells['srambank_128x4x32_6t122']['pins']
dout = [t for t in m['dataout[0]']['timing'] if t['related'] == ['clk']][0]
print('ok  ' if s.cells['srambank_128x4x32_6t122']['seq'] else 'FAIL', 'SRAM macro is clocked although its arc says combinational')
fails += not s.cells['srambank_128x4x32_6t122']['seq']
check('SRAM clk->dataout at (20 ps, 23.04 fF), in ps', dout['cell_rise'].lookup(slew=20.0, load=23.04), 119.7467)
bs = [t for t in m['banksel']['timing'] if t['type'] == 'setup_rising'][0]
check('SRAM banksel setup at (20 ps, 1 ps), ns read as ps', bs['fall_constraint'].lookup(slew=20.0, rslew=1.0), 49.8438)
check('SRAM banksel capacitance, pF read as fF', m['banksel']['cap'], 0.318915, 1e-6)

# 6. Macro to inverter to flop: the macro launches on clk although its arc is written as combinational
M = 'srambank_128x4x32_6t122'
p = netlist({'m1': (M, dict(clk=[1], ADDRESS=[20] * 9, wd=[21] * 32, banksel=[22], read=[22], write=[23],
                             dataout=[10] + ['x'] * 31)),
             'u1': (INV, dict(A=[10], Y=[3])), 'f2': (DFF, dict(CLK=[1], D=[3], QN=[4]))},
            dict(clk=('input', [1]), a=('input', [20]), d=('input', [21]), s=('input', [22]), w=('input', [23]),
                 q=('output', [4])))
s = run(p)
m_fall = dout['cell_fall'].lookup(slew=20.0, load=cin)
m_fs = dout['fall_transition'].lookup(slew=20.0, load=cin)
check('macro launch then inverter, D rise arrival', s.arr[3][0], m_fall + inv['cell_rise'].lookup(slew=m_fs, load=ff['pins']['D']['cap']))
grp = [x for x in s.ends if x[2] == 'f2/D'][0][1]
print('ok  ' if grp == 'reg2reg' else 'FAIL', 'macro-launched path group', grp)
fails += grp != 'reg2reg'
ends = {x[2] for x in s.ends}
print('ok  ' if 'm1/banksel' in ends and 'm1/ADDRESS[0]' in ends else 'FAIL', 'macro inputs are setup endpoints')
fails += not ('m1/banksel' in ends and 'm1/ADDRESS[0]' in ends)
print('sta checks failed:', fails)
sys.exit(1 if fails else 0)
