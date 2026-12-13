#!/usr/bin/env python3
"""Build an index of every run in ../runs.log (written by eval/run): number, start, end, duration, exit, description,
full-output log file. Writes runs_index.csv and runs_index.md. Nothing is typed in by hand.

End lines from RUN 0062 on carry their run number ("[RUN NNNN]"). Earlier end lines don't; they are matched to the
run whose start time + reported duration equals the end time (within 2 s); if several fit (runs starting in
the same second), the earliest-started still-open run is taken, since runs.log is otherwise in order. This matters for RUN 0058-0061, which
overlapped and whose end lines are out of order in runs.log. A run with no end line (killed or interrupted) is
listed as 'no end line'.
"""
import re, csv, datetime as dt

runs, ends = {}, []
cur = None
for line in open('../runs.log'):
    m = re.match(r'===== RUN (\d+): (.*) =====', line)
    if m:
        cur = m.group(1); runs[cur] = dict(n=cur, desc=m.group(2)); continue
    m = re.match(r'start:\s+(\S+ \S+)', line)
    if m and cur: runs[cur]['start'] = m.group(1); continue
    m = re.match(r'output:\s+(\S+)', line)
    if m and cur: runs[cur]['log'] = m.group(1).replace('/mnt/r/code/570/eval/', ''); continue
    m = re.match(r'end:\s+(\S+ \S+)\s+\((\d+) s\)(?:\s+\[RUN (\d+)\])?', line)
    if m: ends.append(dict(end=m.group(1), dur=int(m.group(2)), tag=m.group(3), exit=None)); continue
    m = re.match(r'exit:\s+(\S+)', line)
    if m and ends: ends[-1]['exit'] = m.group(1)

T = lambda s: dt.datetime.strptime(s, '%Y-%m-%d %H:%M:%S')
for e in ends:
    if e['tag']:
        k = e['tag']
    else:
        cand = [k for k, r in runs.items() if 'start' in r and 'end' not in r and
                abs((T(r['start']) + dt.timedelta(seconds=e['dur']) - T(e['end'])).total_seconds()) <= 2]
        # several runs can start in the same second with 0-1 s durations: take the earliest-started open run that fits
        k = min(cand, key=lambda c: T(runs[c]['start'])) if cand else None
        if k is None:
            print('UNMATCHED end line', e); continue
    runs[k].update(end=e['end'], dur=e['dur'], exit=e['exit'])

cols = ['n', 'start', 'end', 'dur', 'exit', 'desc', 'log']
with open('runs_index.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['run', 'start', 'end', 'seconds', 'exit', 'description', 'full_output_log'])
    for r in runs.values():
        w.writerow([r.get(c, '') for c in cols])
with open('runs_index.md', 'w') as f:
    f.write('| run | start | seconds | exit | description | full output |\n|---|---|---|---|---|---|\n')
    for r in runs.values():
        ex = r.get('exit', 'no end line (killed/interrupted)')
        f.write(f"| {r['n']} | {r.get('start', '')} | {r.get('dur', '')} | {ex} | {r['desc']} | `{r.get('log', '')}` |\n")
print(f'{len(runs)} runs indexed; {sum(1 for r in runs.values() if "exit" not in r)} without an end line; '
      f'non-zero exits: {[r["n"] for r in runs.values() if r.get("exit") not in (None, "0")]}')
