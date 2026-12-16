#!/usr/bin/env python3
"""Prove the v4 drawing and the simulated netlist are the same circuit.
Compares v4/schematic/netlist/t4c_cascode.spice (xschem, from the drawing;
run ./render.sh first) with the netlist v4/sim/run_sim4.py builds for a
floating piezo, DC-coupled feedback and the BC848B cascode, plus the piezo
source VPZ from v4/sim/tb4.sp (its PZNEG placeholder set to PZC, as
run_sim4.py does for a floating piezo)."""
import os, sys, re, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'v4', 'sim'))
import run_sim4 as r4  # noqa: E402


def elements(text):
    out = {}
    for line in text.splitlines():
        line = line.split(';')[0].strip()
        if not line or line[0] in '*.+':
            continue
        tok = line.split()
        name = tok[0].upper()
        kind = name[0]
        if kind in 'RC':
            nodes, val = frozenset(t.upper() for t in tok[1:3]), tok[3]
        elif kind == 'V':
            nodes, val = tuple(t.upper() for t in tok[1:3]), ' '.join(tok[3:])
        elif kind == 'X':
            m = [i for i, t in enumerate(tok) if '=' not in t]
            nodes = tuple(t.upper() for t in tok[1:m[-1]])
            val = ' '.join([tok[m[-1]]] + sorted(t for t in tok[m[-1] + 1:] if '=' in t))
        else:
            continue
        val = re.sub(r'\s*m=1\b', '', val).strip()
        out[name] = (nodes, val)
    return out


STEM = sys.argv[1] if len(sys.argv) > 1 else 't4c_cascode'
NJ = int(sys.argv[2]) if len(sys.argv) > 2 else 2
sch = elements(open(os.path.join(HERE, 'netlist', STEM + '.spice')).read())
p = dict(r4.DEFAULTS)
p.update(topo=1, pz_conn=2, n_jfet=NJ, casc=1, bjt=1)
r4.derive(p)
work = tempfile.mkdtemp(prefix='chk4_')
r4.build(p, work)
cir = open(os.path.join(work, 'frontend.cir')).read()
vpz = [l for l in open(os.path.join(ROOT, 'v4', 'sim', 'tb4.sp')) if l.startswith('VPZ')][0].replace('PZNEG', 'PZC')
hand = elements(cir + '\n' + vpz)
hand['VPZ'] = (hand['VPZ'][0], 'DC 0 AC 1')
bad = 0
for name in sorted(set(sch) | set(hand)):
    a, b = sch.get(name), hand.get(name)
    if a != b:
        bad += 1
        print(f'MISMATCH {name}:\n   schematic: {a}\n   netlist:   {b}')
print(f'{len(sch)} elements in schematic, {len(hand)} in netlist, {bad} mismatches')
sys.exit(1 if bad else 0)
