#!/usr/bin/env python3
"""Dakota analysis driver: one evaluation becomes one job.

Dakota calls:   driver.py [--corners corners.json] <params_file> <results_file>

1. Read Dakota's parameters file (variables + which responses it wants).
2. Turn it into ONE job: a design point plus the corners to run it at.
     --corners given : simulate the design at every corner in the JSON
                       file ({"corners": [{"name", "temp", "process": {...}}]})
                       and report worst cases (optimization).
     no --corners    : the variables are one sample (Monte Carlo): every
                       variable goes to the simulator, and a variable named
                       temp sets the temperature.
3. Run the job through the backend chosen by $PZ_DISPATCH:
     local  run it right here (default)
     dir    put it on a directory queue at $PZ_QUEUE and wait (local
            stand-in for a spot fleet; see spot/local_fleet.py)
     sqs    put it on Amazon SQS and wait for the result in S3
            (see spot/aws/README.md)
     http   put it on the HTTP broker at $PZ_BROKER_URL and wait
            (Fly.io Machines; see spot/fly/README.md)
4. Write Dakota's results file atomically. If the job cannot be finished
   it writes FAIL, and Dakota's failure_capture policy takes over.

Response descriptors are metric names the simulator returns, optionally
suffixed _max or _min to take the worst case over corners, e.g. noise_max,
margin_min. A neg_ prefix negates the value, so Dakota (which minimizes)
can maximize it: neg_swing_max is minus the worst corner's swing.

If a sample stops at its first failed requirement (the simulator sets
fail_check in its metrics), the metrics it never measured are reported as
NOT_RUN instead of failing the evaluation; evals.jsonl has the full record.

Variable suffixes: _k is x1e3, _p is x1e-12, _log is 10**value; <part>_ratio
sets <part> = nearest buildable value to ratio x its base part (RATIOS in
make_studies.py).
$PZ_SIM picks the simulator registered in spot/jobs.py.
"""
import json, math, os, sys, time, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spot import jobs  # noqa: E402

SIM = os.environ.get('PZ_SIM', '')       # which simulator jobs ask for (spot/jobs.py)
TIMEOUT_S = float(os.environ.get('PZ_JOB_TIMEOUT_S', '600'))


def read_params(path):
    """Parse Dakota's standard (non-aprepro) parameters file."""
    lines = [l.split() for l in open(path) if l.strip()]
    i, var, asv, meta = 0, {}, [], {}
    n = int(lines[i][0]); i += 1
    for _ in range(n):
        var[lines[i][1]] = float(lines[i][0]); i += 1
    m = int(lines[i][0]); i += 1
    for _ in range(m):
        code, tag = lines[i][0], lines[i][1]
        asv.append((int(code), tag.split(':', 1)[1])); i += 1
    for l in lines[i:]:
        if len(l) == 2 and l[1].startswith('eval_id'):
            meta['eval_id'] = l[0]
    return var, asv, meta


def sample_to_corner(v):
    """Monte Carlo: the sampled variables are passed to the simulator with
    the design; only the temperature is taken out."""
    return {'name': 'sample', 'temp': v.get('temp', 25.0), 'process': {}}


def backend():
    kind = os.environ.get('PZ_DISPATCH', 'local')
    if kind == 'local':
        return None
    if kind == 'dir':
        from spot.queue_dir import DirQueue
        return DirQueue(os.environ['PZ_QUEUE'])
    if kind == 'sqs':
        from spot.aws.queue_sqs import SqsQueue
        return SqsQueue()
    if kind == 'http':                     # Fly.io: spot/fly/broker.py
        from spot.queue_http import HttpQueue
        return HttpQueue()
    raise SystemExit(f'unknown PZ_DISPATCH={kind}')


def run_job(job):
    q = backend()
    if q is None:
        return jobs.execute(job)
    q.submit(job)
    t_end = time.time() + TIMEOUT_S
    last_reap = 0.0
    while time.time() < t_end:
        r = q.result(job['id'])
        if r is not None:
            return r
        if q.is_dead(job['id']):
            return None
        if hasattr(q, 'reap') and time.time() - last_reap > 1.0:
            q.reap()                       # anyone may return expired leases
            last_reap = time.time()
        time.sleep(0.05)
    return None


