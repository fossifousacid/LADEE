#!/usr/bin/env python3
"""Write a human-readable schematic of one design, checked against the
netlist that the simulations use.

    python3 scripts/schematic.py <name> '<design json>'   -> results/<name>/SCHEMATIC.md

The drawing is a fixed text figure with each part's value filled in. The
parts table is not typed by hand: it is parsed from sims/circuit.netlist()
for this design at typical process, with the test bench and board
parasitics left out. The script then checks that every part named in the
drawing is in that netlist between the nodes the drawing shows, with the
value the drawing shows, and that the netlist has no design part the drawing
leaves out. It stops with an error if either check fails.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'sims'))
import circuit  # noqa: E402
import sim  # noqa: E402

# part -> (node a, node b, value key, what it does); X parts list their pins
DRAWN = {
    'RX': ('VCC', 'VX', 'rx', 'drain rail divider, top'),
    'RY': ('VX', '0', 'ry', 'drain rail divider, bottom'),
    'CX': ('VX', '0', 'cx', 'drain rail decoupling (electrolytic)'),
    'RD1': ('VX', 'D1', 'rd', 'drain load, J1'),
    'RD2': ('VX', 'D2', 'rd', 'drain load, J2'),
    'RS1': ('S1', 'T', 'rs', 'source resistor, J1'),
    'RS2': ('S2', 'T', 'rs', 'source resistor, J2'),
    'RT': ('T', 'VEE', 'rt', 'tail to -18 V'),
    'CIN1': ('D1', 'AP', 'cin', 'drain J1 to op amp A (+), film'),
    'CIN2': ('D2', 'AM', 'cin', 'drain J2 to op amp A (-), film'),
    'RZ1': ('AP', '0', 'rz', 'op amp A (+) to ground'),
    'CC1': ('AP', '0', 'cc', 'op amp A (+) to ground, C0G'),
    'RZ2': ('AM', 'AO', 'rz', 'op amp A feedback'),
    'CC2': ('AM', 'AO', 'cc', 'op amp A feedback, C0G'),
    'RI1': ('AO', 'BM', 'ri', 'inverter input'),
    'RI2': ('BM', 'BO', 'ri', 'inverter feedback'),
    'RBP': ('BP', '0', 'ri/2', 'inverter (+) bias'),
    'RF1': ('BO', 'S1', 'rf', 'feedback, inverted output to source J1'),
    'RF2': ('AO', 'S2', 'rf', 'feedback, output to source J2'),
    'RISO': ('AO', 'OUT', 'riso', 'output isolation'),
    'CG1': ('G1', '0', 'cg', 'gate J1 to ground, C0G'),
    'CG2': ('G2', '0', 'cg', 'gate J2 to ground, C0G'),
    'CB': ('BM', 'BO', 'cb', 'inverter feedback capacitor, C0G'),
}
OPTIONAL = {'CG1': 'cg', 'CG2': 'cg', 'CB': 'cb'}   # present only when the value > 0
ACTIVE = {'XJ1': ('G1', 'S1', 'D1'), 'XJ2': ('G2', 'S2', 'D2'),
          'XUA': ('AP', 'AM', 'VCC', 'VEE', 'AO'), 'XUB': ('BP', 'BM', 'VCC', 'VEE', 'BO')}
# board parasitics and test bench, not design parts
NOT_DESIGN = re.compile(r'^(VPOS|VNEG|RSUP|LSUP|CDEP|CDEN|CDCP|CDCN|R\w*esr|L\w*esl|CPZ|RPZN|VPZ|CPAD|LHOLD|RHOLD|'
                        r'VGH|LF1|LF2|LOUT|CLOAD|RLK)', re.I)
# a series ESR/ESL chain (circuit._cap) or trace inductor sits between the
# drawn node and the part; these map the chain's inner node to the drawn one
ALIAS = {'AOF': 'AO', 'BOF': 'BO', 'OUTI': 'OUT'}

FIG = r"""
                 +18 V (VCC)
                    |
                   RX {rx}
                    |
  VX ---+-----------+------------------+
        |           |                  |
       RY {ry}     RD1 {rd}           RD2 {rd}
        |           |                  |
       GND          D1 --CIN1 {cin}--> AP (op amp A +)     AP --RZ1 {rz}-- GND,  AP --CC1 {cc}-- GND
  VX --CX {cx}-- GND |                 D2 --CIN2 {cin}--> AM (op amp A -)
                    |                  |                  AM --RZ2 {rz}-- AO,   AM --CC2 {cc}-- AO
  piezo (~1 nF) +--G1   J1         J2   G2--+ piezo -      op amp A: OPA1692, AP/AM in, AO out
  floating,     |   (JFE2325 pair)          |
  between G1/G2 CG1 {cg}   S1     S2      CG2 {cg}         AO --RI1 {ri}-- BM --RI2 {ri}-- BO
                |    |      |               |                  (CB {cb} across RI2)
               GND  RS1 {rs} RS2 {rs}       GND           op amp B: OPA1692, BP (+, RBP {rbp} to GND),
                     |      |                                BM (-), BO out: unity inverter of AO
                     +--T---+
                        |                                 BO --RF1 {rf}--> S1    AO --RF2 {rf}--> S2
                       RT {rt}
                        |                                 AO --RISO {riso}--> OUT (to the load)
                     -18 V (VEE)
  Supplies: +-18 V, each rail decoupled by 10 uF electrolytic + 100 nF ceramic at the op amps.
  No gate resistor: each gate's DC level is set by the JFET's own drain-gate leakage.
