"""A job queue made of directories: the local stand-in for SQS + S3.

    pending/<id>.json          waiting          (SQS: visible message)
    running/<id>.json@<wid>    leased           (SQS: in-flight message)
    done/<id>.json             result           (S3:  results/<id>.json)
    dead/<id>.json             gave up          (SQS: dead-letter queue)

Claiming is an atomic rename, so two workers can never take the same job.
A worker touches its leased file every few seconds. If a spot node is
reclaimed, its files stop being touched, the lease expires, and reap()
puts the job back in pending/ - exactly what an SQS visibility timeout
does. After MAX_ATTEMPTS leases a job goes to dead/.
"""
import json, os, time

LEASE_S = float(os.environ.get('PZ_LEASE_S', '6'))
MAX_ATTEMPTS = int(os.environ.get('PZ_MAX_ATTEMPTS', '5'))


class DirQueue:
    def __init__(self, root):
        self.root = root
        for d in ('pending', 'running', 'done', 'dead'):
            os.makedirs(os.path.join(root, d), exist_ok=True)

    def _p(self, *a):
        return os.path.join(self.root, *a)

    # ---------------- producer side (Dakota's driver)
    def submit(self, job):
        job.setdefault('attempts', 0)
        tmp = self._p('pending', f".{job['id']}.tmp")
        with open(tmp, 'w') as f:
            json.dump(job, f)
        os.replace(tmp, self._p('pending', f"{job['id']}.json"))

    def result(self, job_id):
        try:
            with open(self._p('done', f'{job_id}.json')) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def is_dead(self, job_id):
        return os.path.exists(self._p('dead', f'{job_id}.json'))

    def reap(self):
        """Return expired leases to pending/. Safe to call from anywhere."""
        now, n = time.time(), 0
        for name in os.listdir(self._p('running')):
            path = self._p('running', name)
            try:
                if now - os.path.getmtime(path) < LEASE_S:
                    continue
                job_id = name.split('.json@')[0]
                grab = f'{path}.reap{os.getpid()}'
                os.rename(path, grab)                  # only one reaper wins
                # (a file left as *.reapNNN by a reaper that was killed is
                # picked up again here on a later pass, since it stays stale)
            except OSError:
                continue
            with open(grab) as f:
                job = json.load(f)
            job['attempts'] = job.get('attempts', 0) + 1
            dest = 'dead' if job['attempts'] >= MAX_ATTEMPTS else 'pending'
            if not os.path.exists(self._p('done', f'{job_id}.json')):
                # unique temp name: two leases for one job (a re-run that was
                # itself reclaimed) can expire and be reaped at the same moment
                tmp = self._p(dest, f'.{job_id}.tmp.{os.getpid()}.{n}')
                with open(tmp, 'w') as f:
                    json.dump(job, f)
                os.replace(tmp, self._p(dest, f'{job_id}.json'))
                n += 1
            os.remove(grab)
        return n

    # ---------------- consumer side (workers on spot nodes)
    def claim(self, worker_id):
        for name in sorted(os.listdir(self._p('pending'))):
            if not name.endswith('.json') or name.startswith('.'):
                continue
            src = self._p('pending', name)
            dst = self._p('running', f'{name}@{worker_id}')
            try:
                os.rename(src, dst)                     # atomic: we own it
            except OSError:
                continue                                # someone else won
            os.utime(dst)
            with open(dst) as f:
                return json.load(f), dst
        return None, None

    def heartbeat(self, lease_path):
        try:
            os.utime(lease_path)
        except OSError:
            pass                                        # lease was reaped

    def complete(self, lease_path, result):
        tmp = self._p('done', f".{result['id']}.tmp.{os.getpid()}")
        with open(tmp, 'w') as f:
            json.dump(result, f)
        os.replace(tmp, self._p('done', f"{result['id']}.json"))
        try:
            os.remove(lease_path)
        except OSError:
            pass
