"""Schematics of the two search spaces in sim/cores.py: fixed parts plus slots.

    python3 draw_cores.py svg|png     -> core_diff.*, core_se.*
A box is a slot: Dakota picks open, short, R, C, L, R||C, R+C, R||L, R+L, L||C or L+C.
"""
import schemdraw.elements as elm
from draw import S, ACC

SLOT = '#7a3fb0'


def slot(s, p0, p1, name, loc='top'):
    s.a(elm.ResistorIEC().at(p0).to(p1).color(SLOT).label(name, loc=loc, fontsize=10, color=SLOT))


def text(s, p, t, size=9.5, halign='left'):
    s.a(elm.Label().at(p).label(t, fontsize=size, halign=halign))


def fan(s, out, x, rows):
    """Op-amp output O fanning out to feedback slots, each ending at a net label."""
    ys = [y for y, _, _ in rows]
    s.w(out, (x, out[1])); s.dot((x, out[1])); text(s, (x + 0.15, out[1] + 0.35), 'O')
    s.w((x, max(ys)), (x, min(ys)))
    for y, name, net in rows:
        s.dot((x, y)); slot(s, (x, y), (x + 2.8, y), name); s.net((x + 2.8, y), net)


def opamp(s, a_pt):
    o = s.a(elm.Opamp(leads=True, sign=False).right().anchor('in1').at(a_pt).label('U', loc='center', fontsize=9.5))
    return {k: (v.x, v.y) for k, v in o.absanchors.items()}


def drain_to_opamp(s, d, n_lab_y_off=0):
    """D line -> d0, da -> A (ar to REF) -> op amp in1; N (in2) with n0 and rn. Returns op-amp anchors."""
    x, y = d
    s.w(d, (5.4, y)); s.dot((5.4, y)); slot(s, (5.4, y), (5.4, y - 1.7), 'd0', 'bottom'); s.gnd((5.4, y - 1.7))
    s.w((5.4, y), (6.4, y)); slot(s, (6.4, y), (8.8, y), 'da'); s.dot((8.8, y)); text(s, (8.25, y - 0.45), 'A')
    slot(s, (8.8, y), (8.8, y + 2.4), 'ar', 'bottom'); s.net((8.8, y + 2.4), 'REF', 'top')
    o = opamp(s, (9.6, y)); s.w((8.8, y), o['in1'])
    ny = o['in2'][1]
    s.w(o['in2'], (8.6, ny)); s.dot((8.6, ny)); text(s, (8.85, ny + 0.4), 'N')
    slot(s, (8.6, ny), (8.6, ny - 1.9), 'n0', 'bottom'); s.gnd((8.6, ny - 1.9))
    slot(s, (8.6, ny), (6.8, ny), 'rn'); s.net((6.8, ny), 'REF', 'left')
    return o


def bjt(s, e, base_x, rows):
    """Optional BC847C cascode: emitter at e, base slots on a bus at base_x. Returns the collector."""
    q = s.a(elm.BjtNpn(circle=True).right().anchor('emitter').at(e).label('Q', loc='right', fontsize=10))
    q = {k: (v.x, v.y) for k, v in q.absanchors.items()}
    b = q['base']; text(s, (b[0] - 0.6, b[1] + 0.35), 'B')
    ys = [y for y, _, _ in rows]
    s.w(b, (base_x, b[1])); s.dot((base_x, b[1])); s.w((base_x, min(ys + [b[1]])), (base_x, max(ys + [b[1]])))
    for y, name, net in rows:
        s.dot((base_x, y)); slot(s, (base_x, y), (base_x - 2.8, y), name)
        s.net((base_x - 2.8, y), net, 'left') if net else s.gnd((base_x - 2.8, y))
    return q['collector']


