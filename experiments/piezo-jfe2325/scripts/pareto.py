#!/usr/bin/env python3
"""Feasible set and Pareto frontier of an optimization run, with a plot.

    python3 scripts/pareto.py dakota/moga_opt/run_local [--out results/pareto]

Reads Dakota's tabular file (every evaluation, variables and responses) and
the study's bounds. A design is feasible when every constraint is inside its
bound (the constraints are worst cases over the optimizer's corners). The
frontier is the feasible designs that no other feasible design beats or
ties on all four objectives: noise, power and hum lower, swing higher.
No design is picked: the frontier is the deliverable (LESSONS.md).

Writes <out>.json (all feasible designs, frontier flagged, part values) and
<out>.png (pairwise views of the four objectives, frontier in blue).
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'dakota'))
import make_studies as ms  # noqa: E402

OBJ_SENSE = {'noise_uv_max': 1, 'power_mw_max': 1, 'neg_swing_v_max': 1, 'hum_in_v_max': 1}  # all minimized


def read_bounds(infile):
    s = open(infile).read()
    lo = [float(x) for x in re.search(r'lower_bounds = ([^\n]+)', s).group(1).split()]
    hi = [float(x) for x in re.search(r'upper_bounds = ([^\n]+)', s).group(1).split()]
    names = [c for c, _, _ in ms.CON]
    return {n: (a, b) for n, a, b in zip(names, lo, hi)}


def parts(row):
    if 'design' in row:                  # read from evals.jsonl: part values already
        return dict(row['design'])
    d = {n: row[n] for n, _, _ in ms.VARS}
    for name, (base, vals, _doc) in ms.RATIOS.items():
        r = d.pop(name + '_ratio')
        d[name] = min(vals, key=lambda x: abs(x - r * d[base]))
    return d


def load(run):
    rows = []
    with open(os.path.join(run, 'moga_opt.dat')) as f:
        head = f.readline().lstrip('%').split()
        for line in f:
            t = line.split()
            r = {}
            for k, v in zip(head, t):
                try:
                    r[k] = float(v)
                except ValueError:
                    r[k] = v
            rows.append(r)
    return rows


def load_jsonl(run):
    """Rows from the driver's own record, scored with the driver's own
    aggregate(): for a run stopped before Dakota wrote its table."""
    import driver
    names = list(OBJ_SENSE) + [c for c, _, _ in ms.CON]
    rows = []
    for l in open(os.path.join(run, 'evals.jsonl')):
        e = json.loads(l)
        try:
            vals = driver.aggregate(e['result'], names) if e.get('result') else None
        except KeyError:
            vals = None
        if vals is None:
            continue                     # a failed evaluation is not feasible
        r = dict(zip(names, vals))
        r['eval_id'] = float(e['eval'])
        r['design'] = e['design']
        rows.append(r)
    return rows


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
    run = sys.argv[1]
    out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else os.path.join(ROOT, 'results', 'pareto')
    bounds = read_bounds(os.path.join(run, 'moga_opt.in'))
    rows = load(run)
    source = 'moga_opt.dat'
    if not rows:
        rows, source = load_jsonl(run), 'evals.jsonl'
    feas = []
    seen = set()
    for r in rows:
        if all(lo <= r[n] <= hi for n, (lo, hi) in bounds.items()):
            key = tuple(sorted(parts(r).items()))
            if key in seen:      # the GA can evaluate a design twice; keep one
                continue
            seen.add(key)
            feas.append(r)
    flags = frontier(feas)
    recs = []
    for r, f in zip(feas, flags):
        recs.append({'eval_id': int(r['eval_id']), 'pareto': f, 'design': parts(r),
                     'noise_uv': r['noise_uv_max'], 'power_mw': r['power_mw_max'],
                     'swing_v': -r['neg_swing_v_max'], 'hum_in_v': r['hum_in_v_max'],
                     'constraints': {n: r[n] for n in bounds}})
    recs.sort(key=lambda x: (not x['pareto'], x['noise_uv']))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump({'run': os.path.relpath(run, ROOT), 'source': source, 'evaluations': len(rows), 'feasible': len(feas),
               'pareto': sum(flags), 'note': 'objectives and constraints are worst cases over corners_opt.json',
               'designs': recs}, open(out + '.json', 'w'), indent=1)
    print(f'{len(rows)} evaluations, {len(feas)} feasible, {sum(flags)} on the frontier -> {out}.json')
    plot(recs, out + '.png', marks=[a for a in sys.argv[2:] if a.startswith('mark=')])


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
