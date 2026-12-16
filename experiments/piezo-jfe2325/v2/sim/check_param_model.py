#!/usr/bin/env python3
"""Check that v2/circuit/jfe2325_param.lib at its defaults is the same
device as the user's models/user/jfe2325_ng.lib (DC sweep and noise)."""
import os, subprocess, tempfile, numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TB = """* check
.options gmin=1e-16
.include {lib}
VD d 0 5
VG g 0 0 ac 1
XJ g 0 dd {sub}
VM d dd 0
.control
dc VG -1.2 0.2 0.01
wrdata {out}_dc.txt i(VM)
.endc
.end
"""
TBN = """* noise
.options gmin=1e-16
.include {lib}
VDD vdd 0 5
RD vdd d 2.2k noisy=0
VIN g 0 dc 0 ac 1
XJ g 0 d {sub}
.control
noise v(d) VIN dec 20 10 100k
setplot noise1
wrdata {out}_nz.txt inoise_spectrum
.endc
.end
"""
w = tempfile.mkdtemp()
res = {}
for tag, lib, sub in (('user', f'{ROOT}/models/user/jfe2325_ng.lib', 'JFE2325'),
                      ('param', f'{ROOT}/v2/circuit/jfe2325_param.lib', 'JFE2325P')):
    for t in (TB, TBN):
        open(f'{w}/x.sp', 'w').write(t.format(lib=lib, sub=sub, out=f'{w}/{tag}'))
        subprocess.run(['ngspice', '-b', f'{w}/x.sp'], capture_output=True, cwd=w)
    res[tag] = (np.loadtxt(f'{w}/{tag}_dc.txt')[:, 1], np.loadtxt(f'{w}/{tag}_nz.txt')[:, 1])
ddc = np.max(np.abs(res['user'][0] - res['param'][0])) / np.max(np.abs(res['user'][0]))
dnz = np.max(np.abs(res['user'][1] / res['param'][1] - 1))
print(f'max relative difference: drain current {ddc:.2e}, input noise {dnz:.2e}')
print('SAME DEVICE' if ddc < 1e-6 and dnz < 1e-6 else 'DIFFERENT')
