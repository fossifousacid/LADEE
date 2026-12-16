#!/usr/bin/env python3
"""Prove the v3 drawing and the hand-written netlist are the same circuit.
Compares v3/schematic/netlist/t3_lowpower.spice (xschem, from the drawing;
run ./render.sh first) with v3/circuit/t3_lowpower.cir plus the piezo
source VPZ from v3/sim/tb3.sp (with its PZNEG placeholder set to 0, as
run_sim3.py does)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
import re


# same comparison rules as scripts/check_netlist_match.py (v1)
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


sch = elements(open(os.path.join(HERE, 'netlist', 't3_lowpower.spice')).read())
cir = open(os.path.join(ROOT, 'v3', 'circuit', 't3_lowpower.cir')).read().replace('  OPAMP', '  OPAMP_OPA1692')
vpz = [l for l in open(os.path.join(ROOT, 'v3', 'sim', 'tb3.sp')) if l.startswith('VPZ')][0].replace('PZNEG', '0')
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
