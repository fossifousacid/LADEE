#!/usr/bin/env python3
"""v3: low-power front end (OPA1692, +-18 V, set JFET current). One design at one corner.

    python3 v3/sim/run_sim3.py n_jfet=2 rb=500 rd=22k rs1=100 cc=39p rdc=680k temp=25

Design variables (what Dakota varies):
    n_jfet   JFE2325 channels in parallel (1 or 2)
    rb       source bias resistor to ground [ohm] (sets the JFET current)
    rd       drain load [ohm]
    rs1      feedback shunt [ohm]; RF = (gain-1)*(RS1||RB), CS sized for a 1.6 Hz corner
    rg       gate resistor to ground [ohm]
    cc, rdc  op-amp compensation and DC feedback, as in v2
Fixed: vs = 18 (the user's +-18 V), gain 10, CD 100 uF.

Metrics are v2's (see v2/sim/run_sim2.py) plus:
    id_jfet_uA      actual total JFET current
    isup_p_mA, isup_n_mA, power_mW   whole circuit, one op-amp channel
    ig_pA           DC gate current (through RG and the piezo leakage)
    idiode_pA       part of it through the built-in source-gate diodes
                    (ngspice includes their shot noise)
    noise_share_gate_shot   shot noise of the rest, the model's drain-gate
                    leakage, added in Python because that element is noiseless
    swing_in_mVrms  largest input before a limit, estimated from the operating
                    point: op-amp output swing and current (TI model: 17.8 V,
                    about 48 mA), and JFET VDS headroom. Checked against THD
                    level sweeps in v3/sim/check_swing.py.
    thd_swing_pct   THD at 90 % of that swing, 10 kHz: the check that the
                    estimate is real (Dakota requires it <= 0.1 %)
"""
import json, math, os, shutil, sys, tempfile, time
import numpy as np
if not hasattr(np, "trapezoid"):      # numpy < 2 (Ubuntu 24.04 apt)
    np.trapezoid = np.trapz

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'sim'))
sys.path.insert(0, os.path.join(ROOT, 'v2', 'sim'))
from run_sim import spice_num  # noqa: E402
import run_sim2 as r2  # noqa: E402

Q, KB = 1.602176634e-19, 1.380649e-23
VOUT_HEADROOM = 0.25     # OPA1692 model: 17.8 V out of 18 V at light load
IOUT_LIMIT = 45e-3       # OPA1692 model limits near 48 mA; 45 mA kept as usable
VDS_CLEAN = 0.3          # VDS kept above VDSsat at the signal peak

DEFAULTS = dict(
    n_jfet=2,
    vs=18.0,            # the user's +-18 V
    rb=500.0,           # source bias resistor
    rd=22e3,            # drain load
    rs1=100.0,          # feedback shunt; RF = (gain-1)*rs1
    cc=39e-12, rdc=680e3, cd=100e-6,
    rg=10e9,            # gate DC reference
    gain=10.0,
    cpz=1e-9, rpz=10e9,
    idss1=r2.IDSS_NOM, idss2=r2.IDSS_NOM, vto1=r2.VTO_NOM, vto2=r2.VTO_NOM,
    v_nom_rms=0.05, v_max_rms=0.30,
    thd=1,
)
CS_MAX = 2.2e-3


def derive(p):
    rsh = p['rs1'] * p['rb'] / (p['rs1'] + p['rb'])     # AC shunt: RS1 || RB (via CS)
    p['cs'] = min(CS_MAX, 1 / (2 * math.pi * 1.6 * rsh))
    p['cg'] = min(CS_MAX, 1 / (2 * math.pi * 1.6 * p['rs1']))  # RS1's DC-blocking cap, same corner
    p['rf'] = (p['gain'] - 1) * rsh
    p['beta1'], p['beta2'] = r2.beta_of(p['idss1'], p['vto1']), r2.beta_of(p['idss2'], p['vto2'])


def build(p, work):
    derive(p)
    n = int(round(p['n_jfet']))
    with open(os.path.join(ROOT, 'v3', 'circuit', 't3_lowpower.cir')) as f:
        cir = f.read()
    if n == 1:
        cir = '\n'.join(l for l in cir.splitlines() if not l.rstrip().endswith(';N2'))
    cir = cir.replace('  OPAMP', '  OPAMP_OPA1692')
    with open(os.path.join(work, 'frontend.cir'), 'w') as f:
        f.write(cir)
    with open(os.path.join(work, 'params.sp'), 'w') as f:
        for k, v in sorted(p.items()):
            f.write(f'.param {k} = {v:.10g}\n')
    with open(os.path.join(work, '.spiceinit'), 'w') as f:
        f.write('set ngbehavior=ps\n')       # TI's model uses PSpice syntax
    return n


