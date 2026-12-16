#!/usr/bin/env python3
"""Draw a design's schematic as a PNG, in two panels joined by named nets.

    python3 scripts/draw_schematic.py <name> '<design json>' [--out path.png]

The topology is the one sims/circuit.netlist() simulates; run
scripts/schematic.py on the same design first, which checks every part,
its nodes and its value against that netlist. Flags with the same name
(D1, D2, S1, S2) are the same node. Parts with value 0 (CG, CB) are drawn
as "not fitted".
"""
import json, os, sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'sims'))
import circuit  # noqa: E402

INK, INK2, NET = '#191919', '#666666', '#2370cd'
LW = 1.4


def eng(v, unit):
    if v == 0:
        return 'not fitted'
    for s, m in (('M', 1e6), ('k', 1e3), ('', 1), ('m', 1e-3), ('µ', 1e-6), ('n', 1e-9), ('p', 1e-12)):
        if abs(v) >= m * 0.999:
            x = v / m
            t = f'{x:.3g}'
            return f'{t}{s}{unit}' if unit != 'Ω' else f'{t}{s}' + ('Ω' if not s else '')
    return f'{v:g}{unit}'


class Sheet:
    def __init__(self, ax):
        self.ax = ax

    def w(self, *pts):
        xs, ys = zip(*pts)
        self.ax.plot(xs, ys, color=INK, lw=LW, solid_capstyle='round', zorder=2)

    def dot(self, x, y):
        self.ax.plot([x], [y], 'o', color=INK, ms=4.5, zorder=3)

    def text(self, x, y, s, **k):
        k.setdefault('fontsize', 9)
        k.setdefault('color', INK)
        self.ax.text(x, y, s, zorder=4, **k)

    def res(self, a, b, name, val, side=1):
        (x1, y1), (x2, y2) = a, b
        vert = x1 == x2
        L = abs(y2 - y1) if vert else abs(x2 - x1)
        body = 0.9
        m = (L - body) / 2
        sgn = 1 if (y2 > y1 if vert else x2 > x1) else -1
        n, amp = 6, 0.16
        pts = []
        for i in range(n + 1):
            t = m + body * i / n
            off = 0 if i in (0, n) else (amp if i % 2 else -amp)
            pts.append((x1 + off, y1 + sgn * t) if vert else (x1 + sgn * t, y1 + off))
        if vert:
            self.w((x1, y1), (x1, y1 + sgn * m)); self.w(*pts); self.w((x1, y2 - sgn * m), (x2, y2))
            self.text(x1 + 0.3 * side, (y1 + y2) / 2, f'{name}\n{val}', va='center',
                      ha='left' if side > 0 else 'right', fontsize=8.5)
        else:
            self.w((x1, y1), (x1 + sgn * m, y1)); self.w(*pts); self.w((x2 - sgn * m, y2), (x2, y2))
            self.text((x1 + x2) / 2, y1 + 0.3 * side, f'{name} {val}', ha='center',
                      va='bottom' if side > 0 else 'top', fontsize=8.5)

    def cap(self, a, b, name, val, side=1, absent=False):
        (x1, y1), (x2, y2) = a, b
        vert = x1 == x2
        g, p = 0.12, 0.32
        ls = (0, (3, 2)) if absent else '-'
        col = INK2 if absent else INK
        if vert:
            ym = (y1 + y2) / 2
            s = 1 if y2 > y1 else -1
            self.w((x1, y1), (x1, ym - s * g)); self.w((x1, ym + s * g), (x2, y2))
            for yy in (ym - g, ym + g):
                self.ax.plot([x1 - p, x1 + p], [yy, yy], color=col, lw=LW * 1.4, ls=ls, zorder=2)
            self.text(x1 + 0.45 * side, ym, f'{name}\n{val}', va='center', ha='left' if side > 0 else 'right',
                      fontsize=8.5, color=col)
        else:
            xm = (x1 + x2) / 2
            s = 1 if x2 > x1 else -1
            self.w((x1, y1), (xm - s * g, y1)); self.w((xm + s * g, y1), (x2, y2))
            for xx in (xm - g, xm + g):
                self.ax.plot([xx, xx], [y1 - p, y1 + p], color=col, lw=LW * 1.4, ls=ls, zorder=2)
            self.text(xm, y1 + 0.45 * side, f'{name} {val}', ha='center', va='bottom' if side > 0 else 'top',
                      fontsize=8.5, color=col)

    def gnd(self, x, y):
        self.w((x, y), (x, y - 0.2))
        for i, h in enumerate((0.3, 0.19, 0.08)):
            yy = y - 0.2 - i * 0.1
            self.ax.plot([x - h, x + h], [yy, yy], color=INK, lw=LW, zorder=2)

    def rail(self, x, y, label, up=True):
        self.ax.plot([x - 0.3, x + 0.3], [y, y], color=INK, lw=LW * 1.5)
        self.text(x, y + (0.15 if up else -0.15), label, ha='center', va='bottom' if up else 'top',
                  fontsize=9, fontweight='bold')

    def flag(self, x, y, name, right=True):
        d = 0.5 if right else -0.5
        poly = [(x, y), (x + d * 0.3, y + 0.2), (x + d * 1.6, y + 0.2), (x + d * 1.6, y - 0.2),
                (x + d * 0.3, y - 0.2), (x, y)]
        xs, ys = zip(*poly)
        self.ax.plot(xs, ys, color=NET, lw=1.2, zorder=3)
        self.text(x + d * 0.95, y, name, ha='center', va='center', fontsize=8.5, color=NET, fontweight='bold')

    def njfet(self, x, yd, ys, gate_left=True, name='J'):
        """Drain at (x, yd) above, source at (x, ys) below; gate lead returned."""
        yc = (yd + ys) / 2
        bx = x - 0.35 if gate_left else x + 0.35
        self.w((x, yd), (x, yc + 0.3), (bx, yc + 0.3))
        self.w((x, ys), (x, yc - 0.3), (bx, yc - 0.3))
        self.ax.plot([bx, bx], [yc - 0.5, yc + 0.5], color=INK, lw=LW * 2, zorder=2)
        gx = bx - 0.8 if gate_left else bx + 0.8
        self.w((bx, yc), (gx, yc))
        # arrow into the channel (n-channel)
        ah = 0.14 if gate_left else -0.14
        self.ax.annotate('', xy=(bx, yc), xytext=(bx - 3 * ah, yc),
                         arrowprops=dict(arrowstyle='-|>', color=INK, lw=LW, mutation_scale=11), zorder=3)
        self.text(x + (0.25 if gate_left else -0.25), yc, name, ha='left' if gate_left else 'right',
                  va='center', fontsize=8.5, color=INK2)
        return gx, yc

    def opamp(self, x, y, name, top_minus=True, size=1.2):
        """Triangle with inputs on the left at y +- 0.45, output at the right tip."""
        L = size * 1.4
        tri = [(x, y + size), (x, y - size), (x + L, y), (x, y + size)]
        xs, ys = zip(*tri)
        self.ax.plot(xs, ys, color=INK, lw=LW, zorder=2)
        self.text(x + 0.15, y + 0.45, '−' if top_minus else '+', va='center', fontsize=11)
        self.text(x + 0.15, y - 0.45, '+' if top_minus else '−', va='center', fontsize=11)
        self.text(x + L * 0.42, y, name, va='center', ha='center', fontsize=8, color=INK2)
        return (x, y + 0.45), (x, y - 0.45), (x + L, y)


