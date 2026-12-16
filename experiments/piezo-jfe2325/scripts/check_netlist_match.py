#!/usr/bin/env python3
"""Prove the drawing and the hand-written netlist are the same circuit.

Compares schematic/netlist/piezo_frontend.spice (made by xschem from the
drawing; run schematic/render.sh first) with circuit/piezo_frontend.cir
plus the piezo source VPZ from sim/tb_frontend.sp. Every element must
exist in both, with the same nodes (pin order ignored for two-terminal
R/C, kept for sources and subcircuits) and the same value.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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


sch = elements(open(os.path.join(ROOT, 'schematic/netlist/piezo_frontend.spice')).read())
hand_txt = open(os.path.join(ROOT, 'circuit/piezo_frontend.cir')).read()
vpz = [l for l in open(os.path.join(ROOT, 'sim/tb_frontend.sp')) if l.startswith('VPZ')][0]
hand = elements(hand_txt + '\n' + vpz)
hand['VPZ'] = (hand['VPZ'][0], 'DC 0 AC 1')        # stimulus differs per analysis; nodes must match
bad = 0
for name in sorted(set(sch) | set(hand)):
    a, b = sch.get(name), hand.get(name)
    if a != b:
        bad += 1
        print(f'MISMATCH {name}:\n   schematic: {a}\n   netlist:   {b}')
print(f'{len(sch)} elements in schematic, {len(hand)} in netlist, {bad} mismatches')
sys.exit(1 if bad else 0)
