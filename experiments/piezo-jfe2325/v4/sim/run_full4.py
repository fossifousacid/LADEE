#!/usr/bin/env python3
"""v4full: one sample measured against EVERY spec in specs/specs.json.

    design checks (rails, no gate resistor, piezo not ground referenced)
    -> performance (run_sim4: gain, flatness, 60 Hz, noise, power, swing, THD,
       hum, caps, VDS margin), with the sample's part tolerances applied
    -> stability and large signal (run_stab4: loop, kick, step, clip,
       recovery, start-up), with the board parasitics

With fail_fast the sample stops at its first failed spec (fail_check says
which); a stage that never ran leaves its metrics out, and the coverage
report counts them as not run. Board parasitics only enter the stability
stage; the performance stage sees the tolerances, JFET process and
temperature.
"""
import math, os, re, sys, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'specs'))
import run_sim4 as r4  # noqa: E402
import run_stab4 as s4  # noqa: E402
import specs as SPECS  # noqa: E402


def design_metrics(p):
    """vs, pz_conn_ok and rg_count, from the parameters and the built netlist."""
    q = dict(r4.DEFAULTS)
    q.update(p)
    work = tempfile.mkdtemp(prefix='pzd_')
    try:
        r4.build(q, work)
        cir = open(os.path.join(work, 'frontend.cir')).read()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    rg = 0
    for line in cir.splitlines():
        t = line.split(';')[0].split()
        if len(t) >= 3 and t[0][0].upper() == 'R' and 'G' in (t[1].upper(), t[2].upper()):
            other = t[2].upper() if t[1].upper() == 'G' else t[1].upper()
            if other not in ('PZ', 'GL', 'GX'):      # the piezo's own leakage, or a series stopper
                rg += 1
    return {'vs': float(q['vs']), 'pz_conn_ok': 1.0 if int(round(q['pz_conn'])) in (1, 2) else 0.0,
            'rg_count': float(rg)}


def with_tolerances(p):
    """Apply the sample's part tolerances (tol_*) to the performance netlist.
    RF = (gain-1)*RS1 and CD = 1/(2 pi f_cd RD) are derived in run_sim4, so
    gain and f_cd are adjusted to give RF*tol_rf and CD*tol_cd."""
    q = dict(p)
    t = lambda k: float(q.get('tol_' + k, 1.0))
    gain = float(q.get('gain', r4.DEFAULTS['gain']))
    q['gain'] = 1 + (gain - 1) * t('rf') / t('rs1')
    q['f_cd'] = float(q.get('f_cd', r4.DEFAULTS['f_cd'])) / (t('cd') * t('rd'))
    for k in ('rd', 'rs1', 'cc', 'rdc'):
        q[k] = float(q.get(k, r4.DEFAULTS[k])) * t(k)
    return {k: v for k, v in q.items() if not k.startswith(('tol_', 'par_'))}


def run(params, temp_c=25.0, fail_fast=True, keep_dir=None, stages=s4.ALL_STAGES):
    m = design_metrics(params)
    specs = SPECS.load()
    f = SPECS.first_fail(m, ['design'], specs)
    if f and fail_fast:
        m['fail_check'], m['fail_value'] = f[1], f[2]
        m['ok'] = False
        return m
    q = with_tolerances(params)
    q['startup'] = 0                       # start-up is measured in the stability stage
    perf = r4.run(q, temp_c=temp_c)
    m.update({k: v for k, v in perf.items() if k not in ('ok',)})
    f = f or SPECS.first_fail(m, ['perf'], specs)
    if f and fail_fast:
        m['fail_check'], m['fail_value'] = f[1], f[2]
        m['ok'] = False
        return m
    swing = params.get('swing') or m.get('swing_in_mVrms')
    st = s4.run({k: v for k, v in params.items() if k != 'swing'}, temp_c=temp_c, keep_dir=keep_dir,
                swing_mv=swing, fail_fast=fail_fast, stages=stages)
    for k, v in st.items():
        if k in ('ok', 'sim_seconds'):
            continue
        m['stab_' + k if k in m and k not in ('fail_check', 'fail_value') else k] = v
    if f and 'fail_check' not in m:
        m['fail_check'], m['fail_value'] = f[1], f[2]
    m['ok'] = 'fail_check' not in m
    return m


if __name__ == '__main__':
    import json
    args = dict(a.split('=', 1) for a in sys.argv[1:])
    temp = float(args.pop('temp', '25'))
    print(json.dumps(run({k: float(v) for k, v in args.items()}, temp_c=temp), indent=1, default=str))
