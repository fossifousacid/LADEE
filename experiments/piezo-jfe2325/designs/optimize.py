#!/usr/bin/env python3
"""Refine a design (sh or bh) with Dakota's NOWPAC: noise vs clean input swing.

    python3 designs/optimize.py sh --weights 1,0.8,0.6,0.4 --evals 120 --run ../runs/opt_sh

The variables are the physical choices in the design's equations (gain, JFET VDS, op-amp
stage gain k, loop crossover, RS, collector split and position, R1), not raw component
values. Each weight w is one NOWPAC study, in its own process, minimizing
    w log10(input noise) - (1 - w) log10(clean input swing)
subject to every SPEC.md line (all of measure.CONSTRAINTS but the slow overload and
start-up tests, which are checked on the results afterwards) and power <= POWER_CAP.
Noise is input-referred, so attenuating to cut THD costs noise. NOWPAC starts from the
equations' defaults, which are feasible, and keeps every step inside the constraints.
Every evaluation goes to <run>/<design>_w<w>.jsonl; the Pareto front is taken over all of
them (summary.py-style report at the end).
"""
import argparse, json, math, multiprocessing as mp, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'sim'))
import measure

POWER_CAP = 125.0       # mW, a little above the hand-sized designs' 115-119 mW
CONSTRAINTS = [c for c in measure.CONSTRAINTS if c[0] not in measure.SLOW] + [('power_mw', None, POWER_CAP)]

# name, lower, upper, maps the variable to the equations' keyword; start = equations' default
KNOBS = {
    'sh': [('gain_db', 6, 40, lambda x: ('gain_db', x)), ('vds', 1.5, 5, lambda x: ('vds', x)),
           ('log_k', math.log10(3), math.log10(30), lambda x: ('k', 10 ** x)),
           ('log_fu', 5, 6, lambda x: ('f_u', 10 ** x)), ('log_rs', 0, 2, lambda x: ('rs', 10 ** x)),
           ('split', 0.2, 0.8, lambda x: ('split', x)), ('vc_frac', 0.3, 0.7, lambda x: ('vc_frac', x)),
           ('log_r1', 2, 4, lambda x: ('r1', 10 ** x))],
    'bh': [('gain_db', 6, 40, lambda x: ('gain_db', x)), ('vds', 1.5, 5, lambda x: ('vds', x)),
           ('log_k', math.log10(3), math.log10(30), lambda x: ('k', 10 ** x)),
           ('split', 0.2, 0.8, lambda x: ('split', x)), ('vc_frac', 0.3, 0.7, lambda x: ('vc_frac', x)),
           ('log_r1', 2, 4, lambda x: ('r1', 10 ** x))],
}
START = {'gain_db': 20.0, 'vds': 2.4, 'log_k': 1.0, 'log_fu': math.log10(300e3), 'log_rs': math.log10(22),
         'split': 0.5, 'vc_frac': 0.5, 'log_r1': 3.0}


def evaluate(design, x):
    mod = __import__(design)
    kw = dict(f(x[n]) for n, lo, hi, f in KNOBS[design])
    body, facts = mod.body(mod.equations(**kw))
    try:
        r = measure.measure(body, facts, upto=5, swing=True)
    except Exception as e:
        r = dict(measure.PENALTY, stage=-1, error=repr(e)[:200])
    r.pop('times', None)
    return kw, r


def objective(r, w):
    swing = max(-r['neg_swing_v'], 1e-3)
    return w * math.log10(max(r['noise_uv'], 1e-3)) - (1 - w) * math.log10(swing)


