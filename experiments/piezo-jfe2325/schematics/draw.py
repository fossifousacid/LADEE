import sys, schemdraw, schemdraw.elements as elm
FMT = sys.argv[1] if len(sys.argv) > 1 else 'svg'
schemdraw.use('svg' if FMT == 'svg' else 'matplotlib')
ACC = '#b4531a'


class S:
    def __init__(s):
        s.d = schemdraw.Drawing(show=False)
        s.d.config(fontsize=10.5, lw=1.2, unit=2.5)

    def a(s, e): return s.d.add(e)
    def w(s, *p):
        for p0, p1 in zip(p, p[1:]): s.a(elm.Line().at(p0).to(p1))
    def dot(s, p): s.a(elm.Dot(radius=0.08).at(p))
    def r(s, p0, p1, lab, loc=None): s.a(elm.Resistor().at(p0).to(p1).label(lab, loc=loc or 'top', fontsize=9.5))
    def c(s, p0, p1, lab, loc=None): s.a(elm.Capacitor().at(p0).to(p1).label(lab, loc=loc or 'top', fontsize=9.5))
    def gnd(s, p): s.a(elm.Ground().at(p))
    def net(s, p, name, loc='right'): s.a(elm.Dot(open=True, radius=0.1).at(p).label(name, loc=loc, fontsize=9.5))
    def piezo(s, p0, p1, loc='left'):
        s.a(elm.Capacitor().at(p0).to(p1).color(ACC).label('piezo\n1 nF', loc=loc, fontsize=10, color=ACC))
    def jfet(s, g, lab, right=False, flip=False):
        e = elm.JFetN().right()
        if not right: e = e.reverse()
        if flip: e = e.flip()
        j = s.a(e.anchor('gate').at(g).label(lab, loc='left' if right else 'right', fontsize=10))
        return {k: (v.x, v.y) for k, v in j.absanchors.items()}
    def opamp(s, anchor, p, lab, plus_top=False):
        e = elm.Opamp(leads=True).right()
        if plus_top: e = e.flip()
        o = s.a(e.anchor(anchor).at(p).label(lab, loc='center', fontsize=9.5))
        return {k: (v.x, v.y) for k, v in o.absanchors.items()}

    def diffamp(s, x, y, inN, inP, rin, rfb, out, lab):
        """Difference amp: OUT = rfb/rin * (inP - inN); x, y = its IN- pin."""
        o = s.opamp('in1', (x, y), lab)
        s.net((x - 5, y), inN, 'left'); s.r((x - 5, y), (x - 0.8, y), rin); s.dot((x - 0.8, y)); s.w((x - 0.8, y), o['in1'])
        s.w((x - 0.8, y), (x - 0.8, y + 1.4)); s.r((x - 0.8, y + 1.4), (x + 4, y + 1.4), rfb)
        s.w((x + 4, y + 1.4), (x + 4, o['out'][1])); s.dot((x + 4, o['out'][1])); s.w(o['out'], (x + 4, o['out'][1]))
        y2 = o['in2'][1]
        s.net((x - 5, y2), inP, 'left'); s.r((x - 5, y2), (x - 0.8, y2), rin, loc='bottom'); s.dot((x - 0.8, y2)); s.w((x - 0.8, y2), o['in2'])
        s.r((x - 0.8, y2), (x - 0.8, y2 - 2.6), rfb, loc='bottom'); s.gnd((x - 0.8, y2 - 2.6))
        s.w((x + 4, o['out'][1]), (x + 5, o['out'][1])); s.net((x + 5, o['out'][1]), out)

    def ref(s, x, y):
        """REF divider: +18 V - RR1 - REF - RR2 - ground, CR to ground."""
        s.net((x, y + 2.6), '+18 V', 'top'); s.r((x, y + 2.6), (x, y), 'RR1', 'top'); s.dot((x, y))
        s.r((x, y), (x, y - 2.6), 'RR2', 'top'); s.gnd((x, y - 2.6))
        s.w((x, y), (x + 1.6, y)); s.c((x + 1.6, y), (x + 1.6, y - 2.6), 'CR 10 µF', 'bottom'); s.gnd((x + 1.6, y - 2.6))
        s.w((x, y), (x - 1.4, y)); s.net((x - 1.4, y), 'REF', 'left')

    def save(s, name):
        s.d.save(f'{name}.{FMT}', transparent=True) if FMT == 'svg' else s.d.save(f'{name}.png', dpi=110)