def core_diff():
    s = S()
    text(s, (0, 11.4), 'One half drawn (x = 1: G = PZP, x = 2: G = PZN); both halves take the same slot choices.', 10.5)
    text(s, (0, 10.8), "U's inputs: 'pol' picks whether A or N is the + input.", 10.5)
    text(s, (0, 10.2), "Q (BC847C, Diodes model) is optional ('bjt'): without it, J's drain is D and the base slots are unused.", 10.5)
    s.net((-0.6, 0), 'G', 'left'); s.w((-0.6, 0), (3, 0))
    s.dot((0.4, 0)); slot(s, (0.4, 0), (0.4, -2.2), 'g0', 'top'); s.gnd((0.4, -2.2))
    s.dot((1.6, 0)); s.w((1.6, 0), (1.6, -1.4))
    j = s.jfet((3, 0), 'J'); sx = j['source'][0]
    s.w(j['source'], (sx, -1.4)); s.dot((sx, -1.4)); text(s, (sx + 0.15, -1.05), 'S')
    slot(s, (1.6, -1.4), (sx, -1.4), 'gs', 'bottom')
    slot(s, (sx, -1.4), (sx, -3.6), 's0', 'bottom'); s.gnd((sx, -3.6))
    s.w((sx, -1.4), (5.4, -1.4)); s.dot((5.4, -1.4)) if False else None
    slot(s, (5.4, -1.4), (5.4, -3.6), 'svn', 'bottom'); s.net((5.4, -3.6), '−18 V', 'bottom')
    s.w(j['drain'], (sx, 1.9)); s.dot((sx, 1.6)); text(s, (sx + 0.2, 1.35), 'E')
    c = bjt(s, (sx, 1.9), 1.0, [(3.6, 'bvp', '+18 V'), (2.6, 'bs', 'S'), (1.6, 'b0', None)])
    s.w(c, (sx, 3.8)); s.dot((sx, 3.8)); text(s, (sx - 0.55, 4.1), 'D')
    slot(s, (sx, 3.8), (sx, 6.4), 'dvp', 'top'); s.net((sx, 6.4), '+18 V', 'top')
    o = drain_to_opamp(s, (sx, 3.8))
    fan(s, o['out'], 13.8, [(6.0, 'og', 'G'), (4.6, 'od', 'D'), (2.0, 'on', 'N'), (0.6, 'os', 'S')])
    # shared between the halves
    text(s, (20.2, 6.4), 'Shared between the halves', 10.5)
    s.net((20.2, 5), 'PZP', 'left'); s.w((20.2, 5), (20.8, 5))
    s.a(elm.Capacitor().at((20.8, 5)).to((23.8, 5)).color(ACC).label('piezo 1 nF', fontsize=9.5, color=ACC))
    s.w((23.8, 5), (24.4, 5)); s.net((24.4, 5), 'PZN')
    s.dot((20.8, 5)); s.dot((23.8, 5)); s.w((20.8, 5), (20.8, 3.9)); s.w((23.8, 5), (23.8, 3.9))
    slot(s, (20.8, 3.9), (23.8, 3.9), 'gg', 'bottom')
    s.net((20.2, 2.2), 'S1', 'left'); slot(s, (20.2, 2.2), (24.4, 2.2), 'ss'); s.net((24.4, 2.2), 'S2')
    s.net((20.2, 0.9), 'D1', 'left'); slot(s, (20.2, 0.9), (24.4, 0.9), 'dd'); s.net((24.4, 0.9), 'D2')
    text(s, (20.2, -0.5), "Output, 'outmode' 0: OUT = k3 (O1 − O2)   ·   1: OUT = O1, no U3", 10)
    s.diffamp(25.2, -3.4, 'O2', 'O1', '2 kΩ', 'k3 · 2 kΩ', 'OUT', 'U3')
    s.ref(13, -5.2)
    text(s, (9.6, -8.9), 'REF voltage (vref) is a continuous variable; RR1 + RR2 = 120 kΩ.', 9.5)
    s.save('core_diff')