def draw(name, design, out):
    v = dict(circuit.DEFAULT); v.update(design)
    R = lambda k: eng(v[k], 'Ω')
    C = lambda k: eng(v[k], 'F')
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(16, 8.2), dpi=140, gridspec_kw={'width_ratios': [1, 1.12]})
    for ax in (a1, a2):
        ax.set_aspect('equal'); ax.axis('off')
    # ---------------- panel 1: input pair -------------------------------
    s = Sheet(a1)
    s.rail(2, 12, '+18 V')
    s.res((2, 12), (2, 10), 'RX', R('rx'), side=-1)
    s.w((2, 10), (10, 10)); s.dot(2, 10); s.dot(3.2, 10); s.dot(6, 10)
    s.text(4.3, 10.15, 'VX', fontsize=8.5, color=INK2)
    s.res((2, 10), (2, 8), 'RY', R('ry'), side=-1); s.gnd(2, 8)
    s.cap((3.2, 10), (3.2, 8), 'CX', C('cx')); s.gnd(3.2, 8)
    s.res((6, 10), (6, 8), 'RD1', R('rd'), side=1)
    s.w((10, 10), (10, 10)); s.res((10, 10), (10, 8), 'RD2', R('rd'), side=-1)
    s.dot(6, 8); s.dot(10, 8)
    s.w((6, 8), (7.2, 8)); s.flag(7.2, 8, 'D1')
    s.w((10, 8), (11.2, 8)); s.flag(11.2, 8, 'D2')
    g1 = s.njfet(6, 8, 6, gate_left=True, name='J1')
    g2 = s.njfet(10, 8, 6, gate_left=False, name='J2')
    s.text(8, 7.0, 'JFE2325\n(one dual)', ha='center', va='center', fontsize=8, color=INK2)
    # sources, tail
    s.dot(6, 6); s.dot(10, 6)
    s.w((6, 6), (7.2, 6)); s.flag(7.2, 6, 'S1')
    s.w((10, 6), (11.2, 6)); s.flag(11.2, 6, 'S2')
    s.res((6, 6), (6, 4), 'RS1', R('rs'), side=-1)
    s.res((10, 6), (10, 4), 'RS2', R('rs'), side=1)
    s.w((6, 4), (10, 4)); s.dot(8, 4); s.text(8.15, 4.12, 'T', fontsize=8.5, color=INK2)
    s.res((8, 4), (8, 2), 'RT', R('rt'), side=1)
    s.rail(8, 2, '−18 V', up=False)
    # gates, piezo
    gx1, gy = g1; gx2, _ = g2
    s.w((gx1, gy), (3.6, gy)); s.dot(4.4, gy); s.text(4.2, gy + 0.15, 'G1', fontsize=8.5, color=INK2, ha='right')
    s.cap((4.4, gy), (4.4, 5.2), 'CG1', C('cg'), side=1, absent=v['cg'] == 0); s.gnd(4.4, 5.2)
    s.w((gx2, gy), (14.4, gy)); s.dot(12.8, gy); s.text(11.4, gy + 0.15, 'G2', fontsize=8.5, color=INK2)
    s.cap((12.8, gy), (12.8, 5.2), 'CG2', C('cg'), side=1, absent=v['cg'] == 0); s.gnd(12.8, 5.2)
    s.w((3.6, gy), (3.6, 0.6), (7.2, 0.6))
    s.w((14.4, gy), (14.4, 0.6), (8.8, 0.6))
    s.cap((7.2, 0.6), (8.8, 0.6), 'Piezo', '≈1 nF, floating', side=-1)
    s.text(1.0, 13.3, f'Design {name}: input pair', fontsize=12, fontweight='bold')
    s.text(1.0, -0.9, 'No gate resistor: each gate settles where the JFET\'s own leakage balances it.',
           fontsize=8, color=INK2)
    a1.set_xlim(0.5, 15.2); a1.set_ylim(-1.3, 13.8)
    # ---------------- panel 2: op amps --------------------------------------
    s = Sheet(a2)
    # op amp A: + at bottom (AP), - at top (AM)
    inm, inp, oa = s.opamp(6, 8, 'A\nOPA1692', top_minus=True)
    # AP side
    s.flag(1.6, inp[1], 'D1', right=False)
    s.cap((1.6, inp[1]), (4.0, inp[1]), 'CIN1', C('cin'), side=-1)
    s.w((4.0, inp[1]), inp); s.dot(4.6, inp[1])
    s.w((4.6, inp[1]), (4.6, 5.6)); s.dot(4.6, 5.6)
    s.res((4.6, 5.6), (4.6, 3.6), 'RZ1', R('rz'), side=-1); s.gnd(4.6, 3.6)
    s.w((4.6, 5.6), (5.8, 5.6)); s.cap((5.8, 5.6), (5.8, 3.6), 'CC1', C('cc')); s.gnd(5.8, 3.6)
    s.text(3.9, inp[1] - 0.25, 'AP', fontsize=8, color=INK2, va='top', ha='right')
    # AM side and feedback
    s.flag(1.6, inm[1], 'D2', right=False)
    s.cap((1.6, inm[1]), (4.0, inm[1]), 'CIN2', C('cin'), side=1)
    s.w((4.0, inm[1]), inm); s.dot(4.6, inm[1])
    s.text(3.9, inm[1] - 0.25, 'AM', fontsize=8, color=INK2, va='top', ha='right')
    s.w((4.6, inm[1]), (4.6, 11.0)); s.dot(4.6, 10.0); s.dot(4.6, 11.0)
    s.res((4.6, 11.0), (9.0, 11.0), 'RZ2', R('rz'), side=1)
    s.w((4.6, 10.0), (6.0, 10.0)); s.cap((6.0, 10.0), (7.6, 10.0), 'CC2', C('cc'), side=-1)
    s.w((7.6, 10.0), (9.0, 10.0))
    s.w((9.0, 11.0), (9.0, oa[1])); s.dot(9.0, 10.0)
    s.w(oa, (13.2, oa[1])); s.dot(9.0, oa[1]); s.dot(10.4, oa[1])
    s.text(9.15, oa[1] + 0.15, 'AO', fontsize=8, color=INK2)
    # output
    s.res((13.2, oa[1]), (15.6, oa[1]), 'RISO', R('riso'), side=1)
    s.w((15.6, oa[1]), (16.2, oa[1])); s.dot(16.2, oa[1])
    s.text(16.35, oa[1], 'OUT', fontsize=9, fontweight='bold', va='center')
    s.text(16.35, oa[1] - 0.5, 'load\n10 pF to 1 nF', fontsize=7.5, color=INK2, va='top')
    # RF2 from AO to S2
    s.w((10.4, oa[1]), (10.4, 12.2)); s.res((10.4, 12.2), (14.0, 12.2), 'RF2', R('rf'), side=1)
    s.flag(14.0, 12.2, 'S2')
    # inverter B
    s.w((9.0, oa[1]), (9.0, 3.2)); s.dot(9.0, 3.2)
    s.res((9.0, 3.2), (11.4, 3.2), 'RI1', R('ri'), side=-1)
    inmB, inpB, ob = s.opamp(12.4, 2.75, 'B\nOPA1692', top_minus=True, size=1.0)
    s.w((11.4, 3.2), inmB); s.dot(11.8, 3.2)
    s.text(11.75, 3.35, 'BM', fontsize=8, color=INK2, ha='right')
    s.w((11.8, 3.2), (11.8, 5.4)); s.dot(11.8, 4.5); s.dot(11.8, 5.4)
    s.res((11.8, 5.4), (15.4, 5.4), 'RI2', R('ri'), side=1)
    s.w((11.8, 4.5), (12.9, 4.5)); s.cap((12.9, 4.5), (14.3, 4.5), 'CB', C('cb'), side=-1, absent=v['cb'] == 0)
    s.w((14.3, 4.5), (15.4, 4.5))
    s.w((15.4, 5.4), (15.4, ob[1])); s.dot(15.4, 4.5)
    s.w(ob, (15.4, ob[1])); s.dot(15.4, ob[1]); s.text(15.5, ob[1] + 0.15, 'BO', fontsize=8, color=INK2)
    s.w((12.4, inpB[1]), (11.0, inpB[1]), (11.0, 1.8))
    s.res((11.0, 1.8), (11.0, 0.4), 'RBP', eng(v['ri'] / 2, 'Ω'), side=-1); s.gnd(11.0, 0.4)
    s.w((15.4, ob[1]), (15.4, 1.2)); s.res((15.4, 1.2), (17.8, 1.2), 'RF1', R('rf'), side=-1)
    s.flag(17.8, 1.2, 'S1')
    s.text(0.8, 13.3, 'Op amps: A takes the drain difference, B inverts A for the other source',
           fontsize=12, fontweight='bold')
    s.text(0.8, -0.9, 'Both op amps are one OPA1692 on ±18 V; each rail has 10 µF + 100 nF decoupling.',
           fontsize=8, color=INK2)
    a2.set_xlim(0.3, 19.6); a2.set_ylim(-1.3, 13.8)
    fig.text(0.5, 0.015, 'Blue flags with the same name are the same node. Dashed capacitors are not fitted in '
             'this design. Resistors in ohms. Checked part by part against the simulated netlist '
             '(scripts/schematic.py).', ha='center', fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out, facecolor='white')
    plt.close(fig)
    return out


if __name__ == '__main__':
    a = sys.argv[1:]
    out = a[a.index('--out') + 1] if '--out' in a else os.path.join(ROOT, 'results', a[0], 'schematic.png')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    print(draw(a[0], json.loads(a[1]), out))