def fill(tpl, work, temp_c, **kw):
    s = (open(os.path.join(HERE, tpl)).read().replace('ROOT', ROOT)
         .replace('WORK', work).replace('TEMP_C', f'{temp_c:g}'))
    for k, v in kw.items():
        s = s.replace(k, v)
    return s


def run(params, temp_c=25.0, keep_dir=None, timeout=60):
    p = dict(DEFAULTS)
    p.update({k: float(v) for k, v in params.items()})
    work = keep_dir or tempfile.mkdtemp(prefix='pz3_')
    os.makedirs(work, exist_ok=True)
    try:
        return _run(p, temp_c, work, timeout)
    finally:
        if not keep_dir:
            shutil.rmtree(work, ignore_errors=True)


def gate_shot(p, m, f, n):
    """Input-referred shot noise of the gate current not already simulated
    (total gate current minus the diodes' share), per root Hz, at f."""
    ig = max(0.0, m['v_g'] * (1 / p['rg'] + 1 / p['rpz']) - m.get('idiode', 0.0))
    cin = n * (650e-15 + 300e-15)
    w = 2 * math.pi * f
    yg = 1 / p['rg'] + 1 / p['rpz'] + 1j * w * (p['cpz'] + cin)   # admittance at G
    h = (1 / p['rpz'] + 1j * w * p['cpz']) / yg                     # EMF -> G
    return ig, math.sqrt(2 * Q * ig) / np.abs(yg) / np.abs(h)


def _run(p, temp_c, work, timeout):
    t0 = time.time()
    n = build(p, work)
    opp = '\n'.join(f'let n_{x} = v({x})\necho "RESULT v_{x} $&n_{x}"' for x in ('g', 's', 'd', 'out'))
    opp += '\nlet n_idd = ' + ' + '.join(f'@d.xj{k}.d_d3[id]' for k in range(1, n + 1))
    opp += '\necho "RESULT idiode $&n_idd"'
    tb = fill('tb3.sp', work, temp_c, PZNEG='0', OP_PRINTS=opp, NOISE_BREAKDOWN='print all')
    tb = tb.replace('{vtest_pk}', '0').replace('{ftest}', '1k')
    rc, log = r2.ngspice(tb, work, 'tb', timeout)
    m = {}
    import re
    for name, val in re.findall(r'^RESULT (\w+) (\S+)\s*$', log, re.M):
        try:
            m[name] = float(val)
        except ValueError:
            pass
    parts = {k.lower(): float(v) for k, v in
             re.findall(r'^onoise_total_(\S+)\s*=\s*([-+\d.eE]+)', log, re.M)}
    tot = sum(v * v for v in parts.values()) or float('nan')
    groups = {'jfet': lambda k: 'xj' in k and ('j_j1' in k or 'd_d3' in k or 'x_s1' in k),
              'rd': lambda k: k == 'rd',
              'feedback_r': lambda k: k in ('rf', 'rs1', 'rdc'),
              'bias_r': lambda k: k in ('rb', 'rg'),
              'opamp': lambda k: k.startswith('xu') or '.xu' in k,
              'piezo_r': lambda k: k == 'rpz'}
    shares = {g: sum(v * v for k, v in parts.items() if fn(k)) / tot for g, fn in groups.items()}

    # gate-current shot noise, added to the simulated input noise
    try:
        d = np.loadtxt(os.path.join(work, 'noise.txt'), skiprows=1)
        f, ein = d[:, 0], d[:, 1]
        ileak, eshot = gate_shot(p, m, f, n)
        m['ig_pA'] = 1e12 * m['v_g'] * (1 / p['rg'] + 1 / p['rpz'])
        m['idiode_pA'] = 1e12 * m.get('idiode', 0.0)
        m['ileak_pA'] = 1e12 * ileak
        sim2 = np.trapezoid(ein ** 2, f)
        shot2 = np.trapezoid(eshot ** 2, f)
        etot = np.sqrt(ein ** 2 + eshot ** 2)
        m['noise_sim_uVrms'] = m.get('noise_in_uVrms')
        m['noise_in_uVrms'] = 1e6 * math.sqrt(sim2 + shot2)
        m['noise_in_A_uVrms'] = 1e6 * math.sqrt(np.trapezoid((etot * r2.a_weight(f)) ** 2, f))
        m['en_1k_nV'] = 1e9 * float(np.exp(np.interp(math.log(1e3), np.log(f), np.log(etot))))
        m['en_100_nV'] = 1e9 * float(np.exp(np.interp(math.log(1e2), np.log(f), np.log(etot))))
        frac = sim2 / (sim2 + shot2)
        for g, s in shares.items():
            m['noise_share_' + g] = 100 * s * frac
        m['noise_share_gate_shot'] = 100 * (1 - frac)
    except (OSError, ValueError, IndexError, KeyError):
        m.pop('noise_in_uVrms', None)

    vs = p['vs']
    try:
        m['id_jfet_uA'] = 1e6 * (vs - m['v_d']) / p['rd']
        m['v_ds'] = m['v_d'] - m['v_s']
        m['isup_p_mA'], m['isup_n_mA'] = 1e3 * m['isup_p'], 1e3 * m['isup_n']
        m['power_mW'] = 1e3 * vs * (m['isup_p'] + m['isup_n'])
        vds = m['v_d'] - m['v_s']
        m['vgs'] = m['v_g'] - m['v_s']
        m['vds_margin'] = min(vds - (m['vgs'] - v) for v in ((p['vto1'], p['vto2'])[:n]))
        # largest clean input, peak, from three limits
        rsh = p['rs1'] * p['rb'] / (p['rs1'] + p['rb'])
        rload = 1 / (1 / (p['rf'] + rsh) + 1 / p['rdc'])
        vout_pk = min(vs - VOUT_HEADROOM, IOUT_LIMIT * rload)
        g = 10 ** (m['gain_db'] / 20) if 'gain_db' in m else p['gain']
        lim = {'opamp': vout_pk / g, 'vds': m['vds_margin'] - VDS_CLEAN}
        m['swing_limit'] = min(lim, key=lim.get)
        m['swing_in_mVrms'] = 1e3 * max(0.0, min(lim.values())) / math.sqrt(2)
        m['rf'], m['cs'], m['cg'] = p['rf'], p['cs'], p['cg']
        m['ipk_out_mA'] = 1e3 * vout_pk / rload
    except KeyError:
        pass
    if 'gain_db' in m:
        m['flat_db'] = min(m['g20_db'], m['g20k_db']) - m['gain_db']
        m['peak_db'] = m['gpk_db'] - m['gain_db']

    # an operating point that already fails (JFET out of saturation, gain off
    # by more than 1 dB) can't pass; skip its transients to save fleet time
    hopeless = m.get('vds_margin', -1) < 0 or abs(m.get('gain_db', 0) - 20) > 1.0
    m['skipped_thd'] = bool(hopeless)
    if p['thd'] >= 0.5 and not hopeless:
        for tag, lvl, f0 in r2.THD_RUNS:
            v = thd_at(p, work, temp_c, p[lvl], f0, tag)
            if v:
                m[tag + '_pct'], m[tag + '_gain'] = v
            if not v or v[0] > 5.0:
                break                         # hopeless design: save the fleet's time
        if 'thd_max_1k_pct' in m and 'thd_max_10k_pct' in m:
            m['thd_max_pct'] = max(m['thd_max_1k_pct'], m['thd_max_10k_pct'])
        if m.get('swing_in_mVrms', 0) > 0:
            v = thd_at(p, work, temp_c, 0.9e-3 * m['swing_in_mVrms'], 1e4, 'thd_swing')
            if v:
                m['thd_swing_pct'] = v[0]
        else:
            m['thd_swing_pct'] = 100.0
    m['sim_seconds'] = time.time() - t0
    need = ['gain_db', 'noise_in_uVrms', 'vds_margin', 'power_mW', 'flat_db', 'peak_db',
            'swing_in_mVrms']
    if p['thd'] >= 0.5:
        need += ['thd_nom_pct', 'thd_max_pct', 'thd_swing_pct']
    m['ok'] = rc == 0 and all(k in m and math.isfinite(m[k]) for k in need)
    return m


