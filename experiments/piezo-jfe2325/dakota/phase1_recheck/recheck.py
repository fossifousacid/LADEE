import json, os, sys, concurrent.futures as cf
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, ROOT + '/sims')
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
with open(f'{ROOT}/dakota/phase1_recheck/run_local/evals.jsonl', 'w') as f:
    for i, n in enumerate('ABCDE'):
        cor = [{'name': c['name'], 'metrics': m} for (nn, cn, m) in res if nn == n for c in cs if c['name'] == cn]
        f.write(json.dumps({'eval': str(i + 1), 'job': f'phase1-{n}', 'design': ds[n],
                            'result': {'id': f'phase1-{n}', 'corners': cor}}, default=float) + '\n')
print('ok')
