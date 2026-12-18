#!/usr/bin/env python3
"""Make the ngspice copies of the vendor models and check every file against SHA256SUMS.

    python3 models/derive.py

OPA1692 (TI):  T_ABS=-273.15 -> noisy=0, '( TCE=0' -> '(TCE=0', strip CR.
BC847C (Diodes): strip CR, comment out the bare 'BJTs' line (ngspice would read it as a B source).
"""
import hashlib, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DERIVED = {
    'opa1692_ti_ngspice.lib': ('opa1692_ti.lib', lambda t: t.replace('\r', '').replace('( TCE=0', '(TCE=0')
                                                              .replace('T_ABS=-273.15', 'noisy=0')),
    'dio_bc847c_ngspice.lib': ('dio_bc847c.lib', lambda t: '\n'.join('* ' + l if l.strip() == 'BJTs' else l
                                                                     for l in t.replace('\r', '').split('\n'))),
}
ok = True
for out, (src, fix) in DERIVED.items():
    if os.path.exists(os.path.join(HERE, src)):
        text = fix(open(os.path.join(HERE, src), newline='').read())
        open(os.path.join(HERE, out), 'w', newline='').write(text)
for line in open(os.path.join(HERE, 'SHA256SUMS')):
    h, name = line.split()
    p = os.path.join(HERE, name)
    if not os.path.exists(p):
        print(f'MISSING  {name}'); continue
    good = hashlib.sha256(open(p, 'rb').read()).hexdigest() == h
    ok &= good
    print(('ok       ' if good else 'DIFFERS  ') + name)
sys.exit(0 if ok else 1)