NOT_RUN = -1.0   # a check the sample never reached (it stopped at an earlier failure)


def aggregate(result, wanted):
    per = [c['metrics'] for c in result['corners']]
    if len(per) == 1 and per[0].get('fail_check'):
        # the sample stopped at its first failed requirement: report what was
        # measured and mark the rest as not run
        def val(m, k):
            v = m.get(k)
            return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else NOT_RUN
        return [val(per[0], n) for n in wanted]
    if not all(m.get('ok') for m in per):
        return None
    out = []
    for name in wanted:
        if name.startswith('neg_'):
            inner = name[4:]
            base = inner[:-4] if inner.endswith(('_max', '_min')) else inner
            # worst case of the positive quantity, then negated
            out.append(-min(m[base] for m in per) if inner.endswith('_max') else
                       -max(m[base] for m in per))
            continue
        if name.endswith('_max') and name[:-4] in per[0]:
            out.append(max(m[name[:-4]] for m in per))
        elif name.endswith('_min') and name[:-4] in per[0]:
            out.append(min(m[name[:-4]] for m in per))
        else:
            out.append(per[0][name])
    return out


def main():
    args = sys.argv[1:]
    corners = None
    if args[0] == '--corners':
        corners = json.load(open(args[1]))['corners']
        args = args[2:]
    topo = None
    if args[0] == '--topo':
        topo = int(args[1])
        args = args[2:]
    pfile, rfile = args
    var, asv, meta = read_params(pfile)
    # scaled variables keep the optimizer's steps on similar scales:
    # _k (x1e3), _p (x1e-12) and _log (10**value) are converted back here
    design = {}
    for k, v in var.items():
        if k.endswith('_k'):
            design[k[:-2]] = v * 1e3
        elif k.endswith('_p'):
            design[k[:-2]] = v * 1e-12
        elif k.endswith('_log'):
            design[k[:-4]] = 10 ** v
        elif not (corners is None and k == 'temp'):
            design[k] = v
    # ratio variables (make_studies.RATIOS): rf follows rs and rx follows ry
    # through a ratio, then snaps to the nearest buildable value, so the
    # search spends its runs near the 20 dB gain and a sane drain rail
    import make_studies as _ms
    if topo is not None:
        design['topo'] = topo
    for name, (base, series_vals, _doc) in (_ms.topo_ratios(topo) if topo else _ms.RATIOS).items():
        r = design.pop(name + '_ratio', None)
        if r is not None:
            target = r * design[base]
            design[name] = min(series_vals, key=lambda x: abs(x - target))
    job = {'id': f"ev{str(meta.get('eval_id', '0')).replace(':', '_')}-{uuid.uuid4().hex[:8]}",
           'sim': SIM, 'design': design,
           'corners': corners if corners else [sample_to_corner(var)]}
    result = run_job(job)
    # keep an audit trail next to Dakota's own files, written first so a
    # result that can't be scored (a metric missing) is still on record
    with open('evals.jsonl', 'a') as f:
        f.write(json.dumps({'eval': meta.get('eval_id'), 'job': job['id'],
                            'design': design, 'result': result}) + '\n')
    try:
        vals = aggregate(result, [t for _, t in asv]) if result else None
    except KeyError:
        vals = None                        # a metric missing: the evaluation failed
    tmp = rfile + '.tmp'
    with open(tmp, 'w') as f:
        if vals is None:
            f.write('FAIL\n')
        else:
            for (_, tag), v in zip(asv, vals):
                f.write(f'{v:.10g} {tag}\n')
    os.replace(tmp, rfile)                 # Dakota polls for this file


def main_safe():
    """Dakota stops the whole study if a results file never appears, so any
    crash in here is turned into a FAIL (a failed evaluation), with the error
    kept in driver_errors.log."""
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        with open('driver_errors.log', 'a') as f:
            f.write(' '.join(sys.argv) + '\n' + traceback.format_exc() + '\n')
        rfile = sys.argv[-1]
        with open(rfile + '.tmp', 'w') as f:
            f.write('FAIL\n')
        os.replace(rfile + '.tmp', rfile)


if __name__ == '__main__':
    main_safe()
