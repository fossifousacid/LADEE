#!/usr/bin/env python3
"""Measure the largest clean input of a v3 design with real THD sweeps and
compare it with run_sim3's operating-point estimate (swing_in_mVrms).

    python3 v3/sim/check_swing.py n_jfet=2 rb=300 rd=22k rs1=100 [temp=25] [f=1000]

Prints the level (mV rms at the piezo) where THD crosses 0.01 % and 0.1 %,
found by bisection between 50 mV and 3 V rms.
"""
import json, math, os, sys, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_sim3 as r3  # noqa: E402
from run_sim import spice_num  # noqa: E402


def crossing(p, work, temp, f0, limit, lo=0.05, hi=3.0, iters=9):
    """Level (V rms) where THD reaches `limit` percent, by bisection in log level."""
    thd_lo = r3.thd_at(p, work, temp, lo, f0, 'sw')[0]
    if thd_lo >= limit:
        return lo, thd_lo
    for _ in range(iters):
        mid = math.sqrt(lo * hi)
        v = r3.thd_at(p, work, temp, mid, f0, 'sw')
        if v is None or v[0] >= limit:
            hi = mid
        else:
            lo = mid
    return lo, None


def measure(params, temp=25.0, freqs=(1e3, 1e4)):
    p = dict(r3.DEFAULTS)
    p.update({k: float(v) for k, v in params.items()})
    work = tempfile.mkdtemp(prefix='pz3sw_')
    try:
        m = r3._run(dict(p, thd=0), temp, work, 60)
        out = {'estimate_mVrms': m.get('swing_in_mVrms'), 'estimate_limit': m.get('swing_limit')}
        for f0 in freqs:
            for lim in (0.01, 0.1):
                v, _ = crossing(p, work, temp, f0, lim)
                out[f'thd_{lim:g}pct_at_{f0 / 1e3:g}k_mVrms'] = 1e3 * v
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    args = dict(a.split('=', 1) for a in sys.argv[1:])
    temp = spice_num(args.pop('temp', '25'))
    print(json.dumps(measure({k: spice_num(v) for k, v in args.items()}, temp), indent=1))
