#!/usr/bin/env python3
"""v2: simulate one audio front-end design at one corner and return metrics.

    python3 v2/sim/run_sim2.py topo=2 opamp=1 n_jfet=2 vs=12 rd=4.7k rs1=20 cc=22p temp=25

Topologies (v2/circuit/):
    topo=0  t0_diff.cir       differential pair + 3-op-amp INA (the v1 shape)
    topo=1  t1_se_open.cir    single-ended, JFETs in parallel, no feedback
    topo=2  t2_composite.cir  single-ended, JFETs in parallel, overall feedback
Op amps (vendor models in models/vendor/):  opamp=1 OPA1611 (TI), opamp=2 AD797 (ADI)
JFET: the user's JFE2325 model, via v2/circuit/jfe2325_param.lib.

Metrics (SI unless the name says otherwise):
    gain_db, flat_db (worst of 20 Hz and 20 kHz relative to 1 kHz),
    peak_db (largest gain above 1 kHz minus gain at 1 kHz; stability proxy),
    noise_in_uVrms (input-referred, unweighted, 20 Hz..20 kHz),
    noise_in_A_uVrms (same, A-weighted), en_1k_nV,
    thd_nom_pct (50 mV rms, 1 kHz), thd_max_pct (300 mV rms, worst of 1 kHz
    and 10 kHz), vds_margin (worst JFET VDS minus VDSsat), power_mW,
    noise_share_* (percent of output noise power by part group)
"""
import json, math, os, re, shutil, subprocess, sys, tempfile, time
import numpy as np
if not hasattr(np, "trapezoid"):      # numpy < 2 (Ubuntu 24.04 apt)
    np.trapezoid = np.trapz

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'sim'))
from run_sim import spice_num  # noqa: E402

TOPO_FILE = {0: 't0_diff.cir', 1: 't1_se_open.cir', 2: 't2_composite.cir'}
OPAMP = {1: 'OPAMP_OPA1611', 2: 'OPAMP_AD797'}
BETA_NOM, IDSS_NOM, VTO_NOM = 308e-6, 385e-6, -1.1   # user's model at 25 C

DEFAULTS = dict(
    topo=2, opamp=1, n_jfet=2,
    vs=12.0,            # split supply, +vs / -vs  [V]
    rd=4.7e3,           # JFET drain load
    rs1=20.0,           # T2: feedback shunt resistor; RF = (gain-1)*rs1
    cc=22e-12,          # T2: loop compensation capacitor
    rdc=1e6,            # T2: op-amp DC feedback resistor
    cd=100e-6,          # drain coupling capacitor
    gain=10.0,          # target voltage gain (20 dB)
    cpz=1e-9, rpz=10e9,  # piezo: capacitance and leakage
    idss1=IDSS_NOM, idss2=IDSS_NOM, vto1=VTO_NOM, vto2=VTO_NOM,
    v_nom_rms=0.05, v_max_rms=0.30,   # THD test levels at the piezo
    thd=1,              # 0 = skip the transients (fast noise-only runs)
)
# transient solver settings, tried in order. All give the same THD to
# within ~10 % where they converge (checked down to 1e-4 %); see README.
SOLVERS = ['reltol=1e-5 vntol=1e-9 abstol=1e-14 method=gear maxord=2',
           'reltol=1e-5 vntol=1e-9 abstol=1e-14 method=trap',
           'reltol=1e-6 vntol=1e-9 abstol=1e-12 method=gear maxord=2']
THD_RUNS = [('thd_nom', 'v_nom_rms', 1e3), ('thd_max_1k', 'v_max_rms', 1e3),
            ('thd_max_10k', 'v_max_rms', 1e4)]


def beta_of(idss, vto):
    """Scale the user's BETA so the device has this IDSS at this VTO."""
    return BETA_NOM * (idss / IDSS_NOM) * (VTO_NOM / vto) ** 2


def gm_est(beta, vto, vgs=0.1):
    return 2 * beta * (vgs - vto)


