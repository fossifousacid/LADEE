#!/usr/bin/env python3
"""One worker = one core = one ngspice at a time.

    python3 spot/worker.py --queue dir:/path/to/q        (local stand-in)
    python3 spot/worker.py --queue sqs                   (AWS, see spot/aws/)
    python3 spot/worker.py --queue https://app.fly.dev   (Fly.io, see spot/fly/)

A spot node runs `nproc` of these. Each loops: claim a job, simulate it,
report the result, repeat. It stops claiming new work as soon as the
node gets its interruption notice (on EC2: the 2-minute warning at
http://169.254.169.254/latest/meta-data/spot/instance-action; locally:
a NOTICE file), finishes the job in hand, and exits.
"""
import argparse, os, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from spot import jobs  # noqa: E402


def interruption_notice(notice_file):
    if notice_file:
        return os.path.exists(notice_file)
    return False


def run_dir(qroot, notice_file, idle_exit_s):
    from spot.queue_dir import DirQueue, LEASE_S
    q = DirQueue(qroot)
    wid = f'{os.uname().nodename}-{os.getpid()}'
    idle_since = time.time()
    while not interruption_notice(notice_file):
        q.reap()
        job, lease = q.claim(wid)
        if job is None:
            if idle_exit_s and time.time() - idle_since > idle_exit_s:
                return
            time.sleep(0.05)
            continue
        idle_since = time.time()
        stop = threading.Event()

        def beat():
            while not stop.wait(LEASE_S / 3):
                q.heartbeat(lease)
        threading.Thread(target=beat, daemon=True).start()
        result = jobs.execute(job)
        stop.set()
        q.complete(lease, result)


def run_http(url, notice_file, idle_exit_s):
    """Fly.io: the broker leases jobs over HTTP (long poll). A Machine being
    stopped sends SIGINT/SIGTERM; the job in hand is then simply not
    completed, its lease runs out and the broker gives it to another worker."""
    from spot.queue_http import HttpQueue
    q = HttpQueue(url)
    wid = f'{os.uname().nodename}-{os.getpid()}'
    idle_since = time.time()
    while not interruption_notice(notice_file):
        job, lease = q.claim(wid)
        if job is None:
            if idle_exit_s and time.time() - idle_since > idle_exit_s:
                return
            continue
        idle_since = time.time()
        stop = threading.Event()

        def beat():
            while not stop.wait(10):
                q.heartbeat(lease)
        threading.Thread(target=beat, daemon=True).start()
        result = jobs.execute(job)
        stop.set()
        q.complete(lease, result)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--queue', required=True, help='dir:<path>, sqs, or the broker URL')
    ap.add_argument('--notice-file', default=os.environ.get('PZ_NOTICE_FILE'))
    ap.add_argument('--idle-exit', type=float, default=0)
    a = ap.parse_args()
    if a.queue.startswith('dir:'):
        run_dir(a.queue[4:], a.notice_file, a.idle_exit)
    elif a.queue.startswith(('http://', 'https://')):
        run_http(a.queue, a.notice_file, a.idle_exit)
    elif a.queue == 'sqs':
        from spot.aws import worker_sqs
        worker_sqs.main()
    else:
        sys.exit(f'unknown queue {a.queue}')
