#!/usr/bin/env python3
"""Find working topologies: sample structures, size each, verify the ones that size well.

    python3 sim/explore.py se --n 100 --run runs/explore_se_1

1. Sample n unique valid topologies from the structure layer (menu.py),
   plus --refs (reference topologies from references.py) if given.
2. Size each one (size.py: Dakota mesh-adaptive search on the fast checks),
   one topology per process, in parallel; a topology that fails from the
   middle of its ranges gets one more try from a random starting point.
3. Every sized design that passes the fast checks gets the full SPEC.md
   measurement (THD, step, overload, start-up) in the same pool.
Results stream to <run>/sized.jsonl and <run>/verified.jsonl.
"""
import argparse, json, multiprocessing as mp, os, random, subprocess, sys, time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cores, measure, menu, references, size, slots


def size_job(t, workdir, evals, start='center', seed=1):
    t0 = time.time()
    r = size.size(t['core'], t['disc'], t['types'], workdir, evals=evals, seed=seed, start=start)
    return {'kind': 'sized', **t, **r, 'seconds': round(time.time() - t0)}


def verify_job(t, values):
    t0 = time.time()
    body, facts = cores.circuit(t['core'], size.design(t['core'], t['disc'], t['types'], values))
    res = measure.measure(body, facts, slow_timeout=600)
    res.pop('times', None)
    return {'kind': 'verified', **t, 'values': values, 'res': res, 'feasible': size.violation(res, measure.CONSTRAINTS) == 0,
            'misses': [n for n, lo, hi in measure.CONSTRAINTS if size.violation(res, [(n, lo, hi)]) > 0],
            'seconds': round(time.time() - t0)}


def topologies(core, n, rnd, refs):
    out, seen = [], set()
    for name in refs:
        v = references.REFERENCES[core][name]
        disc = {k: int(v[k]) for k in menu.DISCRETE[core]}
        types = {s: slots.TYPES[int(v[f'{s}_t'])] for s in menu.used_slots(core, disc)}
        out.append({'core': core, 'disc': disc, 'types': types, 'ref': name})
        seen.add(menu.key(core, disc, types))
    while len(out) < n + len(refs):
        disc, types = menu.sample(core, rnd)
        k = menu.key(core, disc, types)
        if k not in seen:
            seen.add(k)
            out.append({'core': core, 'disc': disc, 'types': types})
    for i, t in enumerate(out):
        t['id'] = i
        t['key'] = menu.key(core, t['disc'], t['types'])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('core', choices=sorted(cores.CORES))
    ap.add_argument('--n', type=int, default=100, help='random topologies to try')
    ap.add_argument('--refs', default='', help='reference topologies to include, e.g. t3,t5')
    ap.add_argument('--evals', type=int, default=250, help='sizing evaluations per topology')
    ap.add_argument('--workers', type=int, default=os.cpu_count() - 1)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--run', required=True)
    a = ap.parse_args()
    os.makedirs(a.run, exist_ok=True)
    run = os.path.abspath(a.run)
    json.dump(vars(a) | {'started': time.strftime('%Y-%m-%dT%H:%M:%S%z')}, open(f'{run}/run.json', 'w'), indent=1)
    todo = topologies(a.core, a.n, random.Random(a.seed), [r for r in a.refs.split(',') if r])
    out = {k: open(f'{run}/{k}.jsonl', 'a') for k in ('sized', 'verified')}
    pool = ProcessPoolExecutor(a.workers, mp_context=mp.get_context('spawn'), max_tasks_per_child=1)
    pending = {pool.submit(size_job, t, f'{run}/work/{t["id"]}', a.evals) for t in todo}
    n_sized = n_ok = n_feasible = 0
    while pending:
        done, pending = wait(pending, return_when=FIRST_COMPLETED)
        subprocess.run(['sprite-env', 'keep-awake', '--for', '15m'], capture_output=True)
        for f in done:
            try:
                r = f.result()
            except Exception as e:
                print('job failed:', repr(e)[:200], flush=True)
                continue
            out[r['kind']].write(json.dumps(r, default=float) + '\n')
            out[r['kind']].flush()
            t = {k: r[k] for k in ('core', 'disc', 'types', 'id', 'key') + (('ref',) if 'ref' in r else ())}
            if r['kind'] == 'sized':
                n_sized += 1
                if r['fast_ok']:
                    n_ok += 1
                    pending.add(pool.submit(verify_job, t, r['values']))
                elif r['start'] == 'center':      # one more try, from a random starting point
                    n_sized -= 1
                    pending.add(pool.submit(size_job, t, f'{run}/work/{t["id"]}r', a.evals, 'random', a.seed + t['id']))
            else:
                n_feasible += r['feasible']
            print(f'sized {n_sized}/{len(todo)}  fast-ok {n_ok}  verified-feasible {n_feasible}', flush=True)
    pool.shutdown()


if __name__ == '__main__':
    main()