def t1():
    s = S(); H = 9
    s.piezo((0, 0), (0, -H))
    for i, y0 in ((1, 0), (2, -H)):
        nm = 'PZP' if i == 1 else 'PZN'
        s.w((0, y0), (3, y0)); s.dot((0, y0)) if False else None
        s.dot((1.3, y0)); s.r((1.3, y0), (1.3, y0 - 2.4), f'RB{i}', 'bottom'); s.gnd((1.3, y0 - 2.4))
        j = s.jfet((3, y0), f'J{i}')
        s.r(j['drain'], (j['drain'][0], y0 + 3.2), f'RDD{i}', 'bottom'); s.net((j['drain'][0], y0 + 3.2), '+18 V', 'top')
        sx = j['source'][0]
        s.w(j['source'], (sx, y0 - 1.2)); s.dot((sx, y0 - 1.2))
        s.r((sx, y0 - 1.2), (sx, y0 - 3.6), f'RS{i}', 'bottom'); s.net((sx, y0 - 3.6), '−18 V', 'bottom')
        s.w((sx, y0 - 1.2), (sx + 1.6, y0 - 1.2)); s.net((sx + 1.6, y0 - 1.2), f'S{i}')
    # two-op-amp INA, OUT = (1+k)(S1 - S2)
    x = 13; y = -1
    u1 = s.opamp('in2', (x, y), 'U1', plus_top=True)
    s.net((x - 1.2, y), 'S2', 'left'); s.w((x - 1.2, y), u1['in2'])
    n1 = (x - 0.5, u1['in1'][1]); s.w(u1['in1'], n1); s.dot(n1); s.w(n1, (n1[0], n1[1] - 1))
    s.dot((n1[0], n1[1] - 1)); s.r((n1[0], n1[1] - 1), (n1[0], n1[1] - 3.4), 'R1A = k·r', 'bottom'); s.gnd((n1[0], n1[1] - 3.4))
    xo = u1['out'][0] + 0.6
    s.r((n1[0], n1[1] - 1), (xo, n1[1] - 1), 'R1B = r', 'bottom'); s.w((xo, n1[1] - 1), (xo, u1['out'][1])); s.w(u1['out'], (xo, u1['out'][1])); s.dot((xo, u1['out'][1]))
    s.a(elm.Label().at((xo + 0.3, u1['out'][1] + 0.45)).label('O1', fontsize=9.5))
    x2 = xo + 5.2
    u2 = s.opamp('in2', (x2, y), 'U2', plus_top=True)
    s.net((x2 - 1.2, y), 'S1', 'left'); s.w((x2 - 1.2, y), u2['in2'])
    n2 = (x2 - 0.5, u2['in1'][1])
    s.w((xo, u1['out'][1]), (xo, n2[1])); s.r((xo, n2[1]), n2, 'R2A = r', 'bottom'); s.dot(n2); s.w(n2, u2['in1'])
    s.w(n2, (n2[0], n2[1] - 1)); xo2 = u2['out'][0] + 0.6
    s.r((n2[0], n2[1] - 1), (xo2, n2[1] - 1), 'R2B = k·r', 'bottom'); s.w((xo2, n2[1] - 1), (xo2, u2['out'][1])); s.w(u2['out'], (xo2, u2['out'][1])); s.dot((xo2, u2['out'][1]))
    s.w((xo2, u2['out'][1]), (xo2 + 1, u2['out'][1])); s.net((xo2 + 1, u2['out'][1]), 'OUT')
    s.save('t1')