def core_se():
    s = S()
    text(s, (-2, 12.8), "The input stack is one of six ('stack'), drawn below. Its G2, M and B pins exist only where", 10.5)
    text(s, (-2, 12.2), "the stack has that node, and their slots are used only then. 'pol' picks A or N as +.", 10.5)
    ic = s.a(elm.Ic(pins=[elm.IcPin(name='G', side='left', slot='1/3'), elm.IcPin(name='G2', side='left', slot='2/3'),
                          elm.IcPin(name='M', side='right', slot='1/3'), elm.IcPin(name='B', side='right', slot='3/3'),
                          elm.IcPin(name='DO', side='top'), elm.IcPin(name='S', side='bot')],
                     size=(3, 4), pinspacing=1.0, edgepadW=0.5, edgepadH=0.5, leadlen=0.5,
                     label='input\nstack').right().at((3, 0)))
    p = {k: (v.x, v.y) for k, v in ic.absanchors.items()}
    gy = p['G'][1]
    s.w((-0.8, gy), p['G']); text(s, (-0.6, gy + 0.35), 'G (PZP)')
    for x in (0.2, 1.2, 2.0):
        s.dot((x, gy))
    s.a(elm.Capacitor().at((2.0, gy)).to((2.0, -1.8)).color(ACC).label('piezo\n1 nF', loc='bottom', fontsize=9.5, color=ACC))
    slot(s, (1.2, gy), (1.2, -1.8), 'gs', 'top'); s.w((1.2, -1.8), (2.0, -1.8))
    slot(s, (0.2, gy), (0.2, -1.2), 'g0', 'top'); s.gnd((0.2, -1.2))
    sx = p['S'][0]
    s.w(p['S'], (sx, -1.8)); s.dot((sx, -1.8)); s.dot((2.0, -1.8)); s.w((sx, -1.8), (2.0, -1.8))
    text(s, (sx + 0.2, -1.45), 'S (PZN)')
    slot(s, (sx, -1.8), (sx, -4), 's0', 'top'); s.gnd((sx, -4))
    s.w((sx, -1.8), (sx + 1.3, -1.8)); slot(s, (sx + 1.3, -1.8), (sx + 1.3, -4), 'svn', 'bottom'); s.net((sx + 1.3, -4), '−18 V', 'bottom')
    # G2 (J2's gate in the cascode and load stacks)
    s.w(p['G2'], (1.0, p['G2'][1])); s.w((1.0, p['G2'][1]), (1.0, 4.7))
    for y, name, net in ((p['G2'][1], 'g2d', 'J1 drain'), (2.9, 'g2s', 'S'), (3.8, 'g2vp', '+18 V'), (4.7, 'g20', None)):
        s.dot((1.0, y)); slot(s, (1.0, y), (-1.8, y), name)
        s.net((-1.8, y), net, 'left') if net else s.gnd((-1.8, y))
    # M (a cascode's middle node) and B (the BC847C's base)
    slot(s, p['M'], (p['M'][0] + 2.8, p['M'][1]), 'd1vp', 'bottom'); s.net((p['M'][0] + 2.8, p['M'][1]), '+18 V')
    s.w(p['B'], (8.0, p['B'][1])); s.w((8.0, 2.0), (8.0, 4.0))
    for y, name, net in ((4.0, 'bvp', '+18 V'), (p['B'][1], 'bs', 'S'), (2.0, 'b0', None)):
        s.dot((8.0, y)); slot(s, (8.0, y), (10.8, y), name)
        s.net((10.8, y), net) if net else s.gnd((10.8, y))
    # DO -> op amp
    do = (p['DO'][0], 8.0); s.w(p['DO'], do); s.dot(do); text(s, (do[0] - 0.75, 8.3), 'DO')
    slot(s, do, (do[0], 10.4), 'dvp', 'top'); s.net((do[0], 10.4), '+18 V', 'top')
    o = drain_to_opamp(s, do)
    fan(s, o['out'], 13.8, [(10.0, 'og', 'G'), (8.6, 'od', 'DO'), (6.0, 'on', 'N'), (4.6, 'os', 'S')])
    s.w((13.8, 10.0), (13.8, 11.2)); s.net((13.8, 11.2), 'OUT', 'top')
    s.ref(20, 4)
    s.save('core_se')


