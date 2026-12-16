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
sys.path.insert(0, os.path.join(ROOT, 'sim'))
import run_sim  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'v2', 'sim'))
import run_sim2  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'v3', 'sim'))
import run_sim3  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'v4', 'sim'))
import run_sim4  # noqa: E402
import run_stab4  # noqa: E402
import run_full4  # noqa: E402

# which simulator a job asks for: "v1" (piezo_frontend.cir), "v2" (audio front ends),
# "v3" (low-power front end, OPA1692 at +-18 V), "v4" (no gate resistor, T4a/T4b)
SIMS = {'v1': run_sim.run, 'v2': run_sim2.run, 'v3': run_sim3.run, 'v4': run_sim4.run,
        'v4stab': run_stab4.run,   # board-level stability / HF / start-up (v4/sim/run_stab4.py)
        'v4full': run_full4.run}   # every spec in specs/specs.json: design, performance, stability


def execute(job):
    t0 = time.time()
    out = []
    sim = SIMS[job.get('sim', 'v1')]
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
