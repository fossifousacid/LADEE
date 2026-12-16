#!/usr/bin/env python3
"""Turn Dakota's output into plots and a summary.

    python3 dakota/analyze.py            (reads dakota/*/run_*/, writes docs/results/)
"""
import collections, glob, json, math, os, statistics
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'docs', 'results')
BLUE, ORANGE, GREY = '#257de0', '#f47230', '#9c9c9c'
INK, INK2 = '#191919', '#666666'
plt.rcParams.update({'font.size': 10, 'axes.edgecolor': '#c8c8c8', 'axes.labelcolor': INK2,
                     'xtick.color': INK2, 'ytick.color': INK2, 'axes.titlecolor': INK,
                     'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.grid': True, 'grid.color': '#ececec', 'grid.linewidth': 0.8,
                     'axes.axisbelow': True, 'figure.dpi': 150})


def read_dat(path):
    rows = [l.split() for l in open(path) if l.strip()]
    head = rows[0]; head[0] = head[0].lstrip('%')
    out = []
    for r in rows[1:]:
        d = {}
        for k, v in zip(head, r):
            try: d[k] = float(v)
            except ValueError: d[k] = v
        out.append(d)
    return out


def pct(xs, q):
    xs = sorted(xs); i = q * (len(xs) - 1); lo = int(i)
    return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (i - lo)


def mc(run, verify_run=None):
    rows = read_dat(glob.glob(os.path.join(run, '*.dat'))[0])
    vrows = read_dat(glob.glob(os.path.join(verify_run, '*.dat'))[0]) if verify_run else None
    specs = [('noise_in_uVrms', 'Input noise, 10 Hz to 10 kHz (µV rms)', None),
             ('gain_db', 'Gain from piezo to output (dB)', 25.0),
             ('vds_margin', 'JFET headroom, VDS − VDSsat (V)', 0.3),
             ('thd_pct', 'THD at 30 mV rms input (%)', None)]
    fig, axs = plt.subplots(2, 2, figsize=(9.5, 6.4))
    summ = {'samples': len(rows)}
    for ax, (k, label, lim) in zip(axs.flat, specs):
        xs = [r[k] for r in rows]
        ys = [r[k] for r in vrows] if vrows else []
        lo, hi = min(xs + ys), max(xs + ys)
        bins = [lo + (hi - lo) * i / 30 for i in range(31)]
        ax.hist(xs, bins=bins, color='#cfcfcf', edgecolor='white', linewidth=0.8,
                label='starting design')
        if vrows:
            ax.hist(ys, bins=bins, histtype='step', color=BLUE, linewidth=2,
                    label='optimized design')
        ax.set_title(label, loc='left', fontsize=10)
        ax.set_ylabel('samples')
        if lim is not None:
            ax.axvline(lim, color=INK, lw=1.2, ls='--')
            nb = lambda v: sum(1 for x in v if x < lim)
            txt = f' limit {lim:g}\n starting: {nb(xs)} of {len(xs)} fail'
            if vrows: txt += f'\n optimized: {nb(ys)} of {len(ys)} fail'
            ax.text(lim, ax.get_ylim()[1] * 0.97, txt, color=INK, fontsize=8.5, va='top')
        summ[k] = {'mean': statistics.mean(xs), 'sd': statistics.pstdev(xs),
                   'p1': pct(xs, .01), 'p50': pct(xs, .5), 'p99': pct(xs, .99),
                   'min': min(xs), 'max': max(xs)}
        if vrows:
            summ.setdefault('optimized', {})[k] = {
                'mean': statistics.mean(ys), 'sd': statistics.pstdev(ys), 'p1': pct(ys, .01),
                'p50': pct(ys, .5), 'p99': pct(ys, .99), 'min': min(ys), 'max': max(ys)}
            if lim is not None:
                summ[k]['fail'] = sum(1 for x in xs if x < lim)
                summ['optimized'][k]['fail'] = sum(1 for x in ys if x < lim)
    axs.flat[0].legend(frameon=False, fontsize=9, loc='upper right')
    fig.suptitle(f'Monte Carlo, {len(rows)} Latin-hypercube samples of JFET spread, mismatch, '
                 'piezo C and temperature\nstarting design: RD 2.2k, RG 2.2k, 3.3 V    '
                 'optimized: RD 3.9k, RG 1.8k, 5 V', x=0.01, ha='left', fontsize=10.5, color=INK)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, 'mc_histograms.png')); plt.close(fig)
    # what drives the headroom: rank correlation with each input
    ins = ['idss', 'vto', 'd_idss', 'd_vto', 'cpz', 'temp']
    def ranks(v):
        o = sorted(range(len(v)), key=v.__getitem__); r = [0] * len(v)
        for i, j in enumerate(o): r[j] = i
        return r
    def corr(a, b):
        ma, mb = statistics.mean(a), statistics.mean(b)
        num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
        return num / math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    summ['rank_corr'] = {out: {i: round(corr(ranks([r[i] for r in rows]), ranks([r[out] for r in rows])), 2)
                               for i in ins} for out in ('vds_margin', 'noise_in_uVrms', 'gain_db')}
    return summ


