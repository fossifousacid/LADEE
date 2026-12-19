#!/usr/bin/env python3
"""Refine a design (se_hybrid_cascode or balanced_hybrid_cascode): Dakota pareto_set over COBYLA, noise vs clean input swing.

    python3 designs/optimize.py se_hybrid_cascode --run runs/se_hybrid_cascode

The variables are the physical choices in the design's equations (gain, JFET VDS, op-amp
stage gain k, loop crossover, RS, collector split and position, R1), not raw component
values. Two objectives: log10(input noise, uV) and -log10(clean input swing, V).
Dakota's pareto_set runs COBYLA once per weighting of the two (pareto_set over NOWPAC crashes
in Dakota 7.0: its adapter indexes past the recast response count); every SPEC.md line (all of
measure.CONSTRAINTS but the slow overload and start-up tests) and power <= POWER_CAP are
constraints. Noise is input-referred, so attenuating to cut THD costs noise.

COBYLA takes one step size for all variables, so the knobs span comparable ranges (gain is in
units of 10 dB). Output is Dakota's own: the optimum per weighting in <run>/dakota.out and
every evaluation in dakota.rst, which dakota_restart_util turns into <run>/evals.dat
(annotated tabular data with the variable and response names).
"""
import argparse, math, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'sim'))
import measure

POWER_CAP = 125.0       # mW, a little above the hand-sized designs' 115-119 mW
CONSTRAINTS = [c for c in measure.CONSTRAINTS if c[0] not in measure.SLOW] + [('power_mw', None, POWER_CAP)]
WEIGHTS = [1.0, 0.8, 0.6, 0.4, 0.2]      # weight on log noise; the rest on log swing

# name, lower, upper, maps the variable to the equations' keyword
KNOBS = {
    'se_hybrid_cascode': [('gain_10db', 0.6, 4.0, lambda x: ('gain_db', 10 * x)), ('vds', 1.5, 5, lambda x: ('vds', x)),
           ('log_k', math.log10(3), math.log10(30), lambda x: ('k', 10 ** x)),
           ('log_fu', 5, 6, lambda x: ('f_u', 10 ** x)), ('log_rs', 0, 2, lambda x: ('rs', 10 ** x)),
           ('split', 0.2, 0.8, lambda x: ('split', x)), ('vc_frac', 0.3, 0.7, lambda x: ('vc_frac', x)),
           ('log_r1', 2, 4, lambda x: ('r1', 10 ** x))],
    'balanced_hybrid_cascode': [('gain_10db', 0.6, 4.0, lambda x: ('gain_db', 10 * x)), ('vds', 1.5, 5, lambda x: ('vds', x)),
           ('log_k', math.log10(3), math.log10(30), lambda x: ('k', 10 ** x)),
           ('split', 0.2, 0.8, lambda x: ('split', x)), ('vc_frac', 0.3, 0.7, lambda x: ('vc_frac', x)),
           ('log_r1', 2, 4, lambda x: ('r1', 10 ** x))],
}
START = {'gain_10db': 2.0, 'vds': 2.4, 'log_k': 1.0, 'log_fu': math.log10(300e3), 'log_rs': math.log10(22),
         'split': 0.5, 'vc_frac': 0.5, 'log_r1': 3.0}


def evaluate(design, x):
    mod = __import__(design)
    body, facts = mod.body(mod.equations(**dict(f(x[n]) for n, lo, hi, f in KNOBS[design])))
    try:
        return measure.measure(body, facts, upto=5, swing=True)
    except Exception:
        return dict(measure.PENALTY, stage=-1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('design', choices=sorted(KNOBS))
    ap.add_argument('--evals', type=int, default=80, help='COBYLA evaluations per weighting')
    ap.add_argument('--weights', default=','.join(f'{w:g}' for w in WEIGHTS), help='weights on log noise')
    ap.add_argument('--run', required=True)
    a = ap.parse_args()
    weights = [float(w) for w in a.weights.split(',')]
    from dakota.study import Study, StudyConfig
    os.makedirs(a.run, exist_ok=True); os.chdir(a.run)
    knobs = KNOBS[a.design]; names = [k[0] for k in knobs]

    def callback(p):
        try:        # keep this sprite awake while the study runs (a no-op elsewhere)
            subprocess.run(['sprite-env', 'keep-awake', '--for', '15m'], capture_output=True, timeout=30)
        except Exception:
            pass
        r = evaluate(a.design, dict(zip(names, p['cv'])))
        return {'fns': [math.log10(max(r['noise_uv'], 1e-3)), -math.log10(max(-r['neg_swing_v'], 1e-3))] +
                       [float(r[c[0]]) for c in CONSTRAINTS]}

    cfg = StudyConfig()
    cfg.output.output_file, cfg.output.error_file = 'dakota.out', 'dakota.err'
    st = Study(cfg)
    v = st.variables(continuous_design={'count': len(knobs), 'descriptors': names,
                                        'lower_bounds': [k[1] for k in knobs], 'upper_bounds': [k[2] for k in knobs],
                                        'initial_point': [START[n] for n in names]})
    it = st.interface(analysis_drivers={'drivers': ['opt'], 'interface_type': {'python': {}}}, callback=callback)
    rs = st.responses(v, {'response_type': {'objective_functions': {'count': 2, 'nonlinear_inequality_constraints': {
        'count': len(CONSTRAINTS),
        'lower_bounds': [c[1] if c[1] is not None else -1e30 for c in CONSTRAINTS],
        'upper_bounds': [c[2] if c[2] is not None else 1e30 for c in CONSTRAINTS]}}},
        'gradient_type': {'no_gradients': True}, 'hessian_type': {'no_hessians': True},
        'descriptors': ['log10_noise_uV', 'neg_log10_swing_V'] + [c[0] for c in CONSTRAINTS]})
    inner = st.method.coliny_cobyla(st.model.simulation(v, it, rs), id_method='COBYLA', max_function_evaluations=a.evals,
                                    initial_delta=0.3, variable_tolerance=0.01)
    st.run(st.method.pareto_set(inner, id_method='PARETO', sub_method={'method_pointer': 'COBYLA'},
                                weight_sets=[x for w in weights for x in (w, 1 - w)]))
    subprocess.run(['dakota_restart_util', 'to_tabular', 'dakota.rst', 'evals.dat'], check=True, capture_output=True)


if __name__ == '__main__':
    main()