def t2():
    s = S(); H = 11
    s.piezo((0, 0), (0, -H))
    for i, y0 in ((1, 0), (2, -H)):
        s.w((0, y0), (3, y0)); s.dot((1.1, y0)); s.r((1.1, y0), (1.1, y0 - 2.4), f'RB{i}', 'bottom'); s.gnd((1.1, y0 - 2.4))
        j = s.jfet((3, y0), f'J{i}'); dx = j['drain'][0]
        s.w(j['drain'], (dx, y0 + 1.6)); s.dot((dx, y0 + 1.6))
        s.r((dx, y0 + 1.6), (dx, y0 + 4.2), f'RD{i}', 'bottom'); s.net((dx, y0 + 4.2), '+18 V', 'top')
        u = s.opamp('in1', (8, y0 + 1.6), f'U{i}')
        s.w((dx, y0 + 1.6), u['in1']); s.a(elm.Label().at((dx + 0.9, y0 + 2.0)).label(f'D{i}', fontsize=9.5))
        s.net((7.2, u['in2'][1]), 'REF', 'left'); s.w((7.2, u['in2'][1]), u['in2'])
        xo = u['out'][0] + 0.6; yo = u['out'][1]
        s.w(u['out'], (xo, yo)); s.dot((xo, yo))
        s.dot((6.2, y0 + 1.6)); s.w((6.2, y0 + 1.6), (6.2, y0 + 3.2)); s.c((6.2, y0 + 3.2), (xo, y0 + 3.2), f'CC{i}'); s.w((xo, y0 + 3.2), (xo, yo))
        sx = j['source'][0]; s.w(j['source'], (sx, y0 - 1.4)); s.dot((sx, y0 - 1.4))
        s.w((xo, yo), (xo, y0 - 1.4)); s.r((xo, y0 - 1.4), (sx, y0 - 1.4), f'RF{i}', 'bottom')
        s.w((xo, yo), (xo + 1.2, yo)); s.net((xo + 1.2, yo), f'O{i}')
        if i == 1:
            s.w((sx, -1.4), (sx, -2.2)); s.r((sx, -2.2), (sx, -4.6), 'RGAIN', 'bottom'); s.net((sx, -4.6), 'S2', 'bottom')
        else:
            s.a(elm.Label().at((sx + 0.5, y0 - 1.9)).label('S2', fontsize=9.5))
    s.ref(20, -1)
    s.diffamp(22, -7, 'O2', 'O1', 'RDIFF', 'RDIFF', 'OUT', 'U3')
    s.save('t2')


