#!/usr/bin/env python3
"""Rerun a stored Monte Carlo study on today's Dakota, and compare the two.

    pz-dakota-python scripts/rerun_mc.py run mc_A [--as mc_A_rerun] [--mode local] [--workers N]
    python3 scripts/rerun_mc.py compare mc_A mc_A_rerun [--old-dat mc_A.dat]

`run` takes the old run's Dakota input text from the store (its sampling
method, seed and sample count, every uncertain variable with its
distribution, and the design it held fixed as continuous_state) and runs the
same study again through dakota/study.py, stored under a new name. The
uncertain variables are the old ones, not what dakota/mc.py would write for
the design today, so the comparison tests the Dakota side and not changes in
which parts the simulator fits.

`compare` sets the two runs side by side: per requirement, how many samples
passed; per input variable and per metric, the spread (quantiles and a
two-sample Kolmogorov-Smirnov distance). A new Dakota version may draw
different LHS points from the same seed, so samples are compared as
distributions and pass rates, not one by one; where the draws do match, it
says so.
"""
import json, math, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'dakota'))
sys.path.insert(0, os.path.join(ROOT, 'specs'))
import store  # noqa: E402


def parse_freeform(text):
    """{'n', 'seed', 'normal': [(name, mean, sd, lo, hi)], 'uniform': [(name, lo, hi)],
    'fixed': {name: value}, 'metrics': [...]} from an old sampling input."""
    t = re.sub(r'#.*', '', text)

    def block(start, end):
        m = re.search(start + r'([\s\S]*?)(?=' + end + ')', t)
        return m.group(1) if m else ''

    def nums(b, key):
        m = re.search(key + r'\s*=?\s*((?:\s*[-+0-9.eE]+)+)', b)
        return [float(x) for x in m.group(1).split()] if m else []

    def strs(b, key):
        m = re.search(key + r'\s*=?\s*((?:\s*\'[^\']*\')+)', b)
        return re.findall(r"'([^']*)'", m.group(1)) if m else []

    nb = block(r'normal_uncertain\s*=\s*\d+', r'uniform_uncertain|continuous_state|interface')
    ub = block(r'uniform_uncertain\s*=\s*\d+', r'normal_uncertain|continuous_state|interface')
    sb = block(r'continuous_state\s*=\s*\d+', r'interface|responses')
    rb = block(r'responses', r'$')
    normal = list(zip(strs(nb, 'descriptors'), nums(nb, 'means'), nums(nb, 'std_deviations'),
                      nums(nb, 'lower_bounds'), nums(nb, 'upper_bounds')))
    uniform = list(zip(strs(ub, 'descriptors'), nums(ub, 'lower_bounds'), nums(ub, 'upper_bounds')))
    fixed = dict(zip(strs(sb, 'descriptors'), nums(sb, 'initial_state')))
    return {'n': int(re.search(r'samples\s*=\s*(\d+)', t).group(1)),
            'seed': int(re.search(r'seed\s*=\s*(\d+)', t).group(1)),
            'normal': normal, 'uniform': uniform, 'fixed': fixed, 'metrics': strs(rb, 'descriptors')}


def spec_of(old):
    col = lambda rows, i: [float(r[i]) for r in rows]
    return {
        'method': {'sampling': {'sample_type': {'lhs': True}, 'samples': old['n'], 'seed': old['seed']}},
        'variables': {
            'normal_uncertain': {'count': len(old['normal']), 'means': col(old['normal'], 1),
                                 'std_deviations': col(old['normal'], 2), 'lower_bounds': col(old['normal'], 3),
                                 'upper_bounds': col(old['normal'], 4), 'descriptors': [x[0] for x in old['normal']]},
            'uniform_uncertain': {'count': len(old['uniform']), 'lower_bounds': col(old['uniform'], 1),
                                  'upper_bounds': col(old['uniform'], 2),
                                  'descriptors': [x[0] for x in old['uniform']]}},
        'responses': {'response_type': {'response_functions': {'count': len(old['metrics'])}},
                      'descriptors': old['metrics'],
                      'gradient_type': {'no_gradients': True}, 'hessian_type': {'no_hessians': True}},
    }


def run(old_name, new_name, mode='local', workers=None):
    import study
    r = store.last_run(old_name)
    old = parse_freeform(r['dakota_input'])
    spec = spec_of(old)
    print(f"{old_name}: {old['n']} LHS samples, seed {old['seed']}, {len(old['normal'])} normal + "
          f"{len(old['uniform'])} uniform variables, {len(old['fixed'])} fixed parts -> {new_name}")
    return study.run(new_name, spec, 'piezo', fail_values=[-999.0] * len(old['metrics']),
                     fixed=old['fixed'], mode=mode, workers=workers, seed=old['seed'], batch_size=old['n'])


