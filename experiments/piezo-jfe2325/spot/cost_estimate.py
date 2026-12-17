#!/usr/bin/env python3
"""What would a study cost on EC2 Spot, and how long would it take?

    python3 spot/cost_estimate.py --sims 1e6 --sim-seconds 0.08
    python3 spot/cost_estimate.py --study moga_t1 --sims 1e6      # seconds per run from the study store

Model (simple on purpose, every input is a flag):
  core-hours = sims * seconds-per-sim / 3600 * (1 + rerun share)
  one ngspice per vCPU; instances bill per second while running
  boot time (install ngspice, fetch code) is paid once per instance

Default prices are the us-east-1 Linux hourly prices shown on
instances.vantage.sh on 2026-12-15 (spot changes all the time; check
before you rely on them):
  c7a.16xlarge  64 vCPU  spot $1.021   on-demand $3.284
  c7a.2xlarge    8 vCPU  spot $0.190   on-demand $0.411  (page copy dated 2026-12-13)
The head node (Dakota + the queue) is a small on-demand instance or
your own machine; SQS and S3 request costs at these volumes are cents
and are listed separately.
"""
import argparse, math, os, sys

PRICES = {  # name: (vCPU, spot $/h, on-demand $/h)
    'c7a.16xlarge': (64, 1.021, 3.284),
    'c7a.2xlarge': (8, 0.190, 0.411),
}
# NOT CHECKED: AWS's SQS and S3 pricing pages did not show their price
# tables to the tool I read them with (2026-12-15). These are commonly
# quoted list prices; override them with the flags if they're wrong.
# AWS's page does confirm each 64 KB of payload counts as one SQS request.


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sims', type=float, required=True, help='ngspice runs in the study')
    ap.add_argument('--sim-seconds', type=float, help='CPU seconds per ngspice run')
    ap.add_argument('--study', help='take seconds per run from this study in the store')
    ap.add_argument('--db', help='the study store (default results/studies.sqlite)')
    ap.add_argument('--instance', default='c7a.2xlarge', choices=PRICES)
    ap.add_argument('--instances', type=int, default=10)
    ap.add_argument('--rerun-share', type=float, default=0.05,
                    help='work redone because of reclaims (5%% is a cautious guess)')
    ap.add_argument('--boot-min', type=float, default=3.0)
    ap.add_argument('--sims-per-job', type=int, default=1)
    ap.add_argument('--sqs-per-million', type=float, default=0.40, help='unchecked default')
    ap.add_argument('--s3-put-per-1000', type=float, default=0.005, help='unchecked default')
    a = ap.parse_args()

    s = a.sim_seconds
    if a.study:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dakota'))
        import store
        xs = []
        for e in store.evals(a.study, a.db):
            r = e.get('result') or {}
            xs += [c['metrics']['sim_seconds'] for c in r.get('corners', [])
                   if 'sim_seconds' in c.get('metrics', {})]
        s = sum(xs) / len(xs)
        print(f'measured: {len(xs)} ngspice runs, mean {s:.3f} s each')
    vcpu, spot, od = PRICES[a.instance]
    core_h = a.sims * s / 3600 * (1 + a.rerun_share)
    wall_h = core_h / (vcpu * a.instances) + a.boot_min / 60
    inst_h = wall_h * a.instances
    jobs = a.sims / a.sims_per_job
    # send + receive + visibility heartbeats (~1) + delete per job, one PUT per job
    msg = jobs * 4 / 1e6 * a.sqs_per_million
    put = jobs / 1000 * a.s3_put_per_1000
    print(f'{a.sims:.3g} runs x {s:.3g} s = {core_h:.1f} core-hours (incl. {a.rerun_share:.0%} reruns)')
    print(f'{a.instances} x {a.instance} ({vcpu} vCPU): about {wall_h*60:.0f} min wall clock')
    print(f'  compute on spot      ${inst_h*spot:9.2f}')
    print(f'  same on on-demand    ${inst_h*od:9.2f}')
    print(f'  SQS + S3 requests    ${msg+put:9.2f}  ({a.sims_per_job} run(s) per job; request prices not checked)')


if __name__ == '__main__':
    main()
