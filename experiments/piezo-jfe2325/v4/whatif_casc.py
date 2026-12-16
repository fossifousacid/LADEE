"""Cascode what-if on Monte Carlo point A: no cascode vs. three BC84x
models, and the cascode base voltage. Worst case over the corners in
dakota/corners_v2.json. Writes v4/docs/whatif_casc.json."""
import sys, json, os
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'sim'))
import run_sim4 as r

C = json.load(open(os.path.join(HERE, '..', 'dakota', 'corners_v2.json')))['corners']
A = json.load(open(os.path.join(HERE, '..', 'dakota', 'v4_mc_A', 'point.json')))['design']
BASE = {k: A[k] for k in ('rd', 'rs1', 'cc', 'rdc', 'f_cd', 'vcasc', 'pz_conn', 'topo', 'n_jfet')}
VARIANTS = [('no cascode', {'casc': 0})] + \
    [(f'{n}, vcasc {A["vcasc"]:.2f} V', {'casc': 1, 'bjt': b}) for b, n in
     ((1, 'Nexperia BC848B-Q'), (2, 'Nexperia BC847QAS'), (3, 'Diodes BC847C'))] + \
    [(f'Nexperia BC848B-Q, vcasc {v:g} V', {'casc': 1, 'bjt': 1, 'vcasc': v}) for v in (3, 5, 6, 8)]
KEYS = ['noise_in_uVrms', 'power_mW', 'swing_in_mVrms', 'thd_nom_pct', 'thd_max_pct',
        'thd_swing_pct', 'vds_margin', 'peak_db', 'low60_db', 'start_settle_s', 'id_jfet_uA', 'v_ds']


def one(args):
    name, extra, c = args
    p = dict(BASE); p.update(extra); p.update(c['process'])
    m = r.run(p, c['temp'])
    return name, c['name'], {k: m.get(k) for k in KEYS}


if __name__ == '__main__':
    jobs = [(n, e, c) for n, e in VARIANTS for c in C]
    out = {}
    with ProcessPoolExecutor(int(os.environ.get('NPROC', '4'))) as ex:
        for name, corner, m in ex.map(one, jobs):
            out.setdefault(name, {})[corner] = m
    summ = {}
    for name, per in out.items():
        def w(k, f):
            v = [m[k] for m in per.values() if isinstance(m.get(k), (int, float))]
            return f(v) if v else None
        summ[name] = {'noise_uV_worst': w('noise_in_uVrms', max), 'power_mW_worst': w('power_mW', max),
                      'swing_mV_worst': w('swing_in_mVrms', min), 'thd_nom_pct_worst': w('thd_nom_pct', max),
                      'thd_max_pct_worst': w('thd_max_pct', max), 'vds_margin_worst': w('vds_margin', min),
                      'peak_db_worst': w('peak_db', max), 'start_s_worst': w('start_settle_s', max)}
    os.makedirs(os.path.join(HERE, 'docs'), exist_ok=True)
    json.dump({'point': 'A (run 4 eval 556)', 'design': BASE, 'summary': summ, 'per_corner': out},
              open(os.path.join(HERE, 'docs', 'whatif_casc.json'), 'w'), indent=1, default=str)
    for n, s in summ.items():
        print(f'{n:34s} ' + '  '.join(f'{k}={v:.4g}' if isinstance(v, float) else f'{k}={v}' for k, v in s.items()))