def build(p, work):
    topo, n = int(round(p['topo'])), int(round(p['n_jfet']))
    p['beta1'], p['beta2'] = beta_of(p['idss1'], p['vto1']), beta_of(p['idss2'], p['vto2'])
    if topo == 1:
        gm = gm_est(p['beta1'], p['vto1']) + (gm_est(p['beta2'], p['vto2']) if n == 2 else 0)
        g2 = max(p['gain'] / (gm * p['rd']), 1.0)
        p['r1'], p['r2'] = 1e3, 1e3 * (g2 - 1) + 1e-3
    if topo == 0:
        gm = gm_est(p['beta1'], p['vto1'])
        gina = max(p['gain'] / (gm * p['rd']), 1.001)
        p['rfi'], p['rgi'] = 1e3, 2e3 / (gina - 1)
    with open(os.path.join(ROOT, 'v2', 'circuit', TOPO_FILE[topo])) as f:
        cir = f.read()
    if n == 1:
        cir = '\n'.join(l for l in cir.splitlines() if not l.rstrip().endswith(';N2'))
    cir = cir.replace('  OPAMP', '  ' + OPAMP[int(round(p['opamp']))])
    with open(os.path.join(work, 'frontend.cir'), 'w') as f:
        f.write(cir)
    with open(os.path.join(work, 'params.sp'), 'w') as f:
        for k, v in sorted(p.items()):
            f.write(f'.param {k} = {v:.10g}\n')
    with open(os.path.join(work, '.spiceinit'), 'w') as f:
        f.write('set ngbehavior=ps\n')       # TI's OPA1611 model uses PSpice syntax
    return topo, n


NODES = {0: ['g1', 'g2', 'd1', 'd2'], 1: ['g', 'd'], 2: ['g', 's', 'd']}


def fill(tpl, work, temp_c, **kw):
    s = (open(os.path.join(HERE, tpl)).read().replace('ROOT', ROOT)
         .replace('WORK', work).replace('TEMP_C', f'{temp_c:g}'))
    for k, v in kw.items():
        s = s.replace(k, v)
    return s


