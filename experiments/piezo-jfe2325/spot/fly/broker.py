#!/usr/bin/env python3
"""The job queue for the Fly.io backend: a small HTTP server that holds
jobs and results in memory. It runs as the one Machine of the Fly app
(fly.toml); Dakota's driver (on your computer) and the workers (other
Machines of the same app) both reach it at https://<app>.fly.dev.

Same semantics as the directory queue (spot/queue_dir.py) and SQS:
  POST /jobs                 submit a job                      (driver)
  GET  /result/<id>?wait=20  the result, waiting up to 20 s    (driver)
  POST /claim?wait=20        lease the next job                (worker)
  POST /heartbeat/<lease>    keep a lease alive                (worker)
  POST /complete/<lease>     store a result, end the lease     (worker)
  GET  /stats                counts                            (anyone with the token)
A lease that isn't renewed for LEASE_S goes back to pending (a worker
that died); after MAX_ATTEMPTS leases a job is dead and the driver is
told so. Every request needs  Authorization: Bearer $PZ_BROKER_TOKEN.

The broker exits after PZ_BROKER_IDLE_S (default 900 s) with no requests,
so its Machine stops and stops billing for CPU. Its state is in memory:
if it stops while a study runs, the drivers' jobs time out, Dakota
records failures, and the study resumes from its restart file.

    PZ_BROKER_TOKEN=... python3 spot/fly/broker.py --port 8080
"""
import argparse, hmac, json, os, socket, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

LEASE_S = float(os.environ.get('PZ_LEASE_S', '30'))
MAX_ATTEMPTS = int(os.environ.get('PZ_MAX_ATTEMPTS', '5'))
MAX_WAIT_S = 25.0            # Fly's proxy closes idle requests after 60 s
MAX_BODY = 8 << 20


class Broker:
    def __init__(self):
        self.cv = threading.Condition()
        self.pending = []                 # job ids, FIFO
        self.jobs = {}                    # id -> job
        self.leases = {}                  # lease -> (job id, worker, expiry)
        self.results = {}                 # id -> result
        self.dead = set()
        self.last_req = time.time()
        self.served = 0

    def reap(self):
        # Wake the waiters only when a lease actually ran out. Notifying on
        # every call (as the first version did) made each woken waiter wake
        # all the others: ~100 idle long-polls kept the broker at 100+ % CPU.
        now = time.time()
        changed = False
        for lease, (jid, _, exp) in list(self.leases.items()):
            if exp > now:
                continue
            del self.leases[lease]
            changed = True
            if jid in self.results:
                continue
            job = self.jobs[jid]
            job['attempts'] = job.get('attempts', 0) + 1
            if job['attempts'] >= MAX_ATTEMPTS:
                self.dead.add(jid)
                print(f'job {jid}: lease ran out {job["attempts"]} times, giving up', flush=True)
            else:
                self.pending.append(jid)
                print(f'job {jid}: lease ran out (worker gone?), back in the queue', flush=True)
        if changed:
            self.cv.notify_all()

    def submit(self, job):
        with self.cv:
            jid = job['id']
            if jid not in self.jobs:
                job.setdefault('attempts', 0)
                self.jobs[jid] = job
                self.pending.append(jid)
                self.cv.notify_all()

    def claim(self, worker, wait):
        t_end = time.time() + wait
        with self.cv:
            while True:
                self.reap()
                while self.pending:
                    jid = self.pending.pop(0)
                    if jid in self.results or jid in self.dead:
                        continue
                    lease = uuid.uuid4().hex
                    self.leases[lease] = (jid, worker, time.time() + LEASE_S)
                    return {'lease': lease, 'job': self.jobs[jid]}
                left = t_end - time.time()
                if left <= 0:
                    return None
                self.cv.wait(min(left, LEASE_S / 3))

    def heartbeat(self, lease):
        with self.cv:
            if lease not in self.leases:
                return False                       # reaped: the job went back
            jid, w, _ = self.leases[lease]
            self.leases[lease] = (jid, w, time.time() + LEASE_S)
            return True

    def complete(self, lease, result):
        with self.cv:
            self.leases.pop(lease, None)
            # a job run twice (lease expired, then both finished) gives the
            # same answer; keep the first
            self.results.setdefault(result['id'], result)
            self.cv.notify_all()

    def result(self, jid, wait):
        t_end = time.time() + wait
        with self.cv:
            while True:
                self.reap()
                if jid in self.results:
                    return 'done', self.results[jid]
                if jid in self.dead:
                    return 'dead', None
                left = t_end - time.time()
                if left <= 0:
                    return 'waiting', None
                self.cv.wait(min(left, LEASE_S / 3))

    def stats(self):
        with self.cv:
            self.reap()
            return {'pending': len(self.pending), 'running': len(self.leases),
                    'done': len(self.results), 'dead': len(self.dead),
                    'workers': sorted({w for _, w, _ in self.leases.values()}),
                    'requests': self.served, 'idle_s': round(time.time() - self.last_req, 1)}


