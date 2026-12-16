#!/usr/bin/env python3
"""Run one ngspice evaluation of the piezo front end and return metrics.

This is the unit of work that every compute node runs: one design point
at one process/temperature corner, one ngspice process, one core.

    python3 sim/run_sim.py rd=3.3k vcc=4 temp=85 idss1=200u ...

prints the metrics as JSON. Anything not given takes its value from
circuit/params_default.sp.
"""
import json, math, os, re, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPICE_SUFFIX = {'T': 1e12, 'G': 1e9, 'MEG': 1e6, 'K': 1e3, 'M': 1e-3,
                'U': 1e-6, 'N': 1e-9, 'P': 1e-12, 'F': 1e-15}


def spice_num(s):
    """'2.2k' -> 2200.0, '1Meg' -> 1e6, '385u' -> 3.85e-4."""
    m = re.fullmatch(r'\s*([-+]?[\d.]+(?:[eE][-+]?\d+)?)\s*([a-zA-Z]*)\s*', str(s))
    if not m:
        raise ValueError(f'not a number: {s!r}')
    val, suf = float(m.group(1)), m.group(2).upper()
    for k in ('MEG', 'T', 'G', 'K', 'M', 'U', 'N', 'P', 'F'):
        if suf.startswith(k):
            return val * SPICE_SUFFIX[k]
    return val


def default_params():
    """Read every '.param name = value' from circuit/params_default.sp."""
    out = {}
    with open(os.path.join(ROOT, 'circuit', 'params_default.sp')) as f:
        for line in f:
            line = line.split(';')[0].strip()
            if not line.lower().startswith('.param'):
                continue
            for name, val in re.findall(r'(\w+)\s*=\s*([^\s]+)', line[6:]):
                out[name] = spice_num(val)
    return out


def run(params, temp_c=25.0, keep_dir=None, timeout=60):
    """Simulate one point. Returns a dict of metrics (SI units)."""
    p = default_params()
    p.update({k: float(v) for k, v in params.items()})
    work = keep_dir or tempfile.mkdtemp(prefix='pzsim_')
    os.makedirs(work, exist_ok=True)
    try:
        return _run(p, temp_c, work, timeout)
    finally:
        if not keep_dir:
            shutil.rmtree(work, ignore_errors=True)


def _run(p, temp_c, work, timeout):
    pfile = os.path.join(work, 'params.sp')
    with open(pfile, 'w') as f:
        f.write('* written by sim/run_sim.py\n')
        for k, v in sorted(p.items()):
            f.write(f'.param {k} = {v:.9g}\n')
    with open(os.path.join(ROOT, 'sim', 'tb_frontend.sp')) as f:
        tb = f.read()
    tb = (tb.replace('PARAMS_FILE', pfile).replace('OUTDIR', work)
            .replace('TEMP_C', f'{temp_c:g}'))
    tbfile = os.path.join(work, 'tb.sp')
    with open(tbfile, 'w') as f:
        f.write(tb)
    t0 = time.time()
    proc = subprocess.run(['ngspice', '-b', tbfile], cwd=ROOT, capture_output=True,
                          text=True, timeout=timeout)
    log = proc.stdout + proc.stderr
    with open(os.path.join(work, 'ngspice.log'), 'w') as f:
        f.write(log)
    m = {'sim_seconds': time.time() - t0}
    for name, val in re.findall(r'^RESULT (\w+) (\S+)\s*$', log, re.M):
        m[name] = float(val)
    thd = re.search(r'THD:\s*([\d.eE+-]+)\s*%', log)
    if thd:
        m['thd_pct'] = float(thd.group(1))
    # spot noise density at 1 kHz, log-interpolated from the spectrum file
    try:
        rows = [list(map(float, l.split())) for l in open(os.path.join(work, 'out_noise.txt'))]
        fr = [r[0] for r in rows]; en = [r[1] for r in rows]
        for i in range(len(fr) - 1):
            if fr[i] <= 1e3 <= fr[i + 1]:
                t = (math.log(1e3) - math.log(fr[i])) / (math.log(fr[i + 1]) - math.log(fr[i]))
                m['en_1k_nV'] = 1e9 * math.exp(math.log(en[i]) + t * (math.log(en[i + 1]) - math.log(en[i])))
                break
    except OSError:
        pass
    # derived figures of merit
    if 'vds_min' in m and 'vgs1' in m:
        vto = max(p['vto1'], p['vto2'])           # the channel that pinches last
        m['vds_margin'] = m['vds_min'] - (m['vgs1'] - vto)   # VDS - VDSsat
    if 'isup' in m:
        m['power_mW'] = 1e3 * p['vcc'] * m['isup']
    need = ['gain_db', 'noise_in_uVrms', 'vds_margin', 'thd_pct', 'power_mW']
    m['ok'] = proc.returncode == 0 and all(k in m and math.isfinite(m[k]) for k in need)
    return m


if __name__ == '__main__':
    args = dict(a.split('=', 1) for a in sys.argv[1:])
    temp = spice_num(args.pop('temp', '25'))
    print(json.dumps(run({k: spice_num(v) for k, v in args.items()}, temp_c=temp), indent=1))
