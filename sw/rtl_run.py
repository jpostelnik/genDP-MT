#!/usr/bin/env python3
"""Run scenarios on the Verilated RTL."""
import glob, os, re, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def simbin(n_pe, n_ctx=2, trace=False):
    """GMT_VAR and GMT_DEFS in the environment select a parameter variant: see sw/test_params.py."""
    var, defs = os.environ.get('GMT_VAR', ''), os.environ.get('GMT_DEFS', '')
    cov = os.environ.get('GMT_COVERAGE') == '1'
    p = f'{ROOT}/build/pe{n_pe}c{n_ctx}{"t" if trace else ""}{"cov" if cov else ""}{var}/Vgmt_top'
    # make on macOS compares whole seconds, so an edit just after a build would keep the old binary
    srcs = glob.glob(f'{ROOT}/rtl/*') + [f'{ROOT}/tb/tb_top.cpp']
    if os.path.exists(p) and os.stat(p).st_mtime_ns <= max(os.stat(f).st_mtime_ns for f in srcs):
        os.remove(p)
    cmd = ['make', '-C', ROOT, 'sim', f'PE={n_pe}', f'CTX={n_ctx}', f'VAR={var}', f'DEFS={defs}', f'COVERAGE={int(cov)}'] + (['TRACE=-DGMT_TRACE'] if trace else [])
    subprocess.run(cmd, check=True, capture_output=True)
    return p


def run(mem, n_pe, script, dumps=(), n_ctx=None, timeout=1800, extra=(), trace=False):
    """mem: bytearray of memory image. script: scenario lines. dumps: (addr, len). Returns (rc, out, dict)."""
    n_ctx = n_ctx or int(os.environ.get('GMT_CTX', '2'))
    with tempfile.TemporaryDirectory() as td:
        mf = f'{td}/mem.bin'
        open(mf, 'wb').write(bytes(mem))
        sc = [f'mem 0 {mf}'] + list(script)
        for i, (a, n) in enumerate(dumps):
            sc.append(f'dump {a:x} {n:x} {td}/d{i}.bin')
        sf = f'{td}/s.txt'
        open(sf, 'w').write('\n'.join(sc) + '\n')
        # GMT_SIMARGS passes plusargs through, for example random initial state:
        # GMT_SIMARGS='+verilator+rand+reset+2 +verilator+seed+7'
        sim_args = os.environ.get('GMT_SIMARGS', '').split()
        run_env = os.environ.copy()
        if run_env.get('GMT_COVERAGE') == '1':
            # The full regression sorts samples by *elaborated simulator* and test category.
            # Keep GMT_COV_DIR for backwards compatibility with run_coverage.sh.
            if run_env.get('GMT_COV_ROOT'):
                var = run_env.get('GMT_VAR', '')
                category = run_env.get('GMT_COV_CATEGORY', 'uncategorized')
                if not re.fullmatch(r'[A-Za-z0-9_-]*', var) or not re.fullmatch(r'[A-Za-z0-9_-]+', category):
                    raise ValueError('Unsafe coverage variant or category name')
                config = f'pe{n_pe}c{n_ctx}{"t" if trace else ""}cov{var}'
                cov_dir = os.path.join(run_env['GMT_COV_ROOT'], config, category)
            else:
                cov_dir = run_env.get('GMT_COV_DIR', f'{ROOT}/build/coverage/raw')
            cov_dir = os.path.abspath(cov_dir)
            os.makedirs(cov_dir, exist_ok=True)
            # mkstemp guarantees uniqueness, including simultaneous test processes.
            fd, cov_path = tempfile.mkstemp(prefix=f'pe{n_pe}c{n_ctx}_', suffix='.dat', dir=cov_dir)
            os.close(fd)
            os.unlink(cov_path)  # Verilator writes the file when the simulator exits.
            run_env['GMT_COV_FILE'] = cov_path
        r = subprocess.run([simbin(n_pe, n_ctx, trace), sf, *extra, *sim_args],
                           capture_output=True, text=True, timeout=timeout, env=run_env)
        out = r.stdout + r.stderr
        res = {}
        for i, (a, n) in enumerate(dumps):
            if os.path.exists(f'{td}/d{i}.bin'):
                res[a] = open(f'{td}/d{i}.bin', 'rb').read()
    return r.returncode, out, res
