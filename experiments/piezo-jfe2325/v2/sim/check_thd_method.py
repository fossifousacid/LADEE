#!/usr/bin/env python3
"""Check the THD measurement (transient settings + least-squares fit) on a
circuit with known distortion: out = 10*(x + a2*x^2 + a3*x^3) behind a
1 nF source capacitor and a slow 100 uF/10 k high-pass (to include drift).
Expected THD = sqrt((a2*A/2)^2 + (a3*A^2/4)^2) / (1 + 3*a3*A^2/4)."""
import math, os, sys, tempfile, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_sim2 as r
NET = """* known distortion
VPZ PZ 0 DC 0 SIN(0 {amp} {f0})
C1 PZ X 100u
R1 X 0 10k
B1 OUT 0 V = 10*(v(x) + {a2}*v(x)*v(x) + {a3}*v(x)*v(x)*v(x))
.options {solver}
.control
tran {ts} {stop} 0 {ts}
linearize v(out)
wrdata {out} v(out)
.endc
.end
"""
w = tempfile.mkdtemp()
worst = 0
for a2, a3, A, f0 in [(2e-3, 0, 0.0707, 1e3), (1e-3, 0, 0.424, 1e3), (0, 4e-4, 0.424, 1e3), (0, 4e-4, 0.424, 1e4),
                      (1e-4, 0, 0.0707, 1e3), (0, 0, 0.424, 1e4), (0, 0, 0.424, 1e3)]:
    ts = 1 / (f0 * 1024)
    open(f'{w}/k.sp', 'w').write(NET.format(amp=A, f0=f0, a2=a2, a3=a3, ts=ts, stop=8 / f0,
                                            out=f'{w}/k.txt', solver=r.SOLVERS[0]))
    r.ngspice(open(f'{w}/k.sp').read(), w, 'k', 60)
    d = np.loadtxt(f'{w}/k.txt', skiprows=1)
    keep = d[:, 0] >= 4 / f0 - ts / 2
    got, _ = r.thd_of(d[keep, 0], d[keep, 1], f0)
    want = 100 * math.hypot(a2 * A / 2, a3 * A * A / 4) / (1 + 3 * a3 * A * A / 4)
    worst = max(worst, abs(got - want))
    print(f'expected {want:.3e} %   measured {got:.3e} %')
print(f'largest error {worst:.1e} % (THD points)')
