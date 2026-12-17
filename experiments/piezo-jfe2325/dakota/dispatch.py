"""Where the simulations of a study run, and how a batch of jobs gets there.

Dakota and this code run in Dakota's own Python (the conda-forge Dakota is
built for Python 3.10 with numpy 1). The simulator needs the flake's Python
(3.13, numpy 2), so the simulations always run in worker processes started
with $PZ_SIM_PYTHON, never inside Dakota's process. Every mode puts jobs on
one of the existing queues (spot/) and waits for the results:

    local     N workers on this machine (--workers, default: all cores),
              on a directory queue in a temporary folder
    spotsim   the pretend spot fleet on this machine (spot/local_fleet.py),
              whose workers get reclaimed at random
    flylocal  the Fly broker and N workers, all on this machine
    fly       the broker on Fly.io (eval "$(spot/fly/fleet.sh env)" first)
    aws       SQS and S3 (eval $(spot/aws/fleet.sh env) first)

The temporary folder (queue, fleet and worker logs) is removed when the
study ends; the logs are kept in the store with the run.
"""
import contextlib, os, secrets, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPOT = os.path.join(ROOT, 'spot')
MODES = ('local', 'spotsim', 'flylocal', 'fly', 'aws')
TIMEOUT_S = float(os.environ.get('PZ_JOB_TIMEOUT_S', '600'))


def sim_python():
    """The interpreter the simulator runs under (set by the flake's shell)."""
    return os.environ.get('PZ_SIM_PYTHON') or shutil.which('python3') or sys.executable


def sim_env():
    """Environment for worker processes: no PYTHONPATH from Dakota's side."""
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    env.pop('PYTHONHOME', None)
    if os.environ.get('PZ_SIM_PYTHONPATH'):
        env['PYTHONPATH'] = os.environ['PZ_SIM_PYTHONPATH']
    return env


@contextlib.contextmanager
def backend(mode, workers=None, seed=11):
    """Start whatever the mode needs on this machine, yield (queue, logdir),
    and stop it all afterwards."""
    if mode not in MODES:
        raise SystemExit(f'unknown mode {mode!r}; one of {", ".join(MODES)}')
    tmp = tempfile.mkdtemp(prefix='pz-')
    procs, stop = [], os.path.join(tmp, 'STOP')
    env = sim_env()
    try:
        if mode in ('local', 'spotsim'):
            from spot.queue_dir import DirQueue
            qdir = os.path.join(tmp, 'queue')
            q = DirQueue(qdir)
            if mode == 'local':
                n = workers or os.cpu_count() or 1
                for i in range(n):
                    procs.append(subprocess.Popen(
                        [sim_python(), os.path.join(SPOT, 'worker.py'), '--queue', f'dir:{qdir}',
                         '--notice-file', stop],
                        env=env, stdout=open(os.path.join(tmp, f'worker{i}.log'), 'w'), stderr=subprocess.STDOUT))
            else:
                env['PZ_LEASE_S'] = os.environ.get('PZ_LEASE_S', '3')
                os.environ['PZ_LEASE_S'] = env['PZ_LEASE_S']
                procs.append(subprocess.Popen(
                    [sim_python(), os.path.join(SPOT, 'local_fleet.py'), '--queue', qdir,
                     '--instances', os.environ.get('PZ_INSTANCES', '3'), '--slots', os.environ.get('PZ_SLOTS', '2'),
                     '--mean-life', os.environ.get('PZ_MEAN_LIFE', '6'), '--hard-frac', '0.5',
                     '--replace-delay', '1', '--stop-file', stop, '--log', os.path.join(tmp, 'fleet.log'),
                     '--seed', str(seed)], env=env))
        elif mode == 'flylocal':
            from spot.queue_http import HttpQueue
            port = os.environ.get('PZ_BROKER_PORT', '18080')
            url = f'http://127.0.0.1:{port}'
            token = os.environ.get('PZ_BROKER_TOKEN') or secrets.token_hex(16)
            env.update(PZ_BROKER_URL=url, PZ_BROKER_TOKEN=token, PZ_BROKER_IDLE_S='60')
            procs.append(subprocess.Popen([sim_python(), os.path.join(SPOT, 'fly', 'broker.py'), '--port', port],
                                          env=env, stdout=open(os.path.join(tmp, 'broker.log'), 'w'),
                                          stderr=subprocess.STDOUT))
            time.sleep(1)
            for i in range(workers or 4):
                procs.append(subprocess.Popen(
                    [sim_python(), os.path.join(SPOT, 'worker.py'), '--queue', url, '--idle-exit', '30'],
                    env=env, stdout=open(os.path.join(tmp, f'worker{i}.log'), 'w'), stderr=subprocess.STDOUT))
            q = HttpQueue(url, token)
        elif mode == 'fly':
            from spot.queue_http import HttpQueue
            if not os.environ.get('PZ_BROKER_URL'):
                raise SystemExit('mode fly: run eval "$(spot/fly/fleet.sh env)" first')
            q = HttpQueue()
        else:  # aws
            from spot.aws.queue_sqs import SqsQueue
            if not os.environ.get('PZ_SQS_URL'):
                raise SystemExit('mode aws: run eval $(spot/aws/fleet.sh env) first')
            q = SqsQueue()
        yield q, tmp
    finally:
        open(stop, 'w').close()             # local workers and the fleet stop on this file
        for p in procs:
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.terminate()
        shutil.rmtree(tmp, ignore_errors=True)


def run_batch(q, jobs, progress=None):
    """Put every job on the queue, then wait for all of them. Returns
    {job id: result or None}; None is a job that died, or one of the jobs
    still waiting when no result has come for PZ_JOB_TIMEOUT_S."""
    for j in jobs:
        q.submit(j)
    pending = {j['id'] for j in jobs}
    out = {}
    t_end = time.time() + TIMEOUT_S
    last_reap = 0.0
    while pending and time.time() < t_end:
        for jid in list(pending):
            r = q.result(jid)
            if r is not None or q.is_dead(jid):
                out[jid] = r
                pending.discard(jid)
                t_end = time.time() + TIMEOUT_S   # the wait is per job, as before
                if progress:
                    progress(len(out), len(jobs))
        if hasattr(q, 'reap') and time.time() - last_reap > 1.0:
            q.reap()                       # anyone may return expired leases
            last_reap = time.time()
        if pending:
            time.sleep(0.05)
    for jid in pending:
        out[jid] = None
    return out


def logs(tmp):
    """The fleet, broker and worker logs of a run, as one text."""
    parts = []
    for name in sorted(os.listdir(tmp)):
        p = os.path.join(tmp, name)
        if name.endswith('.log') and os.path.isfile(p) and os.path.getsize(p):
            parts.append(f'==> {name} <==\n' + open(p, errors='replace').read())
    return '\n'.join(parts)
