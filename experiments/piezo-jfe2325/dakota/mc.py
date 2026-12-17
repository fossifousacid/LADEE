#!/usr/bin/env python3
"""Monte Carlo of one design: a Dakota LHS study over the process spread,
the part tolerances, temperature and the board parasitics.

    python3 dakota/mc.py <name> '<design json>' [--n 100] [--seed 777] [--mode local] [--workers N]

Stored in the study store as mc_<name>. scripts/verify.py calls run().

Distributions (ASSUMPTIONS where SPEC.md gives a range only):
- IDSS, pinch-off, the pair mismatch and the piezo capacitance: normal, the
  SPEC.md range as +-3 sigma, truncated at the range.
- Each part: normal, its tolerance class (sims/circuit.TOL) as +-3 sigma.
- Temperature: uniform -40 to 70 C. Board parasitics: one scale factor,
  uniform 0.5 to 1.5 on every parasitic value.

Only the uncertain variables go to Dakota; the design itself is added to
every sample in Python (study.run's `fixed`).
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'sims'))
sys.path.insert(0, os.path.join(ROOT, 'specs'))
import circuit, preflight, study  # noqa: E402

METRICS = [r[3] for r in preflight.REQS if r[3]]
NORMAL = [  # name, mean, sigma, lower, upper
    ('idss', 360e-6, 140e-6 / 3, 220e-6, 500e-6), ('vp', 1.0, 0.2 / 3, 0.8, 1.2),
    ('d_idss', 0.0, 0.05 / 3, -0.05, 0.05), ('d_vp', 0.0, 0.03 / 3, -0.03, 0.03),
    ('cpz', 1e-9, 0.2e-9 / 3, 0.8e-9, 1.2e-9)]
UNIFORM = [('temp', -40.0, 70.0), ('par_scale', 0.5, 1.5)]


def spec(design, n, seed):
    """The LHS study for this design, as data for study.run (Dakota 7's
    Python API takes each block's options as the dict form of its JSON input)."""
    norm = list(NORMAL)
    for part, cls in circuit.parts(design).items():   # every part this design fits
        t = circuit.TOL[cls]
        norm.append((f'm_{part}', 1.0, t / 3, 1 - t, 1 + t))
    col = lambda rows, i: [float(r[i]) for r in rows]
    return {
        'method': {'sampling': {'sample_type': {'lhs': True}, 'samples': n, 'seed': seed}},
        'variables': {
            'normal_uncertain': {'count': len(norm), 'means': col(norm, 1), 'std_deviations': col(norm, 2),
                                 'lower_bounds': col(norm, 3), 'upper_bounds': col(norm, 4),
                                 'descriptors': [x[0] for x in norm]},
            'uniform_uncertain': {'count': len(UNIFORM), 'lower_bounds': col(UNIFORM, 1),
                                  'upper_bounds': col(UNIFORM, 2), 'descriptors': [x[0] for x in UNIFORM]}},
        'responses': {'response_type': {'response_functions': {'count': len(METRICS)}},
                      'descriptors': list(METRICS),
                      'gradient_type': {'no_gradients': True}, 'hessian_type': {'no_hessians': True}},
    }


def run(name, design, n=100, seed=777, mode='local', workers=None, db=None):
    """Run the Monte Carlo of `design`; returns the run id in the store."""
    return study.run(f'mc_{name}', spec(design, n, seed), 'piezo', fail_values=[-999.0] * len(METRICS),
                     fixed=design, mode=mode, workers=workers, db=db, seed=seed, batch_size=n)


def samples(name, run_id=None, db=None):
    """The stored samples of mc_<name>: per sample, the metrics plus its
    full design under '_design' (a failed sample has ok False)."""
    import store
    out = []
    for e in store.evals(f'mc_{name}', db, run_id):
        r = e.get('result')
        m = r['corners'][0]['metrics'] if r else {'ok': False}
        m = {k: v for k, v in m.items() if k != 'swing_sweep'}
        m['_design'] = e['design']
        out.append(m)
    return out


if __name__ == '__main__':
    a = sys.argv[1:]
    opt = lambda k, d: a[a.index(k) + 1] if k in a else d
    w = opt('--workers', None)
    run(a[0], json.loads(a[1]), n=int(opt('--n', 100)), seed=int(opt('--seed', 777)),
        mode=opt('--mode', 'local'), workers=int(w) if w else None)