def ngspice(netlist, work, name, timeout):
    path = os.path.join(work, name + '.sp')
    with open(path, 'w') as f:
        f.write(netlist)
    try:
        r = subprocess.run(['ngspice', '-b', path], cwd=work, capture_output=True,
                           text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        with open(os.path.join(work, name + '.log'), 'w') as f:
            f.write('TIMEOUT\n')
        return 124, 'TIMEOUT aborted'
    log = r.stdout + r.stderr
    with open(os.path.join(work, name + '.log'), 'w') as f:
        f.write(log)
    return r.returncode, log


def a_weight(f):
    f2 = f * f
    ra = (12194 ** 2 * f2 * f2) / ((f2 + 20.6 ** 2) * np.sqrt((f2 + 107.7 ** 2) * (f2 + 737.9 ** 2))
                                   * (f2 + 12194 ** 2))
    return ra * 10 ** (2.0 / 20)


def thd_of(t, y, f0, nharm=10):
    """THD by least-squares fit of DC, drift (t, t^2) and harmonics 1..nharm.
    Fitting the drift removes the slow settling of the big coupling caps
    without leaking into the harmonics."""
    tt = t - t.mean()
    cols = [np.ones_like(t), tt, tt ** 2]
    for k in range(1, nharm + 1):
        cols += [np.cos(2 * math.pi * k * f0 * t), np.sin(2 * math.pi * k * f0 * t)]
    A = np.array(cols).T
    c, *_ = np.linalg.lstsq(A, y, rcond=None)
    amp = [math.hypot(c[3 + 2 * k], c[4 + 2 * k]) for k in range(nharm)]
    return 100 * math.sqrt(sum(a * a for a in amp[1:])) / amp[0], amp[0]


def run(params, temp_c=25.0, keep_dir=None, timeout=60):
    p = dict(DEFAULTS)
    p.update({k: float(v) for k, v in params.items()})
    work = keep_dir or tempfile.mkdtemp(prefix='pz2_')
    os.makedirs(work, exist_ok=True)
    try:
        return _run(p, temp_c, work, timeout)
    finally:
        if not keep_dir:
            shutil.rmtree(work, ignore_errors=True)


def _run(p, temp_c, work, timeout):
    t0 = time.time()
    topo, n = build(p, work)
    pzneg = 'G2' if topo == 0 else '0'
    nodes = NODES[topo]
    opp = '\n'.join(f'let n_{x} = v({x})\necho "RESULT v_{x} $&n_{x}"' for x in nodes)
    tb = fill('tb2.sp', work, temp_c, PZNEG=pzneg, OP_PRINTS=opp, NOISE_BREAKDOWN='print all')
    tb = tb.replace('{vtest_pk}', '0').replace('{ftest}', '1k')
    rc, log = ngspice(tb, work, 'tb', timeout)
    m = {}
    for name, val in re.findall(r'^RESULT (\w+) (\S+)\s*$', log, re.M):
        try:
            m[name] = float(val)
        except ValueError:
            pass
    # noise breakdown: "onoise_total_<device> = value" lines from 'print all'
    parts = {k.lower(): float(v) for k, v in
             re.findall(r'^onoise_total_(\S+)\s*=\s*([-+\d.eE]+)', log, re.M)}
    tot = sum(v * v for v in parts.values()) or float('nan')
    groups = {'jfet': lambda k: 'xj' in k and ('j_j1' in k or 'd_d3' in k or 'x_s1' in k),
              'rd': lambda k: k.startswith('rd') and '.' not in k,
              'feedback_r': lambda k: k in ('rf', 'rs1', 'rdc', 'r1', 'r2', 'rb', 'rb1', 'rb2',
                                            'rf1', 'rf2', 'rg', 'r3', 'r4', 'r5', 'r6'),
              'opamp': lambda k: k.startswith('x.xu') or k.startswith('xu') or '.xu' in k,
              'piezo_r': lambda k: k == 'rpz'}
    for g, fn in groups.items():
        m['noise_share_' + g] = 100 * sum(v * v for k, v in parts.items() if fn(k)) / tot
    try:
        d = np.loadtxt(os.path.join(work, 'noise.txt'), skiprows=1)
        f, ein = d[:, 0], d[:, 1]
        m['noise_in_A_uVrms'] = 1e6 * math.sqrt(np.trapezoid((ein * a_weight(f)) ** 2, f))
        m['en_1k_nV'] = 1e9 * float(np.exp(np.interp(math.log(1e3), np.log(f), np.log(ein))))
        m['en_100_nV'] = 1e9 * float(np.exp(np.interp(math.log(1e2), np.log(f), np.log(ein))))
    except (OSError, ValueError, IndexError):
        pass
    # operating point figures
    vs = p['vs']
    if 'isup_p' in m:
        m['power_mW'] = 1e3 * vs * (m['isup_p'] + m['isup_n'])
    try:
        if topo == 0:
            pairs = [(m['v_d1'], m['v_g1'], 0.0, p['vto1']), (m['v_d2'], m['v_g2'], 0.0, p['vto2'])]
        elif topo == 1:
            pairs = [(m['v_d'], m['v_g'], 0.0, v) for v in (p['vto1'], p['vto2'])[:n]]
        else:
            pairs = [(m['v_d'], m['v_g'], m['v_s'], v) for v in (p['vto1'], p['vto2'])[:n]]
        m['vds_margin'] = min((vd - vsrc) - ((vg - vsrc) - vto) for vd, vg, vsrc, vto in pairs)
        m['vgs'] = pairs[0][1] - pairs[0][2]
    except KeyError:
        pass
    if 'gain_db' in m:
        m['flat_db'] = min(m['g20_db'], m['g20k_db']) - m['gain_db']
        m['peak_db'] = m['gpk_db'] - m['gain_db']
    # distortion
    if p['thd'] >= 0.5:
        for tag, lvl, f0 in THD_RUNS:
            amp = p[lvl] * math.sqrt(2)
            spc, ncyc = 1024, 8               # samples per cycle, cycles simulated
            tstep = 1 / (f0 * spc)
            for solver in SOLVERS:            # retry with other settings if one aborts
                net = fill('tbthd.sp', work, temp_c, PZNEG=pzneg, AMP=f'{amp:.9g}',
                           FREQ=f'{f0:g}', TSTEP=f'{tstep:.9g}', TSTOP=f'{ncyc / f0:.9g}',
                           TAG=tag, SOLVER=solver)
                rc2, log2 = ngspice(net, work, tag, timeout)
                if rc2 == 0 and 'aborted' not in log2:
                    break
            else:
                continue                      # all failed: metric stays missing -> not ok
            d = np.loadtxt(os.path.join(work, tag + '.txt'), skiprows=1)
            t, y = d[:, 0], d[:, 1]
            keep = t >= (ncyc - 4) / f0 - tstep / 2
            m[tag + '_pct'], a1 = thd_of(t[keep], y[keep], f0)
            m[tag + '_gain'] = a1 / amp
        if 'thd_max_1k_pct' in m and 'thd_max_10k_pct' in m:
            m['thd_max_pct'] = max(m['thd_max_1k_pct'], m['thd_max_10k_pct'])
    m['sim_seconds'] = time.time() - t0
    need = ['gain_db', 'noise_in_uVrms', 'vds_margin', 'power_mW', 'flat_db', 'peak_db']
    if p['thd'] >= 0.5:
        need += ['thd_nom_pct', 'thd_max_pct']
    m['ok'] = rc == 0 and all(k in m and math.isfinite(m[k]) for k in need)
    return m


if __name__ == '__main__':
    args = dict(a.split('=', 1) for a in sys.argv[1:])
    keep = args.pop('keep', None)
    temp = spice_num(args.pop('temp', '25'))
    print(json.dumps(run({k: spice_num(v) for k, v in args.items()}, temp_c=temp, keep_dir=keep),
                     indent=1))
