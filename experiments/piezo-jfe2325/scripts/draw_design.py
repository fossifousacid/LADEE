#!/usr/bin/env python3
"""Draw any searched design as a schematic, and check the drawing against
the netlist the simulations use.

    python3 scripts/draw_design.py <name> '<design json>' [--out dir]
        -> <dir>/schematic.png and <dir>/SCHEMATIC.md (default dir results/<name>)

Covers topologies 1, 2, 4, 5, 7, 8, 9, 10 and 11 (the ones that could be
evaluated). Only the parts this design fits are drawn: an optional branch
the optimizer took to "absent" is left out of the drawing and the parts
table.

Every part is drawn with the two nodes it connects (named on the drawing or
by a blue flag) and its value. The script then checks the drawing against
sims/circuit.netlist() for the same design at typical process, both ways:
every drawn part must be in the netlist between the same nodes with the
same value, and every design part in the netlist must be drawn. Test bench,
board parasitics (pads, ESR/ESL, trace and supply inductance) and the
simulator's numerical aids are not design parts. It stops with an error if
either check fails, so a drawing that does not match is never written.

Layout: panel 1 is the JFET front end, panel 2 the op amps and output,
panel 3 the bias networks and the added branches drawn between flags.
Flags with the same name are the same node.
"""
import json, os, re, sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'sims'))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import circuit  # noqa: E402
import sim  # noqa: E402
from draw_schematic import Sheet, INK, INK2, NET, LW  # noqa: E402

TOPOS = (1, 2, 4, 5, 7, 8, 9, 10, 11)
NOT_DESIGN = re.compile(r'^(VPOS|VNEG|RSUP|LSUP|CDEP|CDEN|CDCP|CDCN|R\w*esr|L\w*esl|CPZ|RPZN|VPZ|CPAD|LHOLD|'
                        r'RHOLD|BHOLD|VGH|LF1|LF2|LOUT|CLOAD|RLK|RJG|RJC|VBG)', re.I)
ALIAS = {'AOF': 'AO', 'BOF': 'BO', 'OUTI': 'OUT'}
WHAT = {   # value key -> what the part does (for the parts table)
    'rx': 'drain rail divider, top', 'ry': 'drain rail divider, bottom', 'cx': 'drain rail decoupling',
    'rd': 'drain load', 'rs': 'source resistor', 'rt': 'tail resistor', 'rte': 'tail to -18 V',
    'cin': 'drain coupling to the op amps', 'rz': 'op amp A DC path', 'cc': 'op amp compensation',
    'ri': 'unity inverter', 'ri/2': 'inverter (+) bias', 'rf': 'feedback to a source', 'rfo': 'feedback to a source',
    'cff': 'feedback lead', 'cb': 'inverter feedback capacitor', 'riso': 'output isolation',
    'cg': 'gate to ground', 'cgx': 'output to the gate', 'cgf': 'charge feedback, output to gate',
    'cds': 'drain to source', 'cdd': 'drain to drain', 'rzob': 'output Zobel', 'czob': 'output Zobel',
    'rtl': 'tail to ground (AC)', 'ctl': 'tail to ground (AC)', 'rg1': 'gain stage', 'rg2': 'gain stage',
    'cgb': 'gain stage DC block', 'cbf': 'gain stage feedback capacitor', 'rin': 'difference amp input',
    'rfb': 'difference amp feedback', 'rca': 'cascode gate divider, top', 'rcb': 'cascode gate divider, bottom',
    'ccg': 'cascode gate decoupling', 'cbt': 'tail to cascode gates (bootstrap)',
    'rbx': 'drain rail bootstrap', 'cbx': 'drain rail bootstrap', 'rna': 'tail rail divider',
    'rnb': 'tail rail divider', 'cn': 'tail rail decoupling', 'rfa': 'transimpedance',
    'rfg': 'global feedback to a source', 'cfg': 'global feedback lead'}
CASC_NAME = {5: 'JFE2325 (second dual)', 10: 'BC847C', 11: '2N7002'}


def eng(v, unit):
    for s, m in (('M', 1e6), ('k', 1e3), ('', 1), ('m', 1e-3), ('µ', 1e-6), ('n', 1e-9), ('p', 1e-12)):
        if abs(v) >= m * 0.999:
            t = f'{v / m:.3g}'
            return f'{t}{s}{unit}' if unit != 'Ω' else f'{t}{s}' + ('Ω' if not s else '')
    return f'{v:g}{unit}'


