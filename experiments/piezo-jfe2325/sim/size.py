"""Sizing layer: tune the values of one fixed topology with Dakota's mesh-adaptive search.

Only the values the topology actually uses are variables, each over its role's
range (menu.ROLE_RANGES). Candidates are judged on measure.py's fast checks
(bias, AC at both loads, noise, hum, idle, step, THD at 10-100 mV), through one graded score (merit): a large
penalty per fast stage not reached, plus how far the measured fast constraints
are missed, plus input noise once it is measured. A circuit that gets further is
always better; within a stage, closer is better. The search starts from the
middle of every range (a GA did far worse here: it rarely reached a biased
circuit in 300 evaluations, where MADS got there in ~120). Run in its own process.
"""
import json, math, os, random, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cores, measure, menu, slots

FAST = ['gain_db', 'lo_corner_oct', 'hi_corner_oct', 'flatness_db', 'passband_peak_db', 'sat_margin_v', 'dc_headroom_v',
        'idle_drift_v', 'overshoot_pct', 'thd_pct']
FAST_STAGE = 5      # measure.measure(upto=5): bias, AC, noise, hum, idle, step, THD at 10-100 mV
FAST_CONSTRAINTS = [c for c in measure.CONSTRAINTS if c[0] in FAST]


def variables(core, disc, types):
    """(name, lo, hi) of every value this topology uses."""
    out = []
    for s, t in sorted(types.items()):
        rr, cr, lr = menu.ROLE_RANGES[menu.ROLES[s]]
        if 'R' in t: out.append((f'{s}_r', *rr))
        if 'C' in t: out.append((f'{s}_c', *cr))
        if 'L' in t: out.append((f'{s}_l', *lr))
    if types.get('ar') not in (None, 'open') or types.get('rn') not in (None, 'open'):
        out.append(('vref', 0.5, 17.5))
    if core == 'diff' and disc['outmode'] == 0:
        out.append(('log_k3', -1.0, 1.0))
    return out


def design(core, disc, types, values):
    """Full Dakota-style variable dict for cores.circuit()."""
    v = {}
    for s in cores.CORES[core]['slots']:
        v.update({f'{s}_t': slots.TYPES.index(types.get(s, 'open')), f'{s}_r': 3.0, f'{s}_c': -9.0, f'{s}_l': -3.0})
    v.update({'vref': 3.0, 'log_k3': 0.0}, **disc)
    v.update(values)
    return v


MEASURED_BY_STAGE = {1: {'sat_margin_v', 'dc_headroom_v'},
                     2: {'sat_margin_v', 'dc_headroom_v', 'gain_db', 'lo_corner_oct', 'hi_corner_oct',
                         'flatness_db', 'passband_peak_db'},
                     3: {'sat_margin_v', 'dc_headroom_v', 'gain_db', 'lo_corner_oct', 'hi_corner_oct',
                         'flatness_db', 'passband_peak_db'},
                     4: set(FAST) - {'thd_pct'}}


def merit(res):
    stage = min(res.get('stage', 0), FAST_STAGE)
    if stage == 1:      # op amp stuck at a rail: score how far past the rail an ideal op amp would go
        return 1000.0 * (FAST_STAGE - 1) + min(900.0, 100.0 * math.log10(1.0 + max(res.get('dc_overdrive_v', 1e6), 0.0) / 0.1))
    measured = MEASURED_BY_STAGE.get(stage, set(FAST)) if stage < FAST_STAGE else set(FAST)
    v = violation(res, [c for c in FAST_CONSTRAINTS if c[0] in measured])
    return 1000.0 * (FAST_STAGE - stage) + 10.0 * min(v, 99.0) + (res['noise_uv'] if stage >= 3 else 0.0)


def violation(res, constraints=FAST_CONSTRAINTS):
    tot = 0.0
    for n, lo, hi in constraints:
        x = res[n]
        tot += max(0.0, (lo - x) if lo is not None else 0.0) + max(0.0, (x - hi) if hi is not None else 0.0)
    return tot


def size(core, disc, types, workdir, evals=250, seed=1, start='center'):
    """Run MADS from the middle of every range ('center') or a random point ('random');
    return the best design found and its fast measurements."""
    from dakota.study import Study, StudyConfig
    os.makedirs(workdir, exist_ok=True)
    os.chdir(workdir)
    var = variables(core, disc, types)
    names = [x[0] for x in var]
    rnd = random.Random(seed)
    init = [(x[1] + x[2]) / 2 if start == 'center' else rnd.uniform(x[1], x[2]) for x in var]
    log = []

    def callback(p):
        values = dict(zip(names, p['cv']))
        try:
            body, facts = cores.circuit(core, design(core, disc, types, values))
            res = measure.measure(body, facts, upto=FAST_STAGE)
        except Exception as e:
            res = dict(measure.PENALTY, stage=-1, error=repr(e)[:200])
        log.append((values, res))
        return {'fns': [merit(res)]}

    cfg = StudyConfig()
    cfg.output.output_file, cfg.output.error_file = 'dakota.out', 'dakota.err'
    st = Study(cfg)
    v = st.variables(continuous_design={'count': len(var), 'descriptors': names,
                                        'lower_bounds': [x[1] for x in var], 'upper_bounds': [x[2] for x in var],
                                        'initial_point': init})
    iface = st.interface(analysis_drivers={'drivers': ['size'], 'interface_type': {'python': {}}}, callback=callback)
    resp = st.responses(v, {'response_type': {'objective_functions': {'count': 1}},
                            'gradient_type': {'no_gradients': True}, 'hessian_type': {'no_hessians': True},
                            'descriptors': ['merit']})
    st.run(st.method.mesh_adaptive_search(st.model.simulation(v, iface, resp),
                                          config={'max_function_evaluations': evals, 'seed': seed}))
    best_values, best = min(log, key=lambda e: (violation(e[1]), e[1]['noise_uv']))
    return {'values': best_values, 'fast': best, 'evals': len(log),
            'fast_ok': best.get('stage', 0) >= FAST_STAGE and violation(best) == 0, 'start': start, 'reached_gain': sum(1 for _, r in log if 0 <= r['gain_db'] <= 40)}


if __name__ == '__main__':
    # size.py '<json: {"core":..., "disc":{...}, "types":{...}}>' workdir
    t = json.loads(sys.argv[1])
    t0 = time.time()
    r = size(t['core'], t['disc'], t['types'], sys.argv[2])
    print(json.dumps({k: r[k] for k in ('fast_ok', 'evals', 'reached_gain')} |
                     {'noise_uv': r['fast']['noise_uv'], 'gain_db': r['fast']['gain_db'], 'seconds': round(time.time() - t0)}))