def stacks():
    """The six input stacks ('stack' 0..5) that fill the block in core_se."""
    s = S()
    titles = ['0  J1 alone', '1  J1 ∥ J2', '2  J2 cascode (JFET–JFET)', '3  J2 current-source load',
              '4  BC847C cascode on J1', '5  BC847C cascode on J1 ∥ J2']
    for i, title in enumerate(titles):
        x0 = i * 8.2
        text(s, (x0, 6.2), title, 10)
        s.net((x0 + 0.3, 0), 'G', 'left'); s.w((x0 + 0.3, 0), (x0 + 1.5, 0))
        j1 = s.jfet((x0 + 1.5, 0), 'J1'); jx = j1['drain'][0]
        s.w(j1['source'], (jx, -1.2)); s.net((jx, -1.2), 'S', 'bottom')
        par = i in (1, 5)
        if par:
            j2 = s.jfet((x0 + 4.5, 0), 'J2', right=True)
            s.net((x0 + 5.6, 0), 'G'); s.w((x0 + 4.5, 0), (x0 + 5.6, 0))
            s.w(j2['source'], (j2['source'][0], -0.8)); s.w((j2['source'][0], -0.8), (jx, -0.8)); s.dot((jx, -0.8))
            s.w(j2['drain'], (j2['drain'][0], 1.4)); s.w((j2['drain'][0], 1.4), (jx, 1.4))
        top = (jx, 1.4)
        s.w(j1['drain'], top)
        if par:
            s.dot(top)
        if i in (0, 1):
            s.w(top, (jx, 4.2)); s.net((jx, 4.2), 'DO', 'top')
        elif i == 2:
            s.dot(top); s.w(top, (top[0] + 0.9, top[1])); s.net((top[0] + 0.9, top[1]), 'M')
            j2 = s.jfet((x0 + 1.5, 2.6), 'J2'); s.w(top, j2['source'])
            s.net((x0 + 0.3, 2.6), 'G2', 'left'); s.w((x0 + 0.3, 2.6), (x0 + 1.5, 2.6))
            s.w(j2['drain'], (jx, 4.6)); s.net((jx, 4.6), 'DO', 'top')
        elif i == 3:
            s.dot(top); s.w(top, (top[0] + 0.9, top[1])); s.net((top[0] + 0.9, top[1]), 'DO')
            j2 = s.jfet((x0 + 1.5, 2.6), 'J2'); s.w(top, j2['source'])
            s.net((x0 + 0.3, 2.6), 'G2', 'left'); s.w((x0 + 0.3, 2.6), (x0 + 1.5, 2.6))
            s.w(j2['drain'], (jx, 4.6)); s.net((jx, 4.6), '+18 V', 'top')
        else:
            s.dot(top); s.w(top, (top[0] - 0.9 if par else top[0] + 0.9, top[1])) if False else None
            if not par:
                s.w(top, (top[0] + 0.9, top[1])); s.net((top[0] + 0.9, top[1]), 'M')
            s.w(top, (jx, 2.0))
            q = s.a(elm.BjtNpn(circle=True).right().anchor('emitter').at((jx, 2.0)).label('Q', loc='right', fontsize=10))
            q = {k: (v.x, v.y) for k, v in q.absanchors.items()}
            s.net((q['base'][0] - 0.8, q['base'][1]), 'B', 'left'); s.w((q['base'][0] - 0.8, q['base'][1]), q['base'])
            s.w(q['collector'], (jx, 4.6)); s.net((jx, 4.6), 'DO', 'top')
            if par:
                text(s, (jx + 0.25, 1.75), 'M')
    s.save('core_se_stacks')


if __name__ == '__main__':
    core_diff(); core_se(); stacks()
