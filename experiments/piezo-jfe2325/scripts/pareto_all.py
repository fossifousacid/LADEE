#!/usr/bin/env python3
"""One Pareto frontier over several topology searches.

    python3 scripts/pareto_all.py <run dir> [<run dir> ...] [--out results/pareto_all]

Each run dir is a dakota/moga_t<N>/run_local (or a copy of one) holding the
study's .in file and the driver's evals.jsonl. A design is feasible when it
ran at every corner and every constraint of its own study is inside its
bound (the constraints are worst cases over the optimizer's corners). The
frontier is taken over all topologies together: the feasible designs that no
other feasible design, of any topology, beats or ties on all four objectives
(noise, power and hum lower, swing higher). Each design also says whether it
is on its own topology's frontier, and which optional branches it kept
(circuit.present_optional). No design is picked (LESSONS.md).

Writes <out>.json and <out>.png (the four objectives pairwise, coloured by
topology, frontier designs large and outlined).
"""
import glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.path.insert(0, os.path.join(ROOT, 'sims'))
import pareto  # noqa: E402  (dakota/ on the path, load_jsonl, frontier)
import circuit  # noqa: E402


def study_in(run):
    ins = [f for f in glob.glob(os.path.join(run, '*.in'))]
    if len(ins) != 1:
        raise SystemExit(f'{run}: expected one .in file, found {ins}')
    return ins[0]


def load_run(run):
    bounds = pareto.read_bounds(study_in(run))
    rows = pareto.load_jsonl(run)
    feas, seen = [], set()
    for r in rows:
        if all(lo <= r[n] <= hi for n, (lo, hi) in bounds.items()):
            key = tuple(sorted(r['design'].items()))
            if key in seen:
                continue
            seen.add(key)
            feas.append(r)
    n_eval = sum(1 for _ in open(os.path.join(run, 'evals.jsonl')))
    return bounds, feas, n_eval


def main():
    a = sys.argv[1:]
    out = os.path.join(ROOT, 'results', 'pareto_all')
    if '--out' in a:
        i = a.index('--out'); out = a[i + 1]; del a[i:i + 2]
    runs, recs = [], []
    for run in a:
        bounds, feas, n_eval = load_run(run)
        flags = pareto.frontier(feas)
        topos = sorted({circuit.topo_of(r['design']) for r in feas})
        runs.append({'run': os.path.relpath(os.path.abspath(run), ROOT), 'evaluations': n_eval,
                     'feasible': len(feas), 'own_frontier': sum(flags), 'topologies': topos})
        for r, f in zip(feas, flags):
            t = circuit.topo_of(r['design'])
            recs.append({'run': runs[-1]['run'], 'eval_id': int(r['eval_id']), 'topo': t,
                         'topo_name': circuit.TOPO_NAMES[t], 'own_frontier': f,
                         'design': r['design'], 'optional_kept': circuit.present_optional(r['design']),
                         'noise_uv': r['noise_uv_max'], 'power_mw': r['power_mw_max'],
                         'swing_v': -r['neg_swing_v_max'], 'hum_in_v': r['hum_in_v_max'],
                         'noise_uv_max': r['noise_uv_max'], 'power_mw_max': r['power_mw_max'],
                         'neg_swing_v_max': r['neg_swing_v_max'], 'hum_in_v_max': r['hum_in_v_max'],
                         'constraints': {n: r[n] for n in bounds}})
    flags = pareto.frontier(recs)
    for r, f in zip(recs, flags):
        r['pareto'] = f
        for k in ('noise_uv_max', 'power_mw_max', 'neg_swing_v_max', 'hum_in_v_max'):
            del r[k]
    recs.sort(key=lambda x: (not x['pareto'], x['topo'], x['noise_uv']))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump({'runs': runs, 'feasible': len(recs), 'pareto': sum(flags),
               'note': 'objectives and constraints are worst cases over corners_opt.json; '
                       'frontier over all topologies together',
               'designs': recs}, open(out + '.json', 'w'), indent=1)
    for r in runs:
        on = sum(1 for x in recs if x['run'] == r['run'] and x['pareto'])
        print(f"{r['run']}: {r['evaluations']} evaluations, {r['feasible']} feasible, "
              f"{r['own_frontier']} on its own frontier, {on} on the combined one")
    print(f'{len(recs)} feasible in all, {sum(flags)} on the combined frontier -> {out}.json')
    plot(recs, out + '.png')


def plot(recs, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    ink, ink2 = '#191919', '#666666'
    pal = ['#257de0', '#e0762c', '#2c9f5a', '#c4384a', '#8a5cc7', '#b8902b', '#3fa7b5', '#d45fa0',
           '#6b7a8f', '#7cae3c', '#9c6644', '#444444']
    topos = sorted({r['topo'] for r in recs})
    col = {t: pal[i % len(pal)] for i, t in enumerate(topos)}
    lab = {'noise_uv': 'Noise, worst corner (µV rms)', 'power_mw': 'Power, worst corner (mW)',
           'swing_v': 'Clean swing, worst corner (V rms)', 'hum_in_v': 'Hum, worst corner (V, input-referred)'}
    pairs = [('noise_uv', 'power_mw'), ('noise_uv', 'swing_v'), ('power_mw', 'swing_v'), ('noise_uv', 'hum_in_v')]
    fig, axs = plt.subplots(2, 2, figsize=(10, 8.4), dpi=150)
    for ax, (x, y) in zip(axs.flat, pairs):
        for t in topos:
            d = [r for r in recs if r['topo'] == t and not r['pareto']]
            p = [r for r in recs if r['topo'] == t and r['pareto']]
            ax.scatter([r[x] for r in d], [r[y] for r in d], s=14, c=col[t], alpha=0.35, edgecolors='none',
                       zorder=2)
            ax.scatter([r[x] for r in p], [r[y] for r in p], s=40, c=col[t], edgecolors=ink, linewidths=0.8,
                       label=f't{t}: {circuit.TOPO_NAMES[t]}', zorder=3)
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
    handles = [plt.Line2D([], [], marker='o', ls='', color=col[t], markeredgecolor=ink, markersize=7,
                          label=f't{t}: {circuit.TOPO_NAMES[t]}') for t in topos]
    fig.legend(handles=handles, loc='upper center', bbox_to_anchor=(0.5, 0.965), ncol=2, frameon=False,
               fontsize=8, labelcolor=ink)
    fig.suptitle('Feasible designs of every topology searched; outlined: the combined Pareto frontier',
                 y=0.995, fontsize=11, color=ink)
    fig.text(0.5, 0.005, 'Lower is better for noise, power and hum; higher is better for swing. '
             'An outlined point is beaten by no design of any topology on all four at once.',
             ha='center', fontsize=8, color=ink2)
    fig.tight_layout(rect=(0, 0.02, 1, 0.88))
    fig.savefig(path)
    print('plot ->', path)


if __name__ == '__main__':
    main()
