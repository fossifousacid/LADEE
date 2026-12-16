#!/usr/bin/env python3
"""Verify one design the way SPEC.md defines "verified": every requirement at
typical, at every corner (dakota/corners_full.json, 33) and in every Monte
Carlo sample. Also runs SPEC.md's report-only clip-onset sweep at typical.

    python3 scripts/verify.py <name> '<design json>' [--mc 100] [--seed 777] [--skip-corners] [--skip-mc]

Corners run here on a 4-process pool. Monte Carlo is a Dakota LHS study,
dakota/mc_<name>/mc_<name>.in, run through dakota/run_study.sh so the
preflight gate and the run manifest apply. Results go to results/<name>/.

Monte Carlo distributions (ASSUMPTIONS where SPEC.md gives a range only):
- IDSS, pinch-off, the pair mismatch and the piezo capacitance: normal, the
  SPEC.md range as +-3 sigma, truncated at the range.
- Each part: normal, its tolerance class (sims/circuit.TOL) as +-3 sigma.
- Temperature: uniform -40 to 70 C. Board parasitics: one scale factor,
  uniform 0.5 to 1.5 on every parasitic value.
"""
import concurrent.futures as cf, json, math, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'sims'))
sys.path.insert(0, os.path.join(ROOT, 'specs'))
import circuit  # noqa: E402
import preflight  # noqa: E402
from spot import jobs  # noqa: E402

PARTS = {  # Monte Carlo multiplier -> tolerance class
    'rs1': 'rs', 'rs2': 'rs', 'rf1': 'rf', 'rf2': 'rf', 'rd1': 'rd', 'rd2': 'rd', 'ri1': 'ri', 'ri2': 'ri',
    'rz1': 'rz', 'rz2': 'rz', 'rt': 'rt', 'riso': 'riso', 'rx': 'rx', 'ry': 'ry', 'cx': 'cx',
    'cin1': 'cin', 'cin2': 'cin', 'cc1': 'cc', 'cc2': 'cc', 'cg1': 'cg', 'cg2': 'cg', 'cb': 'cb',
    'cdec_ep': 'cdec_e', 'cdec_en': 'cdec_e', 'cdec_cp': 'cdec_c', 'cdec_cn': 'cdec_c',
}
METRICS = [r[3] for r in preflight.REQS if r[3]]


def _corner(args):
    design, c = args
    r = jobs.execute({'id': c['name'], 'sim': 'piezo', 'design': design, 'corners': [c]})
    m = r['corners'][0]['metrics']
    return c['name'], {k: v for k, v in m.items() if k != 'swing_sweep'}


def judge(per):
    """per: list of metric dicts -> {req id: (worst value, pass)}."""
    out = {}
    for rid, text, kind, metric, worst, limit, _ in preflight.REQS:
        if not metric:
            continue
        vals = [m.get(metric) for m in per]
        if any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) for v in vals):
            out[rid] = (None, False if limit is not None else None)
            continue
        w = max(vals) if worst == 'max' else min(vals)
        out[rid] = (w, preflight.passes(w, worst, limit) if limit is not None else None)
    return out


def corners(name, design, outdir):
    cs = json.load(open(os.path.join(ROOT, 'dakota', 'corners_full.json')))['corners']
    with cf.ProcessPoolExecutor(4) as ex:
        res = dict(ex.map(_corner, [(design, c) for c in cs]))
    json.dump(res, open(os.path.join(outdir, 'corners.json'), 'w'), indent=1, default=float)
    return res