def opt(run, plot=True):
    rows = read_dat(glob.glob(os.path.join(run, '*.dat'))[0])
    def feas(r):
        return (r['vds_margin_min'] >= 0.3 and r['gain_db_min'] >= 25 and
                r['thd_pct_max'] <= 1.0 and r['power_mW_max'] <= 30)
    ok = [r for r in rows if feas(r)]
    best = min(ok, key=lambda r: r['noise_in_uVrms_max']) if ok else None
    start = rows[0]
    keep = ['rd_k', 'vcc', 'rg_k', 'noise_in_uVrms_max', 'vds_margin_min', 'gain_db_min',
            'thd_pct_max', 'power_mW_max']
    summ = {'evaluations': len(rows), 'feasible': len(ok),
            'start': {k: start[k] for k in keep}, 'start_feasible': feas(start),
            'best': {k: best[k] for k in keep} if best else None}
    if not plot:
        return summ
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.scatter([r['eval_id'] for r in rows if not feas(r)],
               [r['noise_in_uVrms_max'] for r in rows if not feas(r)],
               s=22, facecolors='none', edgecolors=GREY, linewidths=1.2,
               label='breaks a limit at some corner')
    ax.scatter([r['eval_id'] for r in ok], [r['noise_in_uVrms_max'] for r in ok],
               s=24, color=BLUE, edgecolors='white', linewidths=0.8, label='meets every limit at every corner')
    if ok:
        bx, by, cur = [], [], math.inf
        for r in sorted(rows, key=lambda r: r['eval_id']):
            if feas(r): cur = min(cur, r['noise_in_uVrms_max'])
            if cur < math.inf: bx.append(r['eval_id']); by.append(cur)
        ax.step(bx, by, where='post', color=INK, lw=1.5, label='best design so far')
    ax.set_xlabel('evaluation (each one simulates 3 corners)')
    ax.set_ylabel('worst-corner input noise (µV rms)')
    ax.set_title('Worst-case optimization with asynchronous pattern search', loc='left', fontsize=11)
    ax.legend(frameon=False, loc='upper right', fontsize=9)
    ys = [r['noise_in_uVrms_max'] for r in rows]
    ax.set_ylim(0, min(max(ys), 3 * pct(ys, 0.9)) * 1.05)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, 'opt_trace.png')); plt.close(fig)
    return summ