# ---- the netlist side ------------------------------------------------------
def netlist_parts(v):
    """{part: (frozenset of its two nodes, value)} for the design parts of
    the netlist, and {active: pins}. Capacitor ESR/ESL chains and trace
    inductors are followed back to the node they hang on."""
    net = circuit.netlist(v, sim.process_from({}), src='VPZ PZP PZN DC 0')
    lines, sub = [], False
    for line in net.splitlines():
        t = line.split()
        if not t:
            continue
        if t[0].upper().startswith('.SUBCKT'):
            sub = True
        if not sub and not t[0].startswith(('.', '*', '+')):
            lines.append(t)
        if t[0].upper().startswith('.ENDS'):
            sub = False
    ends = {t[0][1:-3].upper(): t[2] for t in lines if re.match(r'^L\w+esl$', t[0], re.I)}
    gnd_alias = {t[1]: '0' for t in lines if t[0].upper() == 'VBG'}   # RG1 to ground when CGB is absent
    parts, active = {}, {}
    for t in lines:
        n = t[0].upper()
        if NOT_DESIGN.match(n):
            continue
        if n[0] in 'RC':
            a, b = t[1], t[2]
            if b.endswith('_r') and b[:-2].upper() in ends:
                b = ends[b[:-2].upper()]
            a, b = (gnd_alias.get(x, ALIAS.get(x, x)) for x in (a, b))
            parts[n] = (frozenset((a, b)), float(t[3]))
        elif n[0] in 'XQ':
            active[n] = tuple(x for x in t[1:] if '=' not in x)[:-1]
    return parts, active


# ---- the drawing side ------------------------------------------------------
class Draw(Sheet):
    """A sheet that records each part it draws with its nodes and value."""
    def __init__(self, ax, v, rec):
        super().__init__(ax)
        self.v, self.rec = v, rec

    def val(self, key):
        return self.v['ri'] / 2 if key == 'ri/2' else self.v[key]

    def R(self, a, b, name, key, nodes, side=1):
        self.rec.append((name, frozenset(nodes), self.val(key), key))
        self.res(a, b, name, eng(self.val(key), 'Ω'), side=side)

    def C(self, a, b, name, key, nodes, side=1):
        self.rec.append((name, frozenset(nodes), self.val(key), key))
        self.cap(a, b, name, eng(self.val(key), 'F'), side=side)

    def has(self, key):
        return self.v.get(key, 0) > 0

    def npn(self, x, yc_top, ye, base_left=True, name='Q'):
        yc = (yc_top + ye) / 2
        bx = x - 0.35 if base_left else x + 0.35
        self.w((x, yc_top), (x, yc + 0.45), (bx, yc + 0.2))
        self.w((x, ye), (x, yc - 0.45))
        self.ax.annotate('', xy=(x, yc - 0.45), xytext=(bx, yc - 0.2),
                         arrowprops=dict(arrowstyle='-|>', color=INK, lw=LW, mutation_scale=11), zorder=3)
        self.ax.plot([bx, bx], [yc - 0.45, yc + 0.45], color=INK, lw=LW * 2, zorder=2)
        gx = bx - 0.8 if base_left else bx + 0.8
        self.w((bx, yc), (gx, yc))
        self.text(x + (0.25 if base_left else -0.25), yc, name, ha='left' if base_left else 'right',
                  va='center', fontsize=8.5, color=INK2)
        return gx, yc

    def nmos(self, x, yd, ys, gate_left=True, name='M'):
        yc = (yd + ys) / 2
        cx = x - 0.3 if gate_left else x + 0.3
        gx0 = x - 0.5 if gate_left else x + 0.5
        self.w((x, yd), (x, yc + 0.35), (cx, yc + 0.35))
        self.w((x, ys), (x, yc - 0.35), (cx, yc - 0.35))
        self.ax.plot([cx, cx], [yc - 0.5, yc + 0.5], color=INK, lw=LW * 2, zorder=2)
        self.ax.plot([gx0, gx0], [yc - 0.4, yc + 0.4], color=INK, lw=LW, zorder=2)
        gx = gx0 - 0.65 if gate_left else gx0 + 0.65
        self.w((gx0, yc), (gx, yc))
        self.text(x + (0.25 if gate_left else -0.25), yc, name, ha='left' if gate_left else 'right',
                  va='center', fontsize=8.5, color=INK2)
        return gx, yc

    def label(self, x, y, s, **k):
        k.setdefault('fontsize', 8); k.setdefault('color', INK2)
        self.text(x, y, s, **k)

    def par(self, y, x1, x2, rname, rkey, cname, ckey, nodes, up=True):
        """A resistor from x1 to x2 at height y, with an optional capacitor
        across it 0.9 above (or below)."""
        self.R((x1, y), (x2, y), rname, rkey, nodes, side=-1 if up else 1)
        if ckey and self.has(ckey):
            d = 0.9 if up else -0.9
            self.w((x1 + 0.4, y), (x1 + 0.4, y + d)); self.w((x2 - 0.4, y), (x2 - 0.4, y + d))
            self.dot(x1 + 0.4, y); self.dot(x2 - 0.4, y)
            self.C((x1 + 0.4, y + d), (x2 - 0.4, y + d), cname, ckey, nodes, side=1 if up else -1)


