"""What a job is, and how a worker executes one.

A job is one Dakota evaluation: one design point plus the list of
process/temperature corners to simulate it at. Jobs are plain JSON so
that any queue can carry them (a directory, SQS, Redis...).

    {"id": "mc-17-ab12", "design": {"rd": 2200, ...},
     "corners": [{"name": "typ", "temp": 25, "process": {"idss1": 3.85e-4, ...}}]}

A result is {"id", "worker", "corners": [{"name", "metrics": {...}}], ...}.
Results are deterministic for a given job, so running a job twice (which
happens when a spot node dies after finishing but before reporting) is
harmless: the second result simply overwrites the first.
"""
import json, os, socket, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Which simulator a job asks for (job["sim"], set by dakota/study.py's
# callers: mc.py and moga.py ask for 'piezo'). Register each one here:
#     SIMS = {'perf': my_sim.run, ...}
# A simulator is called as run(params, temp_c=...) and returns a dict of
# metrics, with 'ok': True when it finished. If it stops a sample at the
# first failed requirement, it puts the requirement's name in 'fail_check'
# and leaves out the metrics it never measured.
def _selftest(params, temp_c=25.0):
    """A stand-in simulator with no circuit, for testing the queues and
    fleets (spot/aws/test_with_moto.sh): deterministic and instant."""
    a, b = params.get('a', 1.0), params.get('b', 1.0)
    return {'ok': True, 'y': a * b + temp_c, 'z': a - b}


def _piezo(params, temp_c=25.0):
    """The JFE2325 + OPA1692 piezo preamp (sims/sim.py)."""
    sys.path.insert(0, os.path.join(ROOT, 'sims'))
    import sim
    return sim.run(params, temp_c)


SIMS = {'selftest': _selftest, 'piezo': _piezo}


def execute(job):
    t0 = time.time()
    out = []
    if job.get('sim') not in SIMS:
        raise KeyError(f"no simulator registered as {job.get('sim')!r} in spot/jobs.py")
    sim = SIMS[job['sim']]
    for c in job['corners']:
        params = dict(job['design'])
        params.update(c.get('process', {}))
        m = sim(params, temp_c=c.get('temp', 25.0))
        out.append({'name': c['name'], 'metrics': m})
    return {'id': job['id'], 'attempts': job.get('attempts', 0), 'worker': f'{socket.gethostname()}:{os.getpid()}',
            'elapsed_s': time.time() - t0, 'corners': out}


def atomic_write_json(path, obj):
    tmp = f'{path}.tmp.{os.getpid()}'
    with open(tmp, 'w') as f:
        json.dump(obj, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
