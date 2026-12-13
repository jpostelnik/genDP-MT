#!/usr/bin/env python3
"""Dynamic control-slot mix per PE from a GenDP -DPROFILE trace.

Each PE runs 2 control slots per cycle. For every slot-cycle, classify what it did:
  move-data   : Move of data (registers, SPM, ports, buffers)
  move-instr  : Move of a compute instruction (instruction port / compute instruction buffer)
  set-PC      : start a compute block
  branch/jump : control flow
  addr-arith  : add/sub/addi on address registers, li (Store imm)
  no-op       : explicit No-op (padding in the static schedule)
  wait        : halted, waiting for the next round
Compute: a CU-cycle counts as "issued" when comp_PC advanced (the instruction was not a halt).
usage: mix.py trace.txt
"""
import re, sys, collections
ctrl = collections.Counter(); comp_adv = collections.Counter(); comp_tot = collections.Counter()
last_cpc = {}
for line in open(sys.argv[1]):
    if not line.startswith('PE['):
        continue
    pe = int(line[3:line.index(']')])
    if '\tcomp_PC = ' in line:
        c = int(line.split('comp_PC = ')[1].split('\t')[0])
        comp_tot[pe] += 1
        if pe in last_cpc and c != last_cpc[pe]:
            comp_adv[pe] += 1
        last_cpc[pe] = c
        continue
    for seg in line.rstrip('\n').split('\tPC = ')[1:]:
        txt = seg.split('\t', 1)[1] if '\t' in seg else ''
        w = txt.split(' ')[0]
        if w == 'Move':
            k = 'move-instr' if 'instruction' in txt else 'move-data'
        elif w.startswith('No-op'): k = 'no-op'
        elif w.startswith('wait'): k = 'wait'
        elif w in ('bne', 'beq', 'bge', 'blt', 'jump'): k = 'branch/jump'
        elif w == 'set': k = 'set-PC'
        elif w in ('Store', 'add', 'sub', 'addi'): k = 'addr-arith'
        else: k = 'other:' + w
        ctrl[(pe, k)] += 1
pes = sorted({p for p, _ in ctrl})
kinds = ['move-data', 'move-instr', 'set-PC', 'branch/jump', 'addr-arith', 'no-op', 'wait']
kinds += sorted({k for _, k in ctrl if k not in kinds})
print('control slot-cycles, % of all slot-cycles (2 per PE per cycle)')
print('PE  ' + ''.join(f'{k:>12}' for k in kinds))
for p in pes:
    tot = sum(ctrl[(p, k)] for k in kinds)
    print(f'{p:<4}' + ''.join(f'{100*ctrl[(p,k)]/tot:>11.1f}%' for k in kinds))
tot = sum(ctrl.values())
print('all ' + ''.join(f'{100*sum(ctrl[(p,k)] for p in pes)/tot:>11.1f}%' for k in kinds))
print('\ncompute: % of cycles the CU pair issued a non-halt instruction')
for p in pes:
    print(f'PE{p}: {100*comp_adv[p]/max(1,comp_tot[p]):.1f}%  ({comp_adv[p]} of {comp_tot[p]})')