def front_end(s, topo):
    """Panel 1: drain rail, the pair (and cascodes), tail, gates and piezo."""
    v = s.v
    cas = topo in (5, 10, 11)
    h = 2.4 if cas else 0.0
    yvx, yd = 10 + h, 8 + h
    s.rail(2, yvx + 2, '+18 V')
    s.R((2, yvx + 2), (2, yvx), 'RX', 'rx', ('VCC', 'VX'), side=-1)
    s.w((2, yvx), (10, yvx)); s.dot(2, yvx); s.dot(6, yvx)
    s.label(4.3, yvx + 0.15, 'VX', fontsize=8.5)
    s.R((2, yvx), (2, yvx - 2), 'RY', 'ry', ('VX', '0'), side=-1); s.gnd(2, yvx - 2)
    if topo != 8 or v['cx'] >= 1e-9:
        s.dot(3.2, yvx); s.C((3.2, yvx), (3.2, yvx - 2), 'CX', 'cx', ('VX', '0')); s.gnd(3.2, yvx - 2)
    if topo == 8:
        s.w((10, yvx), (11.2, yvx)); s.dot(10, yvx); s.flag(11.2, yvx, 'VX')
    s.R((6, yvx), (6, yd), 'RD1', 'rd', ('VX', 'D1'), side=1)
    s.R((10, yvx), (10, yd), 'RD2', 'rd', ('VX', 'D2'), side=-1)
    s.dot(6, yd); s.dot(10, yd)
    s.w((6, yd), (7.2, yd)); s.flag(7.2, yd, 'D1')
    s.w((10, yd), (11.2, yd)); s.flag(11.2, yd, 'D2')
    if cas:
        if topo == 5:
            g3 = s.njfet(6, yd, 8, gate_left=True, name='J3'); g4 = s.njfet(10, yd, 8, gate_left=False, name='J4')
        elif topo == 10:
            g3 = s.npn(6, yd, 8, base_left=True, name='Q3'); g4 = s.npn(10, yd, 8, base_left=False, name='Q4')
        else:
            g3 = s.nmos(6, yd, 8, gate_left=True, name='M3'); g4 = s.nmos(10, yd, 8, gate_left=False, name='M4')
        s.flag(g3[0], g3[1], 'VG3', right=False); s.flag(g4[0], g4[1], 'VG3')
        s.label(8, yd - 1.0, f'cascode\n{CASC_NAME[topo]}', ha='center', va='center')
        s.dot(6, 8); s.dot(10, 8); s.label(5.85, 7.85, 'C1', ha='right', va='top'); s.label(10.15, 7.85, 'C2', va='top')
    g1 = s.njfet(6, 8, 6, gate_left=True, name='J1')
    g2 = s.njfet(10, 8, 6, gate_left=False, name='J2')
    s.label(8, 7.0, 'JFE2325\n(one dual)', ha='center', va='center')
    s.dot(6, 6); s.dot(10, 6)
    s.w((6, 6), (7.2, 6)); s.flag(7.2, 6, 'S1')
    s.w((10, 6), (11.2, 6)); s.flag(11.2, 6, 'S2')
    s.R((6, 6), (6, 4), 'RS1', 'rs', ('S1', 'T'), side=-1)
    s.R((10, 6), (10, 4), 'RS2', 'rs', ('S2', 'T'), side=1)
    s.w((6, 4), (11.2, 4)); s.dot(8, 4); s.dot(10, 4); s.label(8.15, 4.12, 'T', fontsize=8.5)
    s.flag(11.2, 4, 'T')
    tail_to = {7: 'VN', 9: '0', 4: '0'}.get(topo, 'VEE')
    s.R((8, 4), (8, 2), 'RT', 'rt', ('T', tail_to), side=1)
    if tail_to == 'VEE':
        s.rail(8, 2, '−18 V', up=False)
    elif tail_to == '0':
        s.gnd(8, 2)
    else:
        s.flagv(8, 2, 'VN')
    # gates and piezo
    gx1, gy = g1; gx2, _ = g2
    s.w((gx1, gy), (3.6, gy)); s.label(4.2, gy + 0.15, 'G1', fontsize=8.5, ha='right')
    s.w((gx2, gy), (14.4, gy)); s.label(11.4, gy + 0.15, 'G2', fontsize=8.5)
    if s.has('cg'):
        s.dot(4.4, gy); s.C((4.4, gy), (4.4, 5.2), 'CG1', 'cg', ('G1', '0')); s.gnd(4.4, 5.2)
        s.dot(12.8, gy); s.C((12.8, gy), (12.8, 5.2), 'CG2', 'cg', ('G2', '0')); s.gnd(12.8, 5.2)
    s.dot(3.6, gy); s.w((3.6, gy), (2.9, gy)); s.flag(2.9, gy, 'G1', right=False)
    s.dot(14.4, gy); s.w((14.4, gy), (14.9, gy)); s.flag(14.9, gy, 'G2')
    s.w((3.6, gy), (3.6, -0.2), (7.2, -0.2))
    s.w((14.4, gy), (14.4, -0.2), (8.8, -0.2))
    s.cap((7.2, -0.2), (8.8, -0.2), 'Piezo', '≈1 nF, floating', side=-1)
    return h