# ------------------------------------------------------------------ compare
def samples(name, dat=None):
    """[(inputs, metrics or None)] of the last run of `name`. Runs stored
    before the store kept each sample's temperature lack it; `dat`, the old
    run's Dakota tabular file, fills the sampled inputs in from there."""
    run_id = store.last_run(name)['run_id']
    out = []
    for e in store.evals(name, None, run_id):
        res = e.get('result')
        m = res['corners'][0]['metrics'] if res else None
        out.append((dict(e['design'], _eval=e['eval']), m))
    if dat:
        rows = [l.split() for l in open(dat) if l.strip()]
        head = rows[0]
        by_id = {int(r[0]): r for r in rows[1:]}
        for d, _ in out:
            r = by_id[d['_eval']]
            for k, v in zip(head[2:], r[2:]):
                try:
                    d[k] = float(v)
                except ValueError:
                    pass
    return out


def ks(a, b):
    """Two-sample Kolmogorov-Smirnov distance and its asymptotic p-value."""
    a, b = sorted(a), sorted(b)
    if not a or not b:
        return float('nan'), float('nan')
    i = j = 0
    d = 0.0
    while i < len(a) and j < len(b):
        x = min(a[i], b[j])
        while i < len(a) and a[i] <= x:
            i += 1
        while j < len(b) and b[j] <= x:
            j += 1
        d = max(d, abs(i / len(a) - j / len(b)))
    n = len(a) * len(b) / (len(a) + len(b))
    if d * math.sqrt(n) < 0.3:
        return d, 1.0
    lam = (math.sqrt(n) + 0.12 + 0.11 / math.sqrt(n)) * d
    p = 2 * sum((-1) ** (k - 1) * math.exp(-2 * k * k * lam * lam) for k in range(1, 101))
    return d, min(1.0, max(0.0, p))


def q(xs, f):
    xs = sorted(xs)
    if not xs:
        return float('nan')
    k = (len(xs) - 1) * f
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def compare(old_name, new_name, old_dat=None):
    import preflight
    A, B = samples(old_name, old_dat), samples(new_name)
    print(f'{old_name}: {len(A)} samples, {sum(m is None for _, m in A)} with no result; '
          f'{new_name}: {len(B)} samples, {sum(m is None for _, m in B)} with no result')
    # pass rates per requirement
    print('\npass rate per requirement (old -> new)')
    for rid, _text, kind, metric, worst, limit, _ in preflight.REQS:
        if kind not in ('hard', 'safety') or not metric:
            continue
        def rate(S):
            vals = [m.get(metric) for _, m in S if m]
            ok = [v for v in vals if isinstance(v, (int, float)) and preflight.passes(v, worst, limit)]
            return len(ok), len(vals)
        (pa, na), (pb, nb) = rate(A), rate(B)
        print(f'  {rid:13s} {pa:3d}/{na:<3d} -> {pb:3d}/{nb:<3d}')
    # inputs
    keys = sorted(k for k in A[0][0] if k in B[0][0] and k != '_eval' and isinstance(A[0][0][k], (int, float))
                  and len({d[k] for d, _ in A}) > 1)
    # Dakota numbers its samples; compare sample i with sample i
    a_by, b_by = {d['_eval']: d for d, _ in A}, {d['_eval']: d for d, _ in B}
    same = all(abs(a_by[i][k] - b_by[i][k]) <= 1e-8 * max(1e-30, abs(a_by[i][k]))
               for i in a_by if i in b_by for k in keys)
    print(f'\nsampled inputs: {len(keys)} variables; draws identical sample by sample: {same}')
    print('  variable          KS d     p      median old/new          5%..95% old            5%..95% new')
    for k in keys:
        a, b = [d[k] for d, _ in A], [d[k] for d, _ in B]
        d, p = ks(a, b)
        print(f'  {k:14s} {d:7.3f} {p:6.3f}  {q(a, .5):10.4g} {q(b, .5):10.4g}  '
              f'{q(a, .05):10.4g}..{q(a, .95):<10.4g} {q(b, .05):10.4g}..{q(b, .95):<10.4g}')
    # metrics
    mkeys = [k for k in (A[0][1] or {}) if isinstance((A[0][1] or {}).get(k), (int, float))
             and not isinstance(A[0][1][k], bool)]
    print('\nmetrics')
    print('  metric            KS d     p      median old/new          5%..95% old            5%..95% new')
    for k in mkeys:
        a = [m[k] for _, m in A if m and isinstance(m.get(k), (int, float))]
        b = [m[k] for _, m in B if m and isinstance(m.get(k), (int, float))]
        d, p = ks(a, b)
        print(f'  {k:14s} {d:7.3f} {p:6.3f}  {q(a, .5):10.4g} {q(b, .5):10.4g}  '
              f'{q(a, .05):10.4g}..{q(a, .95):<10.4g} {q(b, .05):10.4g}..{q(b, .95):<10.4g}')


if __name__ == '__main__':
    a = sys.argv[1:]
    opt = lambda k, d: a[a.index(k) + 1] if k in a else d
    if a and a[0] == 'run':
        w = opt('--workers', None)
        run(a[1], opt('--as', a[1] + '_rerun'), opt('--mode', 'local'), int(w) if w else None)
    elif a and a[0] == 'compare':
        compare(a[1], a[2], opt('--old-dat', None))
    else:
        print(__doc__)