TRAN_TIMEOUT = 15        # s per transient; a design that slow is treated as failed


def thd_at(p, work, temp_c, vrms, f0, tag, timeout=TRAN_TIMEOUT):
    """THD (%) and gain at one level; the circuit files must already be built.
    A timeout is not retried with other solvers: it would only repeat."""
    amp = vrms * math.sqrt(2)
    spc, ncyc = 1024, 8
    tstep = 1 / (f0 * spc)
    for solver in r2.SOLVERS:
        net = fill('tbthd3.sp', work, temp_c, PZNEG='0', AMP=f'{amp:.9g}', FREQ=f'{f0:g}',
                   TSTEP=f'{tstep:.9g}', TSTOP=f'{ncyc / f0:.9g}', TAG=tag, SOLVER=solver)
        rc, log = r2.ngspice(net, work, tag, min(timeout, TRAN_TIMEOUT))
        if rc == 124:
            return None
        if rc == 0 and 'aborted' not in log:
            break
    else:
        return None
    d = np.loadtxt(os.path.join(work, tag + '.txt'), skiprows=1)
    t, y = d[:, 0], d[:, 1]
    keep = t >= (ncyc - 4) / f0 - tstep / 2
    thd, a1 = r2.thd_of(t[keep], y[keep], f0)
    return thd, a1 / amp


if __name__ == '__main__':
    args = dict(a.split('=', 1) for a in sys.argv[1:])
    keep = args.pop('keep', None)
    temp = spice_num(args.pop('temp', '25'))
    print(json.dumps(run({k: spice_num(v) for k, v in args.items()}, temp_c=temp, keep_dir=keep),
                     indent=1))
