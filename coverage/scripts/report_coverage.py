#!/usr/bin/env python3
"""Merge Verilator line coverage by category, annotate Verilog sources, and list lines never executed."""
import argparse
from pathlib import Path
import re
import subprocess

# With --annotate-min 1, verilator_coverage prefixes a line with % when every point on it has count 0
# and with ~ when some points on it ran and others did not.
UNHIT = re.compile(r'^([%~])(\d+)\s(.*)$')


def run(args):
    print('+', ' '.join(map(str, args)), flush=True)
    subprocess.run([str(x) for x in args], check=True)


def annotate(merged: Path, out: Path):
    """Annotate sources so that only never-executed points are flagged, and write out/../uncovered.txt."""
    run(['verilator_coverage', '--annotate-min', '1', '--annotate', out, merged])
    rows = []
    for src in sorted(out.glob('*.sv')):
        for n, text in enumerate(src.read_text().splitlines(), 1):
            m = UNHIT.match(text)
            if m:
                kind = 'never' if m.group(1) == '%' else 'partly'
                rows.append(f'{src.name}:{n}: {kind:6} {m.group(3).strip()}')
    listing = out.parent / 'uncovered.txt'
    listing.write_text(''.join(r + '\n' for r in rows))
    print(f'{len(rows)} lines with unexecuted code: {listing}')
    return listing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='One configuration folder created by run_full_coverage.sh')
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        parser.error(f'Not a directory: {root}')
    categories = {}
    for child in sorted(root.iterdir()):
        if child.is_dir() and child.name != 'report':
            samples = sorted(child.glob('*.dat'))
            if samples:
                categories[child.name] = samples
    if not categories:
        parser.error(f'No coverage data found under {root}')
    report = root / 'report'
    report.mkdir(exist_ok=True)
    all_samples = []
    for name, samples in categories.items():
        print(f'{name}: {len(samples)} scenario files', flush=True)
        run(['verilator_coverage', '--write', report / f'{name}.dat', *samples])
        all_samples.extend(samples)
    merged = report / 'combined.dat'
    run(['verilator_coverage', '--write', merged, *all_samples])
    annotate(merged, report / 'annotated')
    print('\n=== Combined coverage summary ===', flush=True)
    run(['verilator_coverage', merged])
    print(f'\nMerged: {merged}')
    print(f'Annotated source: {report / "annotated"} (% = never executed, ~ = partly executed)')


if __name__ == '__main__':
    main()