def amp_a(s):
    """Op amp A as a differential transimpedance (topologies 1, 2, 5, 8, 9-11)
    or a difference amplifier (topology 4). Returns A's output point."""
    t4 = s.v['topo'] == 4
    inm, inp, oa = s.opamp(6, 8, 'A\nOPA1692', top_minus=True)
    x0 = 0.4 if t4 else 1.6
    for (yy, d, node, cin, rin, side) in ((inp[1], 'D1', 'AP', 'CIN1', 'RIN1', -1),
                                          (inm[1], 'D2', 'AM', 'CIN2', 'RIN2', 1)):
        s.flag(x0, yy, d, right=False)
        if t4:
            q = 'Q' + cin[-1]
            s.C((x0, yy), (2.2, yy), cin, 'cin', (d, q), side=side)
            s.dot(2.2, yy); s.label(2.2, yy + 0.2 * side, q, ha='center', va='bottom' if side > 0 else 'top')
            s.R((2.2, yy), (4.0, yy), rin, 'rin', (q, node), side=side)
        else:
            s.C((x0, yy), (4.0, yy), cin, 'cin', (d, node), side=side)
        s.w((4.0, yy), (6, yy)); s.dot(4.6, yy)
        s.label(5.3, yy + 0.06, node, va='bottom', ha='center')
    rz = ('rfb', 'RFB1', 'RFB2') if t4 else ('rz', 'RZ1', 'RZ2')
    s.w((4.6, inp[1]), (4.6, 5.6)); s.dot(4.6, 5.6)
    s.R((4.6, 5.6), (4.6, 3.6), rz[1], rz[0], ('AP', '0'), side=-1); s.gnd(4.6, 3.6)
    s.w((4.6, 5.6), (5.8, 5.6)); s.C((5.8, 5.6), (5.8, 3.6), 'CC1', 'cc', ('AP', '0')); s.gnd(5.8, 3.6)
    s.w((4.6, inm[1]), (4.6, 11.0)); s.dot(4.6, 10.0); s.dot(4.6, 11.0)
    s.R((4.6, 11.0), (9.0, 11.0), rz[2], rz[0], ('AM', 'AO'), side=1)
    s.w((4.6, 10.0), (6.0, 10.0)); s.C((6.0, 10.0), (7.6, 10.0), 'CC2', 'cc', ('AM', 'AO'), side=-1)
    s.w((7.6, 10.0), (9.0, 10.0)); s.w((9.0, 11.0), (9.0, oa[1])); s.dot(9.0, 10.0)
    s.w(oa, (9.0, oa[1])); s.dot(9.0, oa[1]); s.label(9.15, oa[1] + 0.15, 'AO')
    return (9.0, oa[1])


def output(s, x, y, node):
    """RISO from the output op amp to OUT, with the Zobel if fitted."""
    s.R((x, y), (x + 2.4, y), 'RISO', 'riso', (node, 'OUT'), side=1)
    s.w((x + 2.4, y), (x + 3.0, y)); s.dot(x + 3.0, y)
    s.text(x + 3.15, y, 'OUT', fontsize=9, fontweight='bold', va='center')
    s.label(x + 3.15, y + 0.4, 'load 10 pF to 1 nF', fontsize=7.5, va='bottom')
    if s.has('rzob') and s.has('czob'):
        s.w((x + 2.7, y), (x + 2.7, y - 0.2)); s.dot(x + 2.7, y)
        s.R((x + 2.7, y - 0.2), (x + 2.7, y - 1.8), 'RZOB', 'rzob', ('OUT', 'ZB'), side=1)
        s.dot(x + 2.7, y - 1.8); s.label(x + 2.85, y - 1.8, 'ZB', va='center')
        s.C((x + 2.7, y - 1.8), (x + 2.7, y - 3.4), 'CZOB', 'czob', ('ZB', '0'), side=1); s.gnd(x + 2.7, y - 3.4)


