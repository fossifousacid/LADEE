"""Client for the HTTP job queue (spot/fly/broker.py): the Fly.io backend.

Producer side (Dakota's driver):  submit, result, is_dead
Consumer side (workers):          claim, heartbeat, complete
Both long-poll, so a waiting driver costs one request per ~20 s, not 20 a
second. Stdlib only (urllib), so nothing extra to install.

Environment:
  PZ_BROKER_URL    e.g. https://pz-sim.fly.dev  (or http://127.0.0.1:8080 to test)
  PZ_BROKER_TOKEN  shared secret, the same value as the app's Fly secret
"""
import json, os, time, urllib.error, urllib.request

WAIT_S = 20


class HttpQueue:
    def __init__(self, url=None, token=None):
        self.url = (url or os.environ['PZ_BROKER_URL']).rstrip('/')
        self.token = token if token is not None else os.environ['PZ_BROKER_TOKEN']
        self._dead = set()

    def _call(self, method, path, body=None, timeout=WAIT_S + 15):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, method=method,
                                     headers={'Authorization': f'Bearer {self.token}',
                                              'Content-Type': 'application/json'})
        for attempt in range(6):          # the broker may be starting (Fly auto-start)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = r.read()
                    return r.status, (json.loads(raw) if raw else None)
            except urllib.error.HTTPError as e:
                if e.code in (401, 400, 404):
                    raise SystemExit(f'broker said {e.code}: {e.read()[:200]!r}')
                err = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                err = e
            time.sleep(min(10, 0.5 * 2 ** attempt))
        raise ConnectionError(f'broker unreachable at {self.url}: {err}')

    # ---------------- producer side
    def submit(self, job):
        self._call('POST', '/jobs', job)

    def result(self, job_id):
        try:
            _, r = self._call('GET', f'/result/{job_id}?wait={WAIT_S}')
        except ConnectionError:
            return None                    # the driver's own timeout decides
        if r['state'] == 'dead':
            self._dead.add(job_id)
        return r['result'] if r['state'] == 'done' else None

    def is_dead(self, job_id):
        return job_id in self._dead

    # ---------------- consumer side
    def claim(self, worker_id):
        code, r = self._call('POST', f'/claim?wait={WAIT_S}&worker={worker_id}')
        if code == 204 or not r:
            return None, None
        return r['job'], r['lease']

    def heartbeat(self, lease):
        try:
            self._call('POST', f'/heartbeat/{lease}', timeout=15)
        except ConnectionError:
            pass

    def complete(self, lease, result):
        self._call('POST', f'/complete/{lease}', result)

    def stats(self):
        return self._call('GET', '/stats')[1]
