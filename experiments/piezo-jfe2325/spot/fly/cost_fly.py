#!/usr/bin/env python3
"""What a study costs on Fly.io Machines, and how long it takes.

    python3 spot/fly/cost_fly.py --machines 4 --hours 1.5
    python3 spot/fly/cost_fly.py --study moga_t1 --evals 1200 --machines 4   # CPU seconds from the study store

Prices: the per-hour table on https://fly.io/docs/about/pricing/ as read
on 2026-12-16 (the copy the tool showed was dated 2026-09-23; the page
doesn't say which region the table is for, and other regions cost more).
Machines bill per second while running; a stopped Machine bills only for
its root filesystem, and worker Machines started with --rm are destroyed
when they finish, so they cost nothing afterwards. Data transfer between
your computer and the broker is a few MB per study and is left out.
Free credits, if you have them, come off the same total.
"""
import argparse, os, sys

SIZES = {  # preset: (vCPU, $/hour) with the preset's smallest memory
    'shared-cpu-1x': (1, 0.0044),        # 512 MB: the broker
    'performance-1x': (1, 0.0431),
    'performance-2x': (2, 0.0861),
    'performance-4x': (4, 0.1722),
    'performance-8x': (8, 0.3444),
    'performance-16x': (16, 0.6889),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--size', default='performance-8x', choices=SIZES)
    ap.add_argument('--machines', type=int, default=4)
    ap.add_argument('--hours', type=float, help='wall-clock hours the workers run')
    ap.add_argument('--study', help='measure CPU seconds per evaluation from this study in the store')
    ap.add_argument('--db', help='the study store (default results/studies.sqlite)')
    ap.add_argument('--evals', type=float, help='evaluations in the study (with --study)')
    ap.add_argument('--boot-min', type=float, default=1.0, help='image pull and start, per Machine')
    ap.add_argument('--idle-min', type=float, default=5.0, help='workers wait this long for work before exiting')
    a = ap.parse_args()
    vcpu, rate = SIZES[a.size]
    if a.study:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'dakota'))
        import store
        xs = [e.get('result') for e in store.evals(a.study, a.db)]
        xs = [r['elapsed_s'] for r in xs if r and 'elapsed_s' in r]
        cpu_s = sum(xs) / len(xs)
        print(f'measured: {len(xs)} evaluations, {cpu_s:.1f} CPU s each on this computer')
        n = a.evals or len(xs)
        a.hours = n * cpu_s / 3600 / (vcpu * a.machines)
        print(f'{n:.0f} evaluations on {a.machines} x {a.size} ({vcpu * a.machines} vCPU): '
              f'about {a.hours * 60:.0f} min of work')
    if a.hours is None:
        raise SystemExit('give --hours or --study')
    paid_h = a.hours + (a.boot_min + a.idle_min) / 60
    workers = a.machines * rate * paid_h
    broker = SIZES['shared-cpu-1x'][1] * (paid_h + 0.25)
    print(f'{a.machines} x {a.size} at ${rate:.4f}/h for {paid_h:.2f} h each: ${workers:.2f}')
    print(f'broker (shared-cpu-1x, 512 MB) for the same time + 15 idle min: ${broker:.3f}')
    print(f'total: about ${workers + broker:.2f}   (dedicated vCPU-hour ${rate / vcpu:.4f})')


if __name__ == '__main__':
    main()
