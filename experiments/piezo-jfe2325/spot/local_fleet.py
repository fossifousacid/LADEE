#!/usr/bin/env python3
"""Pretend to be an EC2 Spot Auto Scaling group, on one machine.

Starts N "instances" (process groups), each running K workers against a
directory queue. While Dakota runs, it reclaims instances at random,
the way AWS does:
  * notice  : 2-minute-warning style. The instance gets a NOTICE file,
              drains (finishes jobs in hand), then is terminated.
  * hard    : no warning, SIGKILL mid-job. Its leases expire and the
              jobs go back on the queue.
After each loss it launches a replacement after a short delay (what the
ASG does to keep desired capacity). Everything is logged to fleet.log.

    python3 spot/local_fleet.py --queue /tmp/q --instances 3 --slots 2 \
        --mean-life 4 --duration 120
"""
import argparse, json, os, random, signal, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--queue', required=True)
    ap.add_argument('--instances', type=int, default=3)
    ap.add_argument('--slots', type=int, default=2, help='workers per instance')
    ap.add_argument('--mean-life', type=float, default=5.0, help='seconds')
    ap.add_argument('--hard-frac', type=float, default=0.5,
                    help='share of reclaims that come with no notice')
    ap.add_argument('--replace-delay', type=float, default=1.0)
    ap.add_argument('--stop-file', required=True)
    ap.add_argument('--log', default='fleet.log')
    ap.add_argument('--seed', type=int, default=7)
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    log = open(a.log, 'a')
    stats = {'launched': 0, 'reclaimed_notice': 0, 'reclaimed_hard': 0}

    def say(**kv):
        kv['t'] = round(time.time(), 3)
        log.write(json.dumps(kv) + '\n'); log.flush()

    insts = {}

    def launch():
        stats['launched'] += 1
        iid = f'i-{stats["launched"]:04d}'
        notice = os.path.join(a.queue, f'NOTICE.{iid}')
        procs = [subprocess.Popen([sys.executable, os.path.join(HERE, 'worker.py'),
                                   '--queue', f'dir:{a.queue}', '--notice-file', notice],
                                  start_new_session=True)
                 for _ in range(a.slots)]
        insts[iid] = {'procs': procs, 'notice': notice,
                      'dies_at': time.time() + rnd.expovariate(1 / a.mean_life)}
        say(event='launch', instance=iid)

    for _ in range(a.instances):
        launch()
    pending_launch = []
    while not os.path.exists(a.stop_file):
        now = time.time()
        for iid, inst in list(insts.items()):
            if inst.get('draining'):
                # noticed instances finish the job in hand, then go away
                if all(p.poll() is not None for p in inst['procs']):
                    os.remove(inst['notice'])
                    say(event='terminated', instance=iid)
                    del insts[iid]
                    pending_launch.append(now + a.replace_delay)
                continue
            if now < inst['dies_at']:
                continue
            if rnd.random() < a.hard_frac:
                for p in inst['procs']:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                stats['reclaimed_hard'] += 1
                say(event='reclaim_hard', instance=iid)
                del insts[iid]
                pending_launch.append(now + a.replace_delay)
            else:
                open(inst['notice'], 'w').close()      # the 2-minute warning
                inst['draining'] = True
                stats['reclaimed_notice'] += 1
                say(event='reclaim_notice', instance=iid)
        for t in list(pending_launch):
            if now >= t:
                pending_launch.remove(t)
                launch()
        time.sleep(0.05)
    for inst in insts.values():
        for p in inst['procs']:
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
    say(event='fleet_stop', **stats)


if __name__ == '__main__':
    main()