def t3():
    s = S()
    s.piezo((2.2, 0), (2.2, -2.8), 'left')
    s.w((0.6, 0), (3, 0)); s.dot((0.6, 0)); s.dot((2.2, 0)); s.r((0.6, 0), (0.6, -3.4), 'RB', 'top'); s.gnd((0.6, -3.4))
    j1 = s.jfet((3, 0), 'J1'); sx = j1['source'][0]
    s.w(j1['source'], (sx, -2.8)); s.dot((sx, -2.8)); s.w((sx, -2.8), (2.2, -2.8))
    s.a(elm.Label().at((sx + 0.5, -2.8)).label('S', fontsize=9.5))
    s.r((sx, -2.8), (sx, -5.2), 'RS', 'bottom'); s.gnd((sx, -5.2))
    j2 = s.jfet((3, 2.6), 'J2  cascode'); s.w(j1['drain'], j2['source'])
    s.dot((2.2, 2.6)); s.w((2.2, 2.6), (3, 2.6)); s.a(elm.Label().at((2.6, 2.95)).label('G2', fontsize=9.5))
    s.r((2.2, 2.6), (2.2, 5.4), 'RBC1', 'top'); s.net((2.2, 5.4), '+18 V', 'top')
    s.w((2.2, 2.6), (-0.6, 2.6)); s.dot((-0.6, 2.6)); s.r((-0.6, 2.6), (-0.6, 0.4), 'RBC2', 'top')
    s.w((-0.6, 2.6), (-2.2, 2.6)); s.c((-2.2, 2.6), (-2.2, 0.4), 'CB 1 µF', 'top'); s.w((-2.2, 0.4), (-0.6, 0.4)); s.dot((-0.6, 0.4))
    s.w((-0.6, 0.4), (-0.6, -0.4)); s.net((-0.6, -0.4), 'S', 'bottom')
    dx = j2['drain'][0]; s.w(j2['drain'], (dx, 4.2)); s.dot((dx, 4.2))
    s.r((dx, 4.2), (dx, 6.8), 'RD', 'bottom'); s.net((dx, 6.8), '+18 V', 'top')
    s.c((dx, 4.2), (8, 4.2), 'CO 1 µF'); s.dot((8, 4.2)); s.r((8, 4.2), (8, 1.6), 'RA 1 MΩ', 'top'); s.gnd((8, 1.6))
    u = s.opamp('in2', (9.6, 4.2), 'U1', plus_top=True); s.w((8, 4.2), u['in2'])
    n = (9.1, u['in1'][1]); s.w(u['in1'], n); s.dot(n); s.w(n, (9.1, 1.8)); s.dot((9.1, 1.8))
    s.r((9.1, 1.8), (9.1, -0.8), 'ROP', 'bottom'); s.gnd((9.1, -0.8))
    xo = u['out'][0] + 0.6
    s.r((9.1, 1.8), (xo, 1.8), 'kop·ROP', 'bottom'); s.w((xo, 1.8), (xo, u['out'][1])); s.w(u['out'], (xo, u['out'][1])); s.dot((xo, u['out'][1]))
    s.r((xo, u['out'][1]), (xo + 2.8, u['out'][1]), 'RISO'); s.net((xo + 2.8, u['out'][1]), 'OUT')
    s.save('t3')


def charge_side(s, y0, i, gate_lab, out_net, par=False):
    j = s.jfet((3, y0), 'J1 ∥ J2' if par else f'J{i}')
    sx = j['source'][0]; dx = j['drain'][0]
    s.w(j['drain'], (dx, y0 + 1.6)); s.dot((dx, y0 + 1.6))
    s.r((dx, y0 + 1.6), (dx, y0 + 4.2), 'RD' if par else f'RD{i}', 'bottom'); s.net((dx, y0 + 4.2), '+18 V', 'top')
    s.w((dx, y0 + 1.6), (2.4, y0 + 1.6)); s.dot((2.4, y0 + 1.6)) if False else None
    s.r((2.4, y0 + 1.6), (2.4, y0 + 3.4), 'RZ', 'top'); s.c((2.4, y0 + 3.4), (2.4, y0 + 5.2), 'CZ', 'top'); s.net((2.4, y0 + 5.2), '+18 V', 'top')
    u = s.opamp('in2', (8.4, y0 + 1.6), 'U1' if par else f'U{i}', plus_top=True)
    s.w((dx, y0 + 1.6), u['in2']); s.a(elm.Label().at((dx + 1.0, y0 + 2.0)).label('D' if par else f'D{i}', fontsize=9.5))
    s.net((7.6, u['in1'][1]), 'REF', 'left'); s.w((7.6, u['in1'][1]), u['in1'])
    xo = u['out'][0] + 0.6; yo = u['out'][1]; s.w(u['out'], (xo, yo)); s.dot((xo, yo))
    gx = 1.2
    s.w((xo, yo), (xo, y0 + 6.6)); s.c((xo, y0 + 6.6), (gx, y0 + 6.6), 'CF' if par else f'CF{i}')
    s.w((xo, y0 + 6.6), (xo, y0 + 8.2)); s.r((xo, y0 + 8.2), (gx, y0 + 8.2), 'RF' if par else f'RF{i}'); s.dot((xo, y0 + 6.6)); s.dot((gx, y0 + 6.6))
    s.w((gx, y0 + 8.2), (gx, y0)); s.w((gx, y0), (3, y0)); s.dot((gx, y0))
    s.a(elm.Label().at((gx + 0.9, y0 + 0.35)).label(gate_lab, fontsize=9.5))
    s.w((sx, j['source'][1]), (sx, y0 - 1.2)); s.dot((sx, y0 - 1.2))
    s.r((sx, y0 - 1.2), (sx, y0 - 3.6), 'RS' if par else f'RS{i}', 'top'); s.gnd((sx, y0 - 3.6))
    s.w((sx, y0 - 1.2), (sx + 1.8, y0 - 1.2)); s.c((sx + 1.8, y0 - 1.2), (sx + 1.8, y0 - 3.6), 'CS 47 µF'); s.gnd((sx + 1.8, y0 - 3.6))
    s.w((xo, yo), (xo + 1.4, yo)); s.net((xo + 1.4, yo), out_net)
    return gx, sx