def run_weight(design, w, evals, run):
    from dakota.study import Study, StudyConfig
    wd = os.path.join(run, f'{design}_w{w:g}'); os.makedirs(wd, exist_ok=True); os.chdir(wd)
    knobs = KNOBS[design]; names = [k[0] for k in knobs]
    log = open(os.path.join(run, f'{design}_w{w:g}.jsonl'), 'a')

    def cb(p):
        try:        # keep this sprite awake while the study runs (a no-op elsewhere)
            subprocess.run(['sprite-env', 'keep-awake', '--for', '15m'], capture_output=True, timeout=30)
        except Exception:
            pass
        x = dict(zip(names, p['cv']))
        t0 = time.time()
        kw, r = evaluate(design, x)
        log.write(json.dumps({'w': w, 'x': x, 'kw': kw, 'res': r, 's': round(time.time() - t0, 1)}, default=float) + '\n'); log.flush()
        return {'fns': [objective(r, w)] + [float(r[c[0]]) for c in CONSTRAINTS]}

    cfg = StudyConfig(); cfg.output.output_file, cfg.output.error_file = 'dakota.out', 'dakota.err'
    st = Study(cfg)
    v = st.variables(continuous_design={'count': len(knobs), 'descriptors': names,
                                        'lower_bounds': [k[1] for k in knobs], 'upper_bounds': [k[2] for k in knobs],
                                        'initial_point': [START[n] for n in names]})
    it = st.interface(analysis_drivers={'drivers': ['opt'], 'interface_type': {'python': {}}}, callback=cb)
    rs = st.responses(v, {'response_type': {'objective_functions': {'count': 1, 'nonlinear_inequality_constraints': {
        'count': len(CONSTRAINTS),
        'lower_bounds': [c[1] if c[1] is not None else -1e30 for c in CONSTRAINTS],
        'upper_bounds': [c[2] if c[2] is not None else 1e30 for c in CONSTRAINTS]}}},
        'gradient_type': {'no_gradients': True}, 'hessian_type': {'no_hessians': True},
        'descriptors': ['obj'] + [c[0] for c in CONSTRAINTS]})
    st.run(st.method.nowpac(st.model.simulation(v, it, rs), config={'max_function_evaluations': evals}))


def feasible(r):
    return r.get('stage', 0) >= 5 and all((lo is None or r[n] >= lo) and (hi is None or r[n] <= hi) for n, lo, hi in CONSTRAINTS)


def report(run, design):
    rows = []
    for f in sorted(os.listdir(run)):
        if f.startswith(design + '_w') and f.endswith('.jsonl'):
            rows += [json.loads(l) for l in open(os.path.join(run, f))]
    ok = [r for r in rows if feasible(r['res'])]

    def dominates(o, r):        # o no noisier, no less swing, and better in one of them
        a, b = o['res'], r['res']
        return (a['noise_uv'] <= b['noise_uv'] and a['neg_swing_v'] <= b['neg_swing_v']
                and (a['noise_uv'] < b['noise_uv'] or a['neg_swing_v'] < b['neg_swing_v']))

    front = [r for r in ok if not any(dominates(o, r) for o in ok)]
    front.sort(key=lambda r: r['res']['noise_uv'])
    print(f'{design}: {len(rows)} evaluations, {len(ok)} feasible, {len(front)} on the noise/swing Pareto front')
    for r in front:
        x = r['res']; dr = 20 * math.log10(-x['neg_swing_v'] / (x['noise_uv'] * 1e-6))
        print(f"  noise {x['noise_uv']:.3f} uV  swing {-x['neg_swing_v']:.2f} V  DR {dr:.1f} dB  gain {x['gain_db']:.1f} dB  THD {x['thd_pct']:.4f} %  "
              f"P {x['power_mw']:.0f} mW  | " + ' '.join(f'{k}={v:.3g}' for k, v in r['kw'].items()))
    json.dump(front, open(os.path.join(run, f'{design}_front.json'), 'w'), indent=1, default=float)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('design', choices=sorted(KNOBS))
    ap.add_argument('--weights', default='1,0.8,0.6,0.4')
    ap.add_argument('--evals', type=int, default=120)
    ap.add_argument('--run', required=True)
    a = ap.parse_args()
    run = os.path.abspath(a.run); os.makedirs(run, exist_ok=True)
    ws = [float(w) for w in a.weights.split(',')]
    ctx = mp.get_context('spawn')
    procs = [ctx.Process(target=run_weight, args=(a.design, w, a.evals, run)) for w in ws]
    for p in procs: p.start()
    for p in procs: p.join()
    report(run, a.design)


if __name__ == '__main__':
    main()