def gain_stage(s, ao):
    """Op amp B, non-inverting on AO (topologies 2, 4): + on top from AO,
    RG2 (with CBF across it) from BO back to B-, RG1 from B- to ground
    through CGB when it is fitted."""
    inpB, inmB, ob = s.opamp(12.4, 4.0, 'B\nOPA1692', top_minus=False, size=1.0)
    s.w(ao, (ao[0], inpB[1]), inpB)
    s.w(inmB, (11.6, inmB[1]), (11.6, 2.2)); s.dot(11.6, 2.2); s.label(11.45, 2.35, 'BM', ha='right')
    s.par(2.2, 11.6, 15.4, 'RG2', 'rg2', 'CBF', 'cbf', ('BM', 'BO'), up=False)
    s.w((15.4, 2.2), (15.4, ob[1])); s.w(ob, (15.4, ob[1])); s.dot(15.4, ob[1])
    s.label(15.5, ob[1] + 0.15, 'BO')
    s.w((11.6, 2.2), (10.4, 2.2))
    if s.has('cgb'):
        s.R((10.4, 2.2), (10.4, 0.6), 'RG1', 'rg1', ('BM', 'BG'), side=-1)
        s.dot(10.4, 0.6); s.label(10.55, 0.6, 'BG', va='center')
        s.C((10.4, 0.6), (10.4, -0.9), 'CGB', 'cgb', ('BG', '0'), side=-1); s.gnd(10.4, -0.9)
    else:
        s.R((10.4, 2.2), (10.4, 0.6), 'RG1', 'rg1', ('BM', '0'), side=-1); s.gnd(10.4, 0.6)
    return (15.4, ob[1])


def panel_amps(s, topo):
    v = s.v
    if topo == 7:
        return panel_t7(s)
    ao = amp_a(s)
    if topo in (1, 5, 9, 10, 11):
        s.w(ao, (13.2, ao[1])); s.dot(10.4, ao[1])
        output(s, 13.2, ao[1], 'AO')
        rfk = 'rfo' if topo == 9 else 'rf'
        if s.has(rfk):
            s.w((10.4, ao[1]), (10.4, 12.4))
            s.par(12.4, 10.4, 14.2, 'RF2', rfk, 'CFF2', 'cff', ('AO', 'S2'), up=False)
            s.flag(14.2, 12.4, 'S2')
        # inverter B
        s.w((9.0, ao[1]), (9.0, 3.2)); s.dot(9.0, 3.2)
        s.R((9.0, 3.2), (11.4, 3.2), 'RI1', 'ri', ('AO', 'BM'), side=-1)
        inmB, inpB, ob = s.opamp(12.4, 2.75, 'B\nOPA1692', top_minus=True, size=1.0)
        s.w((11.4, 3.2), inmB); s.dot(11.8, 3.2); s.label(11.75, 3.35, 'BM', ha='right')
        s.w((11.8, 3.2), (11.8, 5.4)); s.dot(11.8, 5.4)
        s.par(5.4, 11.8, 15.4, 'RI2', 'ri', 'CB', 'cb', ('BM', 'BO'), up=False)
        s.w((15.4, 5.4), (15.4, ob[1])); s.w(ob, (15.4, ob[1])); s.dot(15.4, ob[1])
        s.label(15.5, ob[1] + 0.15, 'BO')
        s.w((12.4, inpB[1]), (11.0, inpB[1]), (11.0, 1.8))
        s.label(11.15, inpB[1] - 0.05, 'BP', va='top')
        s.R((11.0, 1.8), (11.0, 0.4), 'RBP', 'ri/2', ('BP', '0'), side=-1); s.gnd(11.0, 0.4)
        if s.has(rfk):
            s.w((15.4, ob[1]), (15.4, 1.2))
            s.par(1.2, 15.4, 18.6, 'RF1', rfk, 'CFF1', 'cff', ('BO', 'S1'), up=False)
            s.flag(18.6, 1.2, 'S1')
        else:
            s.w((15.4, ob[1]), (16.4, ob[1])); s.flag(16.4, ob[1], 'BO')
        return 'A takes the drain difference, B inverts A for the other side'
    # topologies 2, 4, 8: RF2 from AO to S2 and RF1 from S1 to ground (2, 8)
    if topo in (2, 8):
        s.w(ao, (10.4, ao[1]), (10.4, 12.4)); s.dot(10.4, ao[1])
        s.par(12.4, 10.4, 14.2, 'RF2', 'rf', 'CFF2', 'cff', ('AO', 'S2'), up=False)
        s.flag(14.2, 12.4, 'S2')
        s.flag(15.2, 10.6, 'S1', right=False)
        s.R((15.2, 10.6), (17.4, 10.6), 'RF1', 'rf', ('S1', '0'), side=1); s.gnd(17.4, 10.6)
    if topo in (2, 4):
        bo = gain_stage(s, ao)
        s.w(bo, (16.0, bo[1]))
        output(s, 16.0, bo[1], 'BO')
        return 'A takes the drain difference; B is a gain stage on A' if topo == 2 else \
            'A is a difference amplifier on the drains; B is a gain stage on A'
    # topology 8: B follows the tail and drives the drain rail
    s.w(ao, (13.2, ao[1])); s.dot(10.4, ao[1])
    output(s, 13.2, ao[1], 'AO')
    inpB, inmB, ob = s.opamp(11.4, 3.25, 'B\nOPA1692', top_minus=False, size=1.0)
    s.flag(9.6, inpB[1], 'T', right=False); s.w((9.6, inpB[1]), inpB)
    s.w(ob, (14.6, ob[1])); s.dot(14.0, ob[1]); s.label(14.1, ob[1] + 0.15, 'BO')
    s.w((14.0, ob[1]), (14.0, 1.4), (10.8, 1.4), (10.8, inmB[1]), (11.4, inmB[1]))
    s.R((14.6, ob[1]), (16.6, ob[1]), 'RBX', 'rbx', ('BO', 'BXC'), side=1)
    s.label(16.6, ob[1] - 0.2, 'BXC', ha='center', va='top')
    s.C((16.6, ob[1]), (18.4, ob[1]), 'CBX', 'cbx', ('BXC', 'VX'), side=1)
    s.flag(18.4, ob[1], 'VX')
    return 'A takes the drain difference; B follows the tail and drives the drain rail'