def t4():
    s = S(); H = 14
    charge_side(s, 0, 1, 'PZP', 'O1'); charge_side(s, -H, 2, 'PZN', 'O2')
    s.piezo((1.2, 0), (1.2, -H + 8.2 - 0.0) if False else (-0.6, -H), 'left') if False else None
    s.w((1.2, 0), (-0.6, 0)); s.piezo((-0.6, 0), (-0.6, -H)); s.w((-0.6, -H), (1.2, -H))
    s.ref(20, -2)
    s.diffamp(22, -8, 'O1', 'O2', 'RDIFF', 'RDIFF', 'OUT', 'U3')
    s.save('t4')


def t5():
    s = S()
    gx, sx = charge_side(s, 0, 1, 'PZP', 'OUT', par=True)
    s.w((gx, 0), (-0.6, 0)); s.piezo((-0.6, 0), (-0.6, -4.6)); s.w((-0.6, -4.6), (sx + 3.4, -4.6))
    s.w((sx + 1.8, -1.2), (sx + 3.4, -1.2)); s.w((sx + 3.4, -1.2), (sx + 3.4, -4.6))
    s.a(elm.Label().at((sx + 4.3, -2.9)).label('PZN\n(source)', fontsize=9.5))
    s.ref(18, -2)
    s.save('t5')


def t6():
    s = S()
    s.piezo((-1.5, 0), (1.5, 0), 'bottom')
    for i, sign in ((1, -1), (2, 1)):
        gx = 2.6 * sign
        s.w((1.5 * sign, 0), (gx, 0)); s.dot((2.05 * sign, 0)); s.r((2.05 * sign, 0), (2.05 * sign, -2.4), f'RB{i}', 'top' if sign < 0 else 'bottom'); s.gnd((2.05 * sign, -2.4))
        j = s.jfet((gx, 0), f'J{i}', right=(sign < 0)); x = j['drain'][0]
        s.w(j['drain'], (x, 1.6)); s.dot((x, 1.6)); s.r((x, 1.6), (x, 4.2), f'RD{i}', 'top' if sign < 0 else 'bottom'); s.net((x, 4.2), '+18 V', 'top')
        s.w((x, 1.6), (x + 1.6 * sign, 1.6)); s.net((x + 1.6 * sign, 1.6), f'D{i}', 'left' if sign < 0 else 'right')
        s.w(j['source'], (x, -0.8)); s.r((x, -0.8), (x, -3.4), f'RSD{i}', 'top' if sign < 0 else 'bottom'); s.w((x, -3.4), (x, -4.4)); s.w((x, -4.4), (0, -4.4))
    s.dot((0, -4.4)); s.a(elm.Label().at((0.4, -4.0)).label('T', fontsize=9.5))
    s.r((0, -4.4), (0, -7), 'RT', 'bottom'); s.net((0, -7), '−18 V', 'bottom')
    s.diffamp(14, 0.8, 'D1', 'D2', 'R1', 'kd·R1 ∥ CFB', 'OUT', 'U1')
    s.save('t6')


if __name__ == '__main__':
    for f in (t1, t2, t3, t4, t5, t6): f()