def mc_study(name, design, n, seed):
    sd = os.path.join(ROOT, 'dakota', f'mc_{name}')
    os.makedirs(sd, exist_ok=True)
    norm = [('idss', 360e-6, 140e-6 / 3, 220e-6, 500e-6), ('vp', 1.0, 0.2 / 3, 0.8, 1.2),
            ('d_idss', 0.0, 0.05 / 3, -0.05, 0.05), ('d_vp', 0.0, 0.03 / 3, -0.03, 0.03),
            ('cpz', 1e-9, 0.2e-9 / 3, 0.8e-9, 1.2e-9)]
    for part, cls in PARTS.items():
        t = circuit.TOL[cls]
        norm.append((f'm_{part}', 1.0, t / 3, 1 - t, 1 + t))
    uni = [('temp', -40.0, 70.0), ('par_scale', 0.5, 1.5)]
    keys = list(design)
    f = lambda xs: ' '.join(f'{x:.8g}' for x in xs)
    lines = [
        f'# written by scripts/verify.py: Monte Carlo of design {name}',
        'environment', f"  tabular_data tabular_data_file = 'mc_{name}.dat'",
        'method', '  sampling', '    sample_type lhs', f'    samples = {n}', f'    seed = {seed}',
        'variables',
        f'  normal_uncertain = {len(norm)}',
        '    means = ' + f(x[1] for x in norm), '    std_deviations = ' + f(x[2] for x in norm),
        '    lower_bounds = ' + f(x[3] for x in norm), '    upper_bounds = ' + f(x[4] for x in norm),
        '    descriptors = ' + ' '.join(f"'{x[0]}'" for x in norm),
        f'  uniform_uncertain = {len(uni)}',
        '    lower_bounds = ' + f(x[1] for x in uni), '    upper_bounds = ' + f(x[2] for x in uni),
        '    descriptors = ' + ' '.join(f"'{x[0]}'" for x in uni),
        f'  continuous_state = {len(keys)}',
        '    initial_state = ' + f(design[k] for k in keys),
        '    descriptors = ' + ' '.join(f"'{k}'" for k in keys),
        'interface', '  fork', "    analysis_driver = 'python3 ../driver.py'",
        "    parameters_file = 'params.in' results_file = 'results.out' file_tag",
        '  asynchronous evaluation_concurrency = 4',
        '  failure_capture recover = ' + ' '.join(['-999'] * len(METRICS)),
        'responses', f'  response_functions = {len(METRICS)}',
        '  descriptors = ' + ' '.join(f"'{m}'" for m in METRICS),
        '  no_gradients', '  no_hessians']
    open(os.path.join(sd, f'mc_{name}.in'), 'w').write('\n'.join(lines) + '\n')
    env = dict(os.environ, PZ_SIM='piezo')
    rc = subprocess.run(['bash', os.path.join(ROOT, 'dakota', 'run_study.sh'), f'mc_{name}', 'local'],
                        env=env, cwd=ROOT).returncode
    run = os.path.join(sd, 'run_local', 'evals.jsonl')
    samples = []
    for l in open(run):
        e = json.loads(l)
        r = e.get('result')
        m = r['corners'][0]['metrics'] if r else {'ok': False}
        m = {k: v for k, v in m.items() if k != 'swing_sweep'}
        m['_design'] = e['design']
        samples.append(m)
    return rc, samples


def clip_onset(design):
    import sim
    d = sim.design_from(design)
    p = sim.process_from({})
    ng = sim.Ng(25.0)
    try:
        if not sim.m_op(ng, d, p)['op_ok']:
            return None
        r = sim.m_swing(ng, d, p, sim.LIMITS['thd_pct_max'], full=True, bisect=4)
    finally:
        ng.close()
    return [{'vrms_in': x, 'thd_pct': t, 'opamp_model': om} for x, t, om in r['sweep']]


def main():
    a = sys.argv[1:]
    name, design = a[0], json.loads(a[1])
    n = int(a[a.index('--mc') + 1]) if '--mc' in a else 100
    seed = int(a[a.index('--seed') + 1]) if '--seed' in a else 777
    outdir = os.path.join(ROOT, 'results', name)
    os.makedirs(outdir, exist_ok=True)
    json.dump(design, open(os.path.join(outdir, 'design.json'), 'w'), indent=1)
    summary = {'name': name, 'design': design}
    if '--skip-corners' not in a:
        res = corners(name, design, outdir)
        summary['typical'] = judge([res['typ']])
        summary['corners'] = judge(list(res.values()))
        summary['corner_fails'] = {k: m.get('fails') for k, m in res.items() if m.get('fails') or not m.get('ok')}
    if '--skip-mc' not in a:
        rc, samples = mc_study(name, design, n, seed)
        summary['mc'] = judge(samples)
        summary['mc_n'] = len(samples)
        summary['mc_seed'] = seed
        summary['mc_failed_samples'] = [s['_design'] for s in samples if s.get('fails') or not s.get('ok')][:20]
        json.dump(samples, open(os.path.join(outdir, 'mc_samples.json'), 'w'), default=float)
    if '--skip-clip' not in a:
        summary['clip_onset'] = clip_onset(design)
    verdict = True
    for part in ('typical', 'corners', 'mc'):
        if part in summary:
            verdict = verdict and all(v[1] is not False for v in summary[part].values())
    summary['verified'] = verdict if all(p in summary for p in ('typical', 'corners', 'mc')) else None
    json.dump(summary, open(os.path.join(outdir, 'summary.json'), 'w'), indent=1, default=float)
    print(json.dumps({k: summary[k] for k in summary if k in ('verified', 'corner_fails', 'mc_n')}, default=float))


if __name__ == '__main__':
    main()
