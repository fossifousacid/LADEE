#!/usr/bin/env python3
"""Feasible set and Pareto frontier of an optimization study, with a plot.

    python3 scripts/pareto.py moga_opt [--db results/studies.sqlite] [--out results/pareto] [mark=<label>:<eval>]

Reads the study's evaluations from the study store (dakota/store.py), every
run of it, and the constraint bounds from its Dakota input. A design is
feasible when it ran and every constraint is inside its bound (the
constraints are worst cases over the optimizer's corners). The frontier is
the feasible designs that no other feasible design beats or ties on all four
objectives: noise, power and hum lower, swing higher. No design is picked:
the frontier is the deliverable (LESSONS.md).

Writes <out>.json (all feasible designs, frontier flagged, part values) and
<out>.png (pairwise views of the four objectives, frontier in blue).
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'dakota'))
import moga  # noqa: E402
import store  # noqa: E402
import study  # noqa: E402

OBJ_SENSE = {'noise_uv_max': 1, 'power_mw_max': 1, 'neg_swing_v_max': 1, 'hum_in_v_max': 1}  # all minimized
NAMES = list(OBJ_SENSE) + [c for c, _, _ in moga.CON]


def read_bounds(text):
    """{constraint descriptor: (lower, upper)} from a MOGA's stored study:
    the spec as JSON (Dakota 7 runs), or the Dakota input text (older runs)."""
    if text.lstrip().startswith('{'):
        con = json.loads(text)['responses']['response_type']['objective_functions'][
            'nonlinear_inequality_constraints']
        lo, hi = con['lower_bounds'], con['upper_bounds']
    else:
        lo = [float(x) for x in re.search(r'lower_bounds = ([^\n]+)', text).group(1).split()]
        hi = [float(x) for x in re.search(r'upper_bounds = ([^\n]+)', text).group(1).split()]
    return {n: (a, b) for n, a, b in zip([c for c, _, _ in moga.CON], lo, hi)}


def load(name, db=None):
    """(bounds, rows) of a study: per evaluation that ran, its objectives and
    constraints (worst cases over corners, as study.aggregate gives them),
    its part values under 'design' and its number under 'eval_id'."""
    run = store.last_run(name, db)
    if run is None:
        raise SystemExit(f'no study {name!r} in the store')
    rows = []
    for e in store.evals(name, db):
        try:
            vals = study.aggregate(e['result'], NAMES) if e.get('result') else None
        except KeyError:
            vals = None
        if vals is None:
            continue                     # a failed evaluation is not feasible
        r = dict(zip(NAMES, vals))
        r['eval_id'] = e['eval']
        r['design'] = e['design']
        rows.append(r)
    return read_bounds(run['dakota_input']), rows


def frontier(feas):
    keys = list(OBJ_SENSE)
    out = []
    for a in feas:
        dom = False
        for b in feas:
            if b is a:
                continue
            if all(b[k] <= a[k] for k in keys) and any(b[k] < a[k] for k in keys):
                dom = True
                break
        out.append(not dom)
    return out


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('mark=')]
    db = a[a.index('--db') + 1] if '--db' in a else None
    out = a[a.index('--out') + 1] if '--out' in a else os.path.join(ROOT, 'results', 'pareto')
    name = a[0]
    bounds, rows = load(name, db)
    feas = []
    seen = set()
    for r in rows:
        if all(lo <= r[n] <= hi for n, (lo, hi) in bounds.items()):
            key = tuple(sorted(r['design'].items()))
            if key in seen:      # the GA can evaluate a design twice; keep one
                continue
            seen.add(key)
            feas.append(r)
    flags = frontier(feas)
    recs = []
    for r, f in zip(feas, flags):
        recs.append({'eval_id': int(r['eval_id']), 'pareto': f, 'design': r['design'],
                     'noise_uv': r['noise_uv_max'], 'power_mw': r['power_mw_max'],
                     'swing_v': -r['neg_swing_v_max'], 'hum_in_v': r['hum_in_v_max'],
                     'constraints': {n: r[n] for n in bounds}})
    recs.sort(key=lambda x: (not x['pareto'], x['noise_uv']))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump({'study': name, 'source': store.DEFAULT_DB if db is None else db, 'evaluations_ran': len(rows), 'feasible': len(feas),
               'pareto': sum(flags), 'note': 'objectives and constraints are worst cases over corners_opt.json',
               'designs': recs}, open(out + '.json', 'w'), indent=1)
    print(f'{len(rows)} evaluations ran, {len(feas)} feasible, {sum(flags)} on the frontier -> {out}.json')
    plot(recs, out + '.png', marks=[x for x in sys.argv[1:] if x.startswith('mark=')])


def plot(recs, path, marks=()):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    blue, gray, ink, ink2 = '#257de0', '#b8b8b8', '#191919', '#666666'
    lab = {'noise_uv': 'Noise, worst corner (µV rms)', 'power_mw': 'Power, worst corner (mW)',
           'swing_v': 'Clean swing, worst corner (V rms)', 'hum_in_v': 'Hum, worst corner (V, input-referred)'}
    pairs = [('noise_uv', 'power_mw'), ('noise_uv', 'swing_v'), ('power_mw', 'swing_v'), ('noise_uv', 'hum_in_v')]
    named = {}
    for m in marks:                     # mark=<label>:<eval_id>
        k, v = m[5:].split(':')
        named[int(v)] = k
    fig, axs = plt.subplots(2, 2, figsize=(10, 8), dpi=150)
    for ax, (x, y) in zip(axs.flat, pairs):
        d = [r for r in recs if not r['pareto']]
        p = [r for r in recs if r['pareto']]
        ax.scatter([r[x] for r in d], [r[y] for r in d], s=22, c=gray, edgecolors='white', linewidths=1.2,
                   label='feasible, beaten on all four', zorder=2)
        ax.scatter([r[x] for r in p], [r[y] for r in p], s=34, c=blue, edgecolors='white', linewidths=1.2,
                   label='Pareto frontier (all four objectives)', zorder=3)
        for r in recs:
            if r['eval_id'] in named:
                ax.annotate(named[r['eval_id']], (r[x], r[y]), xytext=(6, 4), textcoords='offset points',
                            fontsize=9, color=ink)
        if y == 'hum_in_v':
            ax.set_yscale('log')
        ax.set_xlabel(lab[x], color=ink2, fontsize=9)
        ax.set_ylabel(lab[y], color=ink2, fontsize=9)
        ax.tick_params(which='both', colors=ink2, labelsize=8)
        ax.grid(color='#eeeeee', linewidth=0.8, zorder=0)
        for s in ('top', 'right'):
            ax.spines[s].set_visible(False)
        for s in ('left', 'bottom'):
            ax.spines[s].set_color('#cccccc')
    h, l = axs.flat[0].get_legend_handles_labels()
    fig.legend(h, l, loc='upper center', bbox_to_anchor=(0.5, 0.96), ncol=2, frameon=False, fontsize=9,
               labelcolor=ink)
    fig.suptitle('Feasible designs: every SPEC requirement met at all optimizer corners', y=0.995, fontsize=11,
                 color=ink)
    fig.text(0.5, 0.005, 'Lower is better for noise, power and hum; higher is better for swing. '
             'A blue point is beaten by no design on all four at once.', ha='center', fontsize=8, color=ink2)
    fig.tight_layout(rect=(0, 0.02, 1, 0.92))
    fig.savefig(path)
    print('plot ->', path)


if __name__ == '__main__':
    main()
