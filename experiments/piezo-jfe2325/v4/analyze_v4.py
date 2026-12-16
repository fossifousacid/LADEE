#!/usr/bin/env python3
"""Summarize the v4 Dakota run: how each discrete choice fared, and the
feasible non-dominated set. Reads dakota/v4_pareto/run_spotsim/evals.jsonl."""
import json, os, sys, collections, math
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'dakota', 'v4_pareto', 'run_spotsim')
LIM = dict(thd_nom_pct=('<=', 0.01), thd_max_pct=('<=', 0.1), vds_margin=('>=', 0.5),
           peak_db=('<=', 1.0), flat_db=('>=', -1.0), gain_db=('in', (19, 21)),
           thd_swing_pct=('<=', 0.1), low60_db=('>=', -3.0), c_max_uF=('<=', 47.0),
           start_settle_s=('<=', 3.0))


def worst(per, k):
    vals = [m.get(k) for m in per]
    if any(v is None for v in vals):
        return None
    op = LIM.get(k, ('<=',))[0]
    if op == '>=':
        return min(vals)
    if op == 'in':
        return (min(vals), max(vals))
    return max(vals)


def evaluate(e):
    r = e.get('result')
    if not r:
        return None, ['no result']
    per = [c['metrics'] for c in r['corners']]
    if not all(m.get('ok') for m in per):
        bad = [m for m in per if not m.get('ok')]
        why = 'sim incomplete'
        g = bad[0].get('gain_db')
        if g is not None and abs(g - 20) > 1:
            why = f'gain {g:.1f} dB'
        elif bad[0].get('vds_margin', 1) < 0:
            why = 'JFET out of saturation'
        return None, [why]
    fails = []
    w = {}
    for k, (op, lim) in LIM.items():
        v = worst(per, k)
        w[k] = v
        if v is None:
            fails.append(k + ' missing')
        elif op == '<=' and v > lim:
            fails.append(k)
        elif op == '>=' and v < lim:
            fails.append(k)
        elif op == 'in' and (v[0] < lim[0] or v[1] > lim[1]):
            fails.append(k)
    for k in ('noise_in_uVrms', 'power_mW', 'hum_in_uV'):
        w[k] = max(m.get(k, float('nan')) for m in per)
    w['swing_in_mVrms'] = min(m['swing_in_mVrms'] for m in per)
    w['per'] = per
    return w, fails


def main():
    ev = [json.loads(l) for l in open(os.path.join(RUN, 'evals.jsonl'))]
    stats = collections.defaultdict(lambda: collections.Counter())
    feas = []
    for e in ev:
        d = e['design']
        key = (int(d.get('pz_conn', 0)), int(d.get('topo', 0)), int(round(d.get('casc', 0))))
        w, fails = evaluate(e)
        stats[key]['evals'] += 1
        if w is not None and not fails:
            stats[key]['feasible'] += 1
            feas.append((e, w))
        else:
            for f in fails:
                stats[key]['fail: ' + f] += 1
    names = {1: 'bootstrapped', 2: 'floating'}
    tops = {0: 'T4a blocked', 1: 'T4b DC-coupled'}
    out = {'by_choice': {}, 'n_evals': len(ev)}
    for key in sorted(stats):
        out['by_choice'][f'{names.get(key[0], key[0])} / {tops[key[1]]}' + (' / cascode' if key[2] else '')] = dict(stats[key].most_common())
    # non-dominated among feasible (noise, power, -swing, hum)
    def obj(w):
        return (w['noise_in_uVrms'], w['power_mW'], -w['swing_in_mVrms'], w['hum_in_uV'])
    nd = []
    for i, (e, w) in enumerate(feas):
        a = obj(w)
        if not any(all(x <= y for x, y in zip(obj(w2), a)) and obj(w2) != a for _, w2 in feas):
            nd.append((e, w))
    out['n_feasible'] = len(feas)
    out['pareto'] = [dict(eval=e['eval'], design=e['design'],
                          worst={k: v for k, v in w.items() if k != 'per'}) for e, w in nd]
    print(json.dumps(out, indent=1, default=str))


if __name__ == '__main__':
    main()