"""


def fmt(v, unit):
    if v == 0:
        return 'none'
    for s, m in (('M', 1e6), ('k', 1e3), ('', 1), ('m', 1e-3), ('u', 1e-6), ('n', 1e-9), ('p', 1e-12)):
        if abs(v) >= m * 0.999:
            x = v / m
            return f'{x:.3g}{s}{unit}'
    return f'{v:g}{unit}'


def parse(net):
    parts = {}
    for line in net.splitlines():
        t = line.split()
        if not t or t[0].startswith(('.', '*')) or NOT_DESIGN.match(t[0]):
            continue
        if t[0][0] in 'RCL':
            parts[t[0].upper()] = (t[1], t[2], float(t[3]))
        elif t[0][0] == 'X':
            parts[t[0].upper()] = tuple(x for x in t[1:] if '=' not in x)
    return parts


def resolve(node, parts):
    """Follow an ESR/ESL chain from circuit._cap back to the drawn node."""
    if node in ALIAS:
        return ALIAS[node]
    return node


def main():
    name, design = sys.argv[1], json.loads(sys.argv[2])
    v = dict(circuit.DEFAULT); v.update(design)
    p = sim.process_from({})
    net = circuit.netlist(v, p, src='VPZ PZP PZN DC 0')
    got = parse(net)
    errs = []
    # capacitors with ESR/ESL: CIN1 D1 IN1_r ... -> find the chain end
    def cap_ends(cname):
        a, b, val = got[cname]
        base = cname[1:]
        chain_end = b
        for k, (x, y, *_r) in got.items():
            pass
        m = re.search(rf'^R{base}esr (\S+) (\S+) ', net, re.M | re.I)
        if m:
            m2 = re.search(rf'^L{base}esl (\S+) (\S+) ', net, re.M | re.I)
            chain_end = m2.group(2) if m2 else chain_end
        return a, chain_end, val
    rows = []
    for part, (na, nb, key, what) in DRAWN.items():
        want = v['ri'] / 2 if key == 'ri/2' else v[key]
        if part in OPTIONAL and want <= 0:
            if part in got:
                errs.append(f'{part}: value 0 in the design but present in the netlist')
            continue
        if part not in got:
            errs.append(f'{part}: drawn but not in the netlist')
            continue
        a, b, val = cap_ends(part) if part[0] == 'C' else got[part]
        a, b = resolve(a, got), resolve(b, got)
        if {a, b} != {na, nb}:
            errs.append(f'{part}: drawn {na}-{nb}, netlist {a}-{b}')
        if abs(val - want) > 1e-9 * max(abs(want), 1e-15):
            errs.append(f'{part}: drawn {want:g}, netlist {val:g}')
        unit = 'F' if part[0] == 'C' else 'ohm'
        rows.append((part, fmt(want, unit), f'{na} - {nb}', what))
    for part, pins in ACTIVE.items():
        if part not in got or tuple(got[part][:len(pins)]) != pins:
            errs.append(f'{part}: pins {got.get(part)} differ from the drawing {pins}')
    drawn_names = set(DRAWN) | set(ACTIVE)
    for part in got:
        if part not in drawn_names and not re.match(r'^(RNG|CNG)$', part):
            errs.append(f'{part}: in the netlist but not drawn')
    if errs:
        print('SCHEMATIC CHECK FAILED:\n  ' + '\n  '.join(errs))
        sys.exit(1)
    vals = {k: fmt(v[k], 'F' if k.startswith('c') else '') for k in ('rx', 'ry', 'rd', 'cin', 'rz', 'cc', 'cg', 'ri',
                                                                    'cb', 'rs', 'rf', 'rt', 'riso', 'cx')}
    vals['rbp'] = fmt(v['ri'] / 2, '')
    fig = FIG.format(**vals)
    out = [f'# Schematic: design {name}', '',
           'Checked against the simulated netlist by scripts/schematic.py: every part below is in',
           'sims/circuit.netlist() for this design between the nodes shown, with this value, and the',
           'netlist has no design part that is not shown. Resistor values in ohms.', '',
           '```', fig.strip('\n'), '```', '',
           '| Part | Value | Between | What it does |', '|---|---|---|---|']
    out += [f'| {r[0]} | {r[1]} | {r[2]} | {r[3]} |' for r in rows]
    out += ['| XJ1, XJ2 | JFE2325 (one dual) | G, S, D as drawn | input pair, no gate resistor |',
            '| XUA, XUB | OPA1692 (one dual) | as drawn | A: differential transimpedance; B: unity inverter |',
            '', 'Tolerance classes (assumptions): ' + ', '.join(f'{k} {circuit.TOL[k] * 100:g} %' for k in
                                                         ('rs', 'rf', 'rd', 'ri', 'rz', 'rt', 'riso', 'rx', 'ry',
                                                          'cin', 'cc', 'cg', 'cb', 'cx')) + '.']
    d = os.path.join(ROOT, 'results', name)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'SCHEMATIC.md'), 'w').write('\n'.join(out) + '\n')
    print('schematic OK', os.path.join(d, 'SCHEMATIC.md'))


if __name__ == '__main__':
    main()