def panel_t7(s):
    """Topology 7: each drain at an op amp's virtual ground."""
    inm, inp, oa = s.opamp(6, 8, 'A\nOPA1692', top_minus=True)
    s.flag(2.4, inm[1], 'D1', right=False); s.w((2.4, inm[1]), inm); s.dot(4.6, inm[1])
    s.w((6, inp[1]), (5.2, inp[1]), (5.2, 6.6)); s.gnd(5.2, 6.6)
    s.w((4.6, inm[1]), (4.6, 11.0)); s.dot(4.6, 10.0); s.dot(4.6, 11.0)
    s.R((4.6, 11.0), (9.0, 11.0), 'RFA1', 'rfa', ('D1', 'AO'), side=1)
    s.w((4.6, 10.0), (6.0, 10.0)); s.C((6.0, 10.0), (7.6, 10.0), 'CC1', 'cc', ('D1', 'AO'), side=-1)
    s.w((7.6, 10.0), (9.0, 10.0)); s.w((9.0, 11.0), (9.0, oa[1])); s.dot(9.0, 10.0)
    s.w(oa, (9.0, oa[1])); s.dot(9.0, oa[1]); s.label(9.15, oa[1] + 0.15, 'AO')
    s.w((9.0, oa[1]), (9.0, 3.2)); s.dot(9.0, 3.2)
    s.R((9.0, 3.2), (11.4, 3.2), 'RFA2', 'rfa', ('AO', 'D2'), side=-1)
    inmB, inpB, ob = s.opamp(12.4, 2.75, 'B\nOPA1692', top_minus=True, size=1.0)
    s.w((11.4, 3.2), inmB); s.dot(11.8, 3.2); s.label(11.75, 3.35, 'D2', ha='right')
    s.flag(10.4, 4.4, 'D2', right=False); s.w((10.4, 4.4), (11.8, 4.4)); s.dot(11.8, 4.4)
    s.w((11.8, 3.2), (11.8, 5.4)); s.dot(11.8, 5.4)
    s.par(5.4, 11.8, 15.4, 'RFB', 'rfb', None, None, ('D2', 'BO'), up=False)
    s.w((11.8, 5.4), (11.8, 6.4)); s.C((11.8, 6.4), (15.4, 6.4), 'CC2', 'cc', ('D2', 'BO'), side=1)
    s.w((15.4, 6.4), (15.4, ob[1])); s.w(ob, (15.4, ob[1])); s.dot(15.4, ob[1]); s.dot(15.4, 5.4)
    s.label(15.5, ob[1] + 0.15, 'BO')
    s.w((12.4, inpB[1]), (11.0, inpB[1]), (11.0, 1.4)); s.gnd(11.0, 1.4)
    s.w((15.4, ob[1]), (16.0, ob[1]))
    output(s, 16.0, ob[1], 'BO')
    return 'Each drain sits at an op amp\'s virtual ground; B outputs the drain-current difference'