def spot(run, title, png):
    ev = [json.loads(l) for l in open(os.path.join(run, 'evals.jsonl'))]
    fl = [json.loads(l) for l in open(os.path.join(run, 'fleet.log'))]
    t0 = min(e['t'] for e in fl)
    life = {}
    for e in fl:
        if 'instance' not in e: continue
        d = life.setdefault(e['instance'], {'start': e['t'] - t0, 'end': None, 'how': None})
        if e['event'] == 'reclaim_notice': d['notice'] = e['t'] - t0
        if e['event'] in ('reclaim_hard', 'terminated'):
            d['end'] = e['t'] - t0; d['how'] = e['event']
        if e['event'] == 'reclaim_hard': d['how'] = 'hard'
    tend = max(e['t'] for e in fl) - t0
    att = collections.Counter(e['result']['attempts'] for e in ev if e.get('result'))
    cnt = collections.Counter(e['event'] for e in fl)
    fig, ax = plt.subplots(figsize=(9, 0.16 * len(life) + 1.6))
    for i, (iid, d) in enumerate(sorted(life.items(), key=lambda kv: kv[1]['start'])):
        end = d['end'] if d['end'] is not None else tend
        ax.barh(i, end - d['start'], left=d['start'], height=0.6, color='#d9e6f7', edgecolor='none')
        if 'notice' in d:
            ax.plot(d['notice'], i, marker='v', color=BLUE, ms=8, ls='none')
        if d['how'] == 'hard':
            ax.plot(end, i, marker='x', color=ORANGE, ms=8, mew=2, ls='none')
    ax.plot([], [], marker='v', color=BLUE, ls='none', label='interruption notice, worker drains')
    ax.plot([], [], marker='x', color=ORANGE, mew=2, ls='none', label='killed with no warning')
    ax.set_yticks([]); ax.set_ylabel('instances'); ax.set_xlabel('seconds into the study')
    ax.grid(axis='y', visible=False)
    ax.legend(frameon=False, loc='upper left', ncol=1, fontsize=9)
    ax.set_title(f'{title}: {len(life)} pretend spot instances launched, '
                 f'{cnt["reclaim_notice"]} reclaimed with notice, {cnt["reclaim_hard"]} killed outright',
                 loc='left', fontsize=10.5)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, png)); plt.close(fig)
    return {'instances_launched': cnt['launch'], 'notices': cnt['reclaim_notice'],
            'hard_kills': cnt['reclaim_hard'], 'jobs': len(ev),
            'jobs_by_earlier_attempts': dict(sorted(att.items())),
            'fail_lines': sum(1 for e in ev if not e.get('result'))}


def same(a, b):
    """Do two runs of a study give identical numbers?"""
    ra = read_dat(glob.glob(os.path.join(a, '*.dat'))[0])
    rb = read_dat(glob.glob(os.path.join(b, '*.dat'))[0])
    if len(ra) != len(rb): return False
    for x, y in zip(sorted(ra, key=lambda r: r['eval_id']), sorted(rb, key=lambda r: r['eval_id'])):
        for k, v in x.items():
            if k in ('interface',): continue
            if isinstance(v, float) and not math.isclose(v, y[k], rel_tol=1e-6, abs_tol=1e-12):
                return False
    return True


def main():
    os.makedirs(OUT, exist_ok=True)
    D = os.path.join(ROOT, 'dakota')
    s = {}
    for study, fn in (('mc_process', mc), ('opt_worstcase', opt)):
        for mode in ('local', 'spotsim'):
            run = os.path.join(D, study, f'run_{mode}')
            if not glob.glob(os.path.join(run, '*.dat')): continue
            key = f'{study}/{mode}'
            if mode == 'local' and fn is mc:
                vr = os.path.join(D, 'mc_verify', 'run_local')
                s[key] = mc(run, vr if glob.glob(os.path.join(vr, '*.dat')) else None)
            else:
                s[key] = fn(run) if mode == 'local' else (opt(run, plot=False) if fn is opt else {})
            if os.path.exists(os.path.join(run, 'wall.txt')):
                s[key]['wall_s'] = float(open(os.path.join(run, 'wall.txt')).read().split()[1])
            if mode == 'spotsim':
                s[key].update(spot(run, {'mc_process': 'Monte Carlo',
                                         'opt_worstcase': 'Optimization'}[study],
                                   f'spot_timeline_{study}.png'))
        a, b = (os.path.join(D, study, f'run_{m}') for m in ('local', 'spotsim'))
        # sampling is deterministic, so local and spot runs must match exactly;
        # the asynchronous optimizer legitimately takes a different path
        if study == 'mc_process' and glob.glob(os.path.join(b, '*.dat')):
            s[f'{study}/spotsim']['identical_to_local'] = same(a, b)
    rs = os.path.join(D, 'mc_process', 'run_restart', 'resumed.out')
    if os.path.exists(rs):
        line = [l for l in open(rs) if 'Function evaluation summary' in l][0]
        s['mc_process/restart'] = {'summary_line': line.strip('<\n ')}
    json.dump(s, open(os.path.join(OUT, 'summary.json'), 'w'), indent=1)
    print(json.dumps(s, indent=1))


if __name__ == '__main__':
    main()
