import json, os, sys, concurrent.futures as cf
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, ROOT + '/sims'); sys.path.insert(0, ROOT + '/dakota')
os.environ['PZ_SIM'] = 'piezo'
from spot import jobs
cs = json.load(open(ROOT + '/dakota/corners_opt.json'))['corners']
def one(a):
    name, d, c = a
    r = jobs.execute({'id': f'{name}-{c["name"]}', 'sim': 'piezo', 'design': d, 'corners': [c]})
    m = r['corners'][0]['metrics']
    return name, c['name'], {k: v for k, v in m.items() if k != 'swing_sweep'}
ds = {}
for n in 'ABCDE':
    d = json.load(open(f'{ROOT}/dakota/phase1_recheck/design_{n}.json')); d['topo'] = 1; ds[n] = d
with cf.ProcessPoolExecutor(4) as ex:
    res = list(ex.map(one, [(n, d, c) for n, d in ds.items() for c in cs]))
# stored as study phase1_recheck, with topology 1's search input for its
# constraint bounds (scripts/pareto_all.py reads them from there)
import moga, store
con = store.connect()
run_id = store.start_run(con, 'phase1_recheck', moga.dakota_input(*moga.study_vars(1), 48, 288, 4243, 48, 1),
                         {'written_by': 'dakota/phase1_recheck/recheck.py'})
for i, n in enumerate('ABCDE'):
    cor = [{'name': c['name'], 'metrics': m} for (nn, cn, m) in res if nn == n for c in cs if c['name'] == cn]
    result = json.loads(json.dumps({'id': f'phase1-{n}', 'corners': cor}, default=float))
    store.add_eval(con, run_id, 'phase1_recheck', i + 1, store.job_key('piezo', ds[n], cs), ds[n], result, None, False)
store.finish_run(con, run_id, 0, None, None)
print('ok')