def branches(s, topo):
    """Panel 3: bias networks and added branches, each between flags."""
    v = s.v
    items = []   # (title, [(kind, name, key, (a, b))])
    if topo in (5, 10, 11):
        items.append(('cascode gates', [('R', 'RCA', 'rca', ('VX', 'VG3'))]))
        items.append(('', [('R', 'RCB', 'rcb', ('VG3', '0'))]))
        items.append(('', [('C', 'CCG', 'ccg', ('VG3', '0'))]))
        if s.has('cbt'):
            items.append(('bootstrap', [('C', 'CBT', 'cbt', ('T', 'VG3'))]))
    if topo == 7:
        items.append(('tail rail VN', [('R', 'RNA', 'rna', ('VN', 'VEE'))]))
        items.append(('', [('R', 'RNB', 'rnb', ('VN', '0'))]))
        items.append(('', [('C', 'CN', 'cn', ('VN', '0'))]))
        if s.has('rfg'):
            for j, o in (('1', 'AO'), ('2', 'BO')):
                items.append(('global feedback' if j == '1' else '', [('R', 'RFG' + j, 'rfg', (o, 'S' + j))]))
                if s.has('cfg'):
                    items.append(('', [('C', 'CFG' + j, 'cfg', (o, 'S' + j))]))
    if topo == 4 and s.has('rte'):
        items.append(('tail', [('R', 'RTE', 'rte', ('T', 'VEE'))]))
    if s.has('rtl') and s.has('ctl') and topo in (1, 4, 5, 9, 10, 11):
        items.append(('tail AC path', [('R', 'RTL', 'rtl', ('T', 'TL')), ('C', 'CTL', 'ctl', ('TL', '0'))]))
    if topo == 9:
        items.append(('charge feedback', [('C', 'CGF1', 'cgf', ('AO', 'G1'))]))
        items.append(('', [('C', 'CGF2', 'cgf', ('BO', 'G2'))]))
    if s.has('cgx') and topo in (1, 2, 5, 8, 10, 11):
        items.append(('output to gate', [('C', 'CGX1', 'cgx', ('AO', 'G1'))]))
        if topo not in (2, 8):
            items.append(('', [('C', 'CGX2', 'cgx', ('BO', 'G2'))]))
    if s.has('cds') and topo != 7:
        items.append(('drain to source', [('C', 'CDS1', 'cds', ('D1', 'S1'))]))
        items.append(('', [('C', 'CDS2', 'cds', ('D2', 'S2'))]))
    if s.has('cdd') and topo != 7:
        items.append(('drain to drain', [('C', 'CDD', 'cdd', ('D1', 'D2'))]))
    x = 1.0
    for title, chain in items:
        top = chain[0][3][0]
        y = 4.2
        s.flagv(x, y, top, down=False)
        if title:
            s.label(x - 0.4, 6.1, title, fontsize=8.5, color=INK, fontweight='bold')
        for kind, name, key, (a, b) in chain:
            y2 = y - 1.8
            (s.R if kind == 'R' else s.C)((x, y), (x, y2), name, key, (a, b), side=1)
            if b not in ('0', 'VEE') and (kind, name) != chain[-1][:2]:
                s.dot(x, y2); s.label(x - 0.15, y2, b, ha='right', va='center')
            y = y2
        end = chain[-1][3][1]
        if end == '0':
            s.gnd(x, y)
        elif end == 'VEE':
            s.rail(x, y, '−18 V', up=False)
        else:
            s.flagv(x, y, end)
        x += 2.9
    return items, x


def _flagv(self, x, y, name, down=True):
    """A flag at the end of a vertical wire, below it (down) or above it."""
    d = -1 if down else 1
    poly = [(x, y), (x + 0.22, y + d * 0.2), (x + 0.22, y + d * 0.85), (x - 0.22, y + d * 0.85),
            (x - 0.22, y + d * 0.2), (x, y)]
    xs, ys = zip(*poly)
    self.ax.plot(xs, ys, color=NET, lw=1.2, zorder=3)
    self.text(x, y + d * 1.0, name, ha='center', va='top' if down else 'bottom', fontsize=8.5, color=NET,
              fontweight='bold')


Sheet.flagv = _flagv


def draw(name, design, outdir):
    v = circuit.normalize(design)
    topo = v['topo']
    if topo not in TOPOS:
        raise SystemExit(f'topology {topo} is not drawn (not evaluable)')
    rec = []
    fig = plt.figure(figsize=(17, 13.5), dpi=130)
    gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 0.42], width_ratios=[1, 1.12])
    a1, a2, a3 = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1]), fig.add_subplot(gs[1, :])
    for ax in (a1, a2, a3):
        ax.set_aspect('equal'); ax.axis('off')
    s1 = Draw(a1, v, rec)
    h = front_end(s1, topo)
    s1.text(1.0, 13.3 + h, f'Design {name}: front end', fontsize=12, fontweight='bold')
    s1.label(1.0, -1.5, 'No gate resistor: each gate settles where the JFET\'s own leakage balances it.')
    a1.set_xlim(0.0, 15.6); a1.set_ylim(-1.9, 13.8 + h)
    s2 = Draw(a2, v, rec)
    title = panel_amps(s2, topo)
    s2.text(0.8, 13.3, 'Op amps: ' + title, fontsize=12, fontweight='bold')
    s2.label(0.8, -1.9, 'Both op amps are one OPA1692 on ±18 V; each rail has 10 µF + 100 nF decoupling.')
    a2.set_xlim(0.0, 20.4); a2.set_ylim(-2.3, 13.8)
    s3 = Draw(a3, v, rec)
    items, xend = branches(s3, topo)
    s3.text(0.4, 7.1, 'Bias networks and added branches (between flags)' if items else
            'No added branches in this design', fontsize=12, fontweight='bold')
    a3.set_xlim(0.0, max(xend, 20.0) + 0.5); a3.set_ylim(-0.8, 7.7)
    fig.text(0.5, 0.012, f'Topology {topo}: {circuit.TOPO_NAMES[topo]}. Blue flags with the same name are the '
             'same node. Only the parts this design fits are drawn. Resistors in ohms. Checked part by part '
             'against the simulated netlist (scripts/draw_design.py).', ha='center', fontsize=8.5, color=INK2)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    errs = check(v, rec)
    if errs:
        plt.close(fig)
        raise SystemExit('SCHEMATIC CHECK FAILED:\n  ' + '\n  '.join(errs))
    os.makedirs(outdir, exist_ok=True)
    png = os.path.join(outdir, 'schematic.png')
    fig.savefig(png, facecolor='white')
    plt.close(fig)
    write_md(name, v, rec, outdir)
    return png


