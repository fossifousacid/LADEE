#!/usr/bin/env python3
"""Run a Dakota MOGA over one core, through Dakota's Python API.

    python3 sim/study.py diff --evals 20000 --pop 200 --run runs/diff_1

Variables come from cores.CORES and slots.py (per slot: a discrete type and
log10 R, C, L). Dakota hands each generation to the callback as a batch;
the batch is simulated in parallel (measure.py), and every evaluation is
appended to <run>/evals.jsonl.
"""
import argparse, json, os, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cores, measure, references, slots

from measure import CONSTRAINTS, OBJECTIVES
BIG = 1e30


def variables(core):
    c = cores.CORES[core]
    cont = []
    for s in c['slots']:
        cont += [(f'{s}_r', *slots.LOG_R), (f'{s}_c', *slots.LOG_C), (f'{s}_l', *slots.LOG_L)]
    cont += [(k, lo, hi) for k, (lo, hi) in c['continuous'].items()]
    disc = [(f'{s}_t', 0, len(slots.TYPES) - 1) for s in c['slots']]
    disc += [(k, min(v), max(v)) for k, v in c['discrete'].items()]
    return cont, disc


def evaluate(core, v):
    """One candidate -> every measurement (penalties if it cannot be simulated)."""
    t0 = time.time()
    try:
        body, facts = cores.circuit(core, v)
        res = measure.measure(body, facts)
    except Exception as e:
        res = dict(measure.PENALTY, stage=-1, error=repr(e)[:300])
    res['seconds'] = round(time.time() - t0, 1)
    return res


def keep_awake():
    """Hold this sprite awake for 15 min (renewed every batch); a no-op elsewhere."""
    try:
        subprocess.run(['sprite-env', 'keep-awake', '--for', '15m'], capture_output=True, timeout=30)
    except Exception:
        pass


def manifest(a):
    here = os.path.dirname(os.path.abspath(__file__))
    git = lambda *c: subprocess.run(['git', '-C', here, *c], capture_output=True, text=True).stdout.strip()
    return {'core': a.core, 'evals': a.evals, 'pop': a.pop, 'seed': a.seed, 'workers': a.workers,
            'seed_with': a.seed_with, 'niche': a.niche,
            'commit': git('rev-parse', 'HEAD'), 'dirty': bool(git('status', '--porcelain', '--', '..')),
            'started': time.strftime('%Y-%m-%dT%H:%M:%S%z')}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('core', choices=sorted(cores.CORES))
    ap.add_argument('--evals', type=int, default=20000)
    ap.add_argument('--pop', type=int, default=200)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--workers', type=int, default=os.cpu_count() - 1)
    ap.add_argument('--run', required=True, help='run folder (created)')
    ap.add_argument('--seed-with', default='', help='reference designs to start from, e.g. t3,t5 (sim/references.py)')
    ap.add_argument('--niche', type=float, default=0.0, help='radial niching radius, fraction of each objective range')
    a = ap.parse_args()

    from dakota.study import Study, StudyConfig
    os.makedirs(a.run, exist_ok=True)
    info = manifest(a)
    os.chdir(a.run)
    json.dump(info, open('run.json', 'w'), indent=1)
    cont, disc = variables(a.core)
    names = [x[0] for x in cont], [x[0] for x in disc]
    log = open('evals.jsonl', 'a')
    pool = ProcessPoolExecutor(a.workers)

    def callback(batch):
        batch = batch if isinstance(batch, list) else [batch]
        keep_awake()
        vs = [dict(zip(names[0], p['cv'])) | dict(zip(names[1], p['div'])) for p in batch]
        out = []
        for p, v, res in zip(batch, vs, pool.map(evaluate, [a.core] * len(vs), vs)):
            log.write(json.dumps({'eval': p.get('eval_id'), 'core': a.core, 'vars': v, 'res': res}, default=float) + '\n')
            out.append({'fns': [float(res[k]) for k in OBJECTIVES + [c[0] for c in CONSTRAINTS]]})
        log.flush()
        return out

    cfg = StudyConfig()
    cfg.output.output_file, cfg.output.error_file = 'dakota.out', 'dakota.err'
    st = Study(cfg)
    var = st.variables(
        continuous_design={'count': len(cont), 'descriptors': names[0],
                           'lower_bounds': [x[1] for x in cont], 'upper_bounds': [x[2] for x in cont]},
        discrete_design_range={'count': len(disc), 'descriptors': names[1],
                               'lower_bounds': [x[1] for x in disc], 'upper_bounds': [x[2] for x in disc]})
    iface = st.interface(analysis_drivers={'drivers': ['ladee'], 'interface_type': {'python': {}}},
                         callback=callback, concurrency={'batch': {'size': a.pop}})
    resp = st.responses(var, {
        'response_type': {'objective_functions': {
            'count': len(OBJECTIVES),
            'nonlinear_inequality_constraints': {
                'count': len(CONSTRAINTS),
                'lower_bounds': [c[1] if c[1] is not None else -BIG for c in CONSTRAINTS],
                'upper_bounds': [c[2] if c[2] is not None else BIG for c in CONSTRAINTS]}}},
        'gradient_type': {'no_gradients': True}, 'hessian_type': {'no_hessians': True},
        'descriptors': OBJECTIVES + [c[0] for c in CONSTRAINTS]})
    model = st.model.simulation(var, iface, resp)
    config = {'max_function_evaluations': a.evals, 'seed': a.seed, 'population_size': a.pop}
    if a.seed_with:     # starting designs; JEGA fills the rest of the population at random
        with open('seeds.dat', 'w') as f:
            for name in a.seed_with.split(','):
                v = references.REFERENCES[a.core][name]
                f.write(' '.join(repr(float(v[n])) for n in names[0]) + ' ' +
                        ' '.join(str(int(v[n])) for n in names[1]) + '\n')
        config['initialization_type'] = {'flat_file': 'seeds.dat'}
    if a.niche:
        config['niching_type'] = {'radial': [a.niche] * len(OBJECTIVES)}
    st.run(st.method.moga(model, config=config))
    pool.shutdown()


if __name__ == '__main__':
    main()