class DualStack(ThreadingHTTPServer):
    address_family = socket.AF_INET6        # [::] with IPv4 mapped: Fly's proxy and 6PN both reach it
    daemon_threads = True

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


B = Broker()
TOKEN = os.environ.get('PZ_BROKER_TOKEN', '')


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def _send(self, code, obj=None):
        body = json.dumps(obj if obj is not None else {}).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth(self):
        got = self.headers.get('Authorization', '')
        return bool(TOKEN) and hmac.compare_digest(got, f'Bearer {TOKEN}')

    def _body(self):
        n = int(self.headers.get('Content-Length', '0'))
        if n > MAX_BODY:
            raise ValueError('body too large')
        return json.loads(self.rfile.read(n) or b'{}')

    def _route(self, method):
        B.last_req = time.time()
        B.served += 1
        u = urlparse(self.path)
        parts = [p for p in u.path.split('/') if p]
        q = parse_qs(u.query)
        wait = min(MAX_WAIT_S, float(q.get('wait', ['0'])[0]))
        if parts == ['healthz']:
            return self._send(200, {'ok': True})
        if not self._auth():
            return self._send(401, {'error': 'missing or wrong token'})
        try:
            if method == 'POST' and parts == ['jobs']:
                job = self._body()
                if not isinstance(job.get('id'), str):
                    return self._send(400, {'error': 'job needs an id'})
                B.submit(job)
                return self._send(200, {'id': job['id']})
            if method == 'GET' and len(parts) == 2 and parts[0] == 'result':
                state, res = B.result(parts[1], wait)
                return self._send(200, {'state': state, 'result': res})
            if method == 'POST' and parts == ['claim']:
                got = B.claim(q.get('worker', ['?'])[0], wait)
                return self._send(200 if got else 204, got)
            if method == 'POST' and len(parts) == 2 and parts[0] == 'heartbeat':
                return self._send(200, {'held': B.heartbeat(parts[1])})
            if method == 'POST' and len(parts) == 2 and parts[0] == 'complete':
                B.complete(parts[1], self._body())
                return self._send(200, {})
            if method == 'GET' and parts == ['stats']:
                return self._send(200, B.stats())
        except (ValueError, KeyError) as e:
            return self._send(400, {'error': str(e)[:200]})
        return self._send(404, {'error': 'no such route'})

    def do_GET(self):
        self._route('GET')

    def do_POST(self):
        self._route('POST')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=int(os.environ.get('PORT', '8080')))
    ap.add_argument('--idle-exit', type=float, default=float(os.environ.get('PZ_BROKER_IDLE_S', '900')))
    a = ap.parse_args()
    if not TOKEN:
        raise SystemExit('set PZ_BROKER_TOKEN (fly secrets set PZ_BROKER_TOKEN=...)')
    try:
        srv = DualStack(('::', a.port), H)        # Fly: IPv4 and IPv6
    except OSError:                               # a host without IPv6
        srv = ThreadingHTTPServer(('0.0.0.0', a.port), H)
        srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f'broker on :{a.port}, lease {LEASE_S:g} s, idle exit {a.idle_exit:g} s', flush=True)
    while True:
        time.sleep(5)
        with B.cv:
            B.reap()
            busy = B.pending or B.leases
        if not busy and a.idle_exit and time.time() - B.last_req > a.idle_exit:
            print('idle: exiting so the Machine stops', flush=True)
            srv.shutdown()
            return


if __name__ == '__main__':
    main()
