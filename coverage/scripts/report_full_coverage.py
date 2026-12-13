#!/usr/bin/env python3
"""Create a Verilator coverage report for every elaborated hardware build, then one per hardware
configuration that merges its trace and non-trace builds.

Trace builds (the t in pe4c2tcov) differ from pe4c2cov only by GMT_TRACE print code, so they are the
same hardware. The random-program and RTL-vs-ISS tests run only on trace builds, so a configuration's
real coverage is the union of the two. Builds with different parameters are never merged.
"""
import argparse
import csv
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).parent))
from report_coverage import annotate, run  # noqa: E402

METRIC = re.compile(r'^\s*(line|branch)\s*:\s*([0-9.]+)%\s*\(\s*(\d+)\s*/\s*(\d+)\s*\)', re.M)
BUILD = re.compile(r'^(pe\d+c\d+)(t?)cov(.*)$')


def metrics(dat: Path):
    p = subprocess.run(['verilator_coverage', str(dat)], text=True, capture_output=True, check=True)
    return {k: (pct, int(hit), int(total)) for k, pct, hit, total in METRIC.findall(p.stdout)}


def row(name, categories, dat, root):
    m = metrics(dat)
    def field(kind, n):
        return m.get(kind, ('', '', ''))[n]
    return dict(configuration=name, categories=';'.join(categories),
                line_percent=field('line', 0), line_covered=field('line', 1), line_total=field('line', 2),
                branch_percent=field('branch', 0), branch_covered=field('branch', 1), branch_total=field('branch', 2),
                report=str(dat.relative_to(root)))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root', type=Path, help='Output directory from run_full_coverage.sh')
    args = ap.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        ap.error(f'Not a directory: {root}')
    configs = [p for p in sorted(root.iterdir()) if p.is_dir() and BUILD.match(p.name)
               and any(p.glob('*/*.dat'))]
    if not configs:
        ap.error(f'No per-configuration coverage samples found under {root}')

    rows, groups = [], {}
    for config in configs:
        categories = sorted(p.name for p in config.iterdir()
                            if p.is_dir() and p.name != 'report' and any(p.glob('*.dat')))
        print(f'\n=== {config.name}: {", ".join(categories)} ===', flush=True)
        subprocess.run([sys.executable, str(Path(__file__).with_name('report_coverage.py')), str(config)], check=True)
        dat = config / 'report' / 'combined.dat'
        rows.append(row(config.name, categories, dat, root))
        hw, _, var = BUILD.match(config.name).groups()
        groups.setdefault(f'{hw}{var}', []).append((config.name, categories, dat))

    # One merged report per hardware configuration that has both a trace and a non-trace build.
    merged_rows = []
    for hw, builds in sorted(groups.items()):
        if len(builds) < 2:
            continue
        out = root / 'merged' / hw
        out.mkdir(parents=True, exist_ok=True)
        dat = out / 'combined.dat'
        print(f'\n=== {hw}: merging {", ".join(b[0] for b in builds)} ===', flush=True)
        run(['verilator_coverage', '--write', dat, *[b[2] for b in builds]])
        annotate(dat, out / 'annotated')
        cats = sorted({c for b in builds for c in b[1]})
        merged_rows.append(row(f'{hw} (merged)', cats, dat, root))

    out = root / 'coverage_summary.csv'
    with out.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(merged_rows + rows)
    print('\n=== Per-configuration summary ===')
    print(f'{"Configuration":<24} {"Line":>9} {"Branch":>9}  Test categories')
    for r in merged_rows + rows:
        print(f'{r["configuration"]:<24} {r["line_percent"]:>8}% {r["branch_percent"]:>8}%  {r["categories"]}')
    print(f'\nSummary CSV: {out}')
    print('Per build: <root>/<build>/report/{annotated/,uncovered.txt}')
    print('Merged trace + non-trace: <root>/merged/<configuration>/{annotated/,uncovered.txt}')


if __name__ == '__main__':
    main()
