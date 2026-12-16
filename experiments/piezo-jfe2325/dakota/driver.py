#!/usr/bin/env python3
"""Dakota analysis driver for the piezo front end.

Dakota calls:   driver.py [--corners corners.json] <params_file> <results_file>

1. Read Dakota's parameters file (variables + which responses it wants).
2. Turn it into ONE job: a design point plus the corners to run it at.
     --corners given : design variables only; simulate at every corner in
                       the file and report worst cases (optimization).
     no --corners    : the variables themselves describe one process
                       sample (Monte Carlo); simulate that single corner.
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

Response descriptors are metric names from sim/run_sim.py, optionally
suffixed _max or _min to take the worst case over corners, e.g.
noise_in_uVrms_max, vds_margin_min. A neg_ prefix negates the value, so
Dakota (which minimizes) can maximize it: neg_swing_in_mVrms_max is minus
the worst corner's swing.

Variable suffixes: _k is x1e3, _p is x1e-12, _log is 10**value.
"""
import json, math, os, sys, time, uuid

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)
from spot import jobs  # noqa: E402

DESIGN_VARS = {'rd', 'vcc', 'rf', 'rg', 'cc', 'rbias', 'cpz', 'rpz', 'kf', 'vtest_pk',
               # v2 (audio front ends, v2/sim/run_sim2.py)
               'vs', 'rs1', 'rdc', 'cd', 'gain', 'topo', 'opamp', 'n_jfet', 'thd',
               # v3 (low-power front end, v3/sim/run_sim3.py)
               'rb',
               # v4 (no gate resistor, v4/sim/run_sim4.py)
               'rb_ret', 'f_cd', 'f_cs', 'f_cg', 'riso', 'startup', 'pz_conn', 'c_cold', 'r_cold', 'swing',
               'casc', 'vcasc', 'bjt'}
SIM = os.environ.get('PZ_SIM', 'v1')     # which simulator jobs ask for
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
    """Monte Carlo: build channel 1/2 parameters from sampled ones."""
    proc = {}
    if 'idss' in v:
        d = v.get('d_idss', 0.0)
        proc['idss1'] = v['idss'] * (1 + d / 2)
        proc['idss2'] = v['idss'] * (1 - d / 2)
    if 'vto' in v:
        d = v.get('d_vto', 0.0)
        proc['vto1'] = v['vto'] + d / 2
        proc['vto2'] = v['vto'] - d / 2
    if 'kf' in v:
        proc['kf'] = v['kf']
    return {'name': 'sample', 'temp': v.get('temp', 25.0), 'process': proc}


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


NOT_RUN = -1.0   # v4stab: a check the sample never reached (it stopped at an earlier spec failure)


def aggregate(result, wanted):
    per = [c['metrics'] for c in result['corners']]
    if SIM in ('v4stab', 'v4full'):
        # Monte Carlo stability: the sample stops at its first spec failure
        # (fail_check in its metrics), so report what was measured and mark
        # the rest as not run. The full record is in evals.jsonl.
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
    pfile, rfile = args
    var, asv, meta = read_params(pfile)
    # kilo-ohm (rd_k) and picofarad (cc_p) design variables keep the
    # optimizer's steps on similar scales; convert them back here
    design = {}
    for k, v in var.items():
        if k.endswith('_k') and k[:-2] in DESIGN_VARS:
            design[k[:-2]] = v * 1e3
        elif k.endswith('_p') and k[:-2] in DESIGN_VARS:
            design[k[:-2]] = v * 1e-12
        elif k.endswith('_log') and k[:-4] in DESIGN_VARS:
            design[k[:-4]] = 10 ** v
        elif k in DESIGN_VARS:
            design[k] = v
        elif k.startswith(('par_', 'tol_', 'fix_')):
            design[k] = v               # board parasitics and part tolerances (v4stab)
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
        vals = None                        # e.g. the start-up run didn't converge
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
