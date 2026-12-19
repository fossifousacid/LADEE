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