def check(v, rec):
    got, active = netlist_parts(v)
    errs, seen = [], set()
    for name, nodes, val, key in rec:
        if name in seen:
            continue
        seen.add(name)
        if name not in got:
            errs.append(f'{name}: drawn but not in the netlist')
            continue
        gn, gv = got[name]
        if gn != nodes:
            errs.append(f'{name}: drawn {sorted(nodes)}, netlist {sorted(gn)}')
        if abs(gv - val) > 1e-6 * abs(val):
            errs.append(f'{name}: drawn {val:g}, netlist {gv:g}')
    for name in got:
        if name not in seen:
            errs.append(f'{name}: in the netlist but not drawn')
    topo = v['topo']
    want = {'XJ1': ('G1', 'S1'), 'XJ2': ('G2', 'S2'), 'XUA': (), 'XUB': ()}
    for k, pins in want.items():
        if k not in active or tuple(active[k][:len(pins)]) != pins:
            errs.append(f'{k}: pins {active.get(k)} differ from the drawing')
    exp_d = ('C1', 'C2') if topo in (5, 10, 11) else ('D1', 'D2')
    if active.get('XJ1', ())[2:3] != exp_d[:1] or active.get('XJ2', ())[2:3] != exp_d[1:]:
        errs.append('JFET drains differ from the drawing')
    amp_pins = {7: (('0', 'D1'), ('0', 'D2')), 8: (('AP', 'AM'), ('T', 'BO')),
                2: (('AP', 'AM'), ('AO', 'BM')), 4: (('AP', 'AM'), ('AO', 'BM'))}.get(topo, (('AP', 'AM'), ('BP', 'BM')))
    for k, pins in zip(('XUA', 'XUB'), amp_pins):
        if active.get(k, ())[:2] != pins:
            errs.append(f'{k}: inputs {active.get(k)} differ from the drawing {pins}')
    if topo in (5, 10, 11):
        c = {5: ('XJ3', 'XJ4'), 10: ('Q3', 'Q4'), 11: ('XM3', 'XM4')}[topo]
        for k, d, e in ((c[0], 'D1', 'C1'), (c[1], 'D2', 'C2')):
            pins = active.get(k, ())
            if not pins or set(pins[:3]) != {'VG3', d, e}:
                errs.append(f'{k}: pins {pins} differ from the drawing')
    return errs


def write_md(name, v, rec, outdir):
    rows, seen = [], set()
    for n, nodes, val, key in rec:
        if n in seen:
            continue
        seen.add(n)
        rows.append(f'| {n} | {eng(val, "F" if n[0] == "C" else "Ω")} | {" - ".join(sorted(nodes))} | '
                    f'{WHAT.get(key, key)} |')
    kept = circuit.present_optional(v)
    out = [f'# Schematic: design {name}', '',
           f'Topology {v["topo"]}: {circuit.TOPO_NAMES[v["topo"]]}.', '',
           '![schematic](schematic.png)', '',
           'Checked against the simulated netlist by scripts/draw_design.py: every part below is in',
           'sims/circuit.netlist() for this design between the nodes shown, with this value, and the',
           'netlist has no design part that is not drawn. Optional branches the search took to "absent"',
           'are not drawn.', '',
           'Optional branches kept: ' + (', '.join(f'{k.upper()} {eng(x, "F" if k[0] == "c" else "Ω")}'
                                                  for k, x in kept.items()) or 'none') + '.', '',
           '| Part | Value | Between | What it does |', '|---|---|---|---|'] + rows
    out += ['| XJ1, XJ2 | JFE2325 (one dual) | gate, source, drain as drawn | input pair, no gate resistor |',
            '| XUA, XUB | OPA1692 (one dual) | as drawn | |']
    if v['topo'] in CASC_NAME:
        out.append(f'| cascodes | {CASC_NAME[v["topo"]]} | VG3, C, D as drawn | cascode on each JFET |')
    open(os.path.join(outdir, 'SCHEMATIC.md'), 'w').write('\n'.join(out) + '\n')


if __name__ == '__main__':
    a = sys.argv[1:]
    out = a[a.index('--out') + 1] if '--out' in a else os.path.join(ROOT, 'results', a[0])
    print(draw(a[0], json.loads(a[1]), out))
