"""Schematics of the hybrid-cascode designs (designs/se_hybrid_cascode.py, designs/balanced_hybrid_cascode.py), values from their equations.

    python3 draw_hybrids.py svg|png     -> se_hybrid_cascode.*, balanced_hybrid_cascode.*
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'designs'))
import schemdraw.elements as elm
from draw import S, ACC
import se_hybrid_cascode as se, balanced_hybrid_cascode as bal


def eng(x, unit):
    for f, p in ((1e9, 'G'), (1e6, 'M'), (1e3, 'k'), (1, ''), (1e-3, 'm'), (1e-6, 'µ'), (1e-9, 'n'), (1e-12, 'p')):
        if abs(x) >= f * 0.9995:
            s = f'{x / f:.3g}'
            return f'{s} {p}{unit}'
    return f'{x:.3g} {unit}'


R = lambda x: eng(x, 'Ω')
C = lambda x: eng(x, 'F')


def text(s, p, t, size=10, halign='left'):
    s.a(elm.Label().at(p).label(t, fontsize=size, halign=halign))


def opamp(s, anchor, p, lab):
    e = elm.Opamp(leads=True).right().flip()          # + on top
    o = s.a(e.anchor(anchor).at(p).label(lab, loc='center', fontsize=9.5))
    return {k: (v.x, v.y) for k, v in o.absanchors.items()}


def front(s, v, gate_net, source, lab_j, lab_q):
    """JFET(s) -> BC847C cascode -> split bootstrapped load -> CK -> CC/RA -> op-amp stage. Returns O hub."""
    s.w((-0.6, 0), (3, 0)); s.net((-0.6, 0), gate_net, 'left')
    j = s.jfet((3, 0), lab_j); sx = j['source'][0]
    if source == 'piezo':                              # single-ended: piezo gate-to-source, RS to ground
        s.dot((1.9, 0)); s.w(j['source'], (sx, -2.6)); s.dot((sx, -2.6)); s.w((sx, -2.6), (1.9, -2.6))
        s.a(elm.Capacitor().at((1.9, 0)).to((1.9, -2.6)).color(ACC).label('piezo\n1 nF', loc='top', fontsize=9.5, color=ACC))
        text(s, (sx + 0.2, -2.25), 'S (PZN)')
        s.r((sx, -2.6), (sx, -4.8), 'RS ' + R(v['rs']), 'bottom'); s.gnd((sx, -4.8))
    else:                                              # balanced: source to ground
        s.w(j['source'], (sx, -1.4)); s.gnd((sx, -1.4))
    s.w(j['drain'], (sx, 1.6)); text(s, (sx + 0.2, 1.3), 'E')
    q = s.a(elm.BjtNpn(circle=True).right().anchor('emitter').at((sx, 1.6)))
    q = {k: (p.x, p.y) for k, p in q.absanchors.items()}
    b = q['base']; text(s, (1.0, b[1] - 0.8), lab_q); s.w(b, (0.2, b[1])); s.dot((0.2, b[1])); text(s, (0.35, b[1] + 0.3), 'B')
    s.r((0.2, b[1]), (0.2, b[1] + 2.3), 'RB1 ' + R(v['rb1']), 'top'); s.net((0.2, b[1] + 2.3), '+18 V', 'top')
    s.r((0.2, b[1]), (0.2, b[1] - 1.4), 'RB2 ' + R(v['rb2']), 'top'); s.gnd((0.2, b[1] - 1.4))
    s.w((0.2, b[1]), (-2.8, b[1])); s.c((-2.8, b[1]), (-2.8, b[1] - 1.4), 'CBB 10 µF', 'top'); s.gnd((-2.8, b[1] - 1.4))
    c = (sx, 3.6); s.w(q['collector'], c); s.dot(c); text(s, (sx - 0.55, 3.9), 'C')
    s.r(c, (sx, 5.6), 'RCB ' + R(v['rcb']), 'top'); s.dot((sx, 5.6)); text(s, (sx - 0.55, 5.9), 'X')
    s.r((sx, 5.6), (sx, 7.6), 'RCA ' + R(v['rca']), 'top'); s.net((sx, 7.6), '+18 V', 'top')
    s.w((sx, 5.6), (5.2, 5.6)); s.c((5.2, 5.6), (7.6, 5.6), 'CB ' + C(v['cb'])); s.net((7.6, 5.6), 'N (bootstrap)')
    s.w(c, (5.0, 3.6)); s.dot((5.0, 3.6)); s.c((5.0, 3.6), (5.0, 1.4), 'CK ' + C(v['ccomp']), 'bottom')
    ys = -2.6 if source == 'piezo' else -1.4             # CK returns to the JFET source pin: shortest loop
    s.w((5.0, 1.4), (5.0, ys)); s.w((5.0, ys), (sx, ys)); s.dot((sx, ys))
    s.c((5.0, 3.6), (9.2, 3.6), 'CC ' + C(v['cc'])); s.dot((9.2, 3.6)); text(s, (9.0, 3.95), 'A')
    s.r((9.2, 3.6), (9.2, 1.4), 'RA ' + R(v['ra']), 'top'); s.gnd((9.2, 1.4))
    u = opamp(s, 'in2', (10.2, 3.6), 'U1'); s.w((9.2, 3.6), u['in2'])
    n = (9.9, u['in1'][1]); s.w(u['in1'], n); s.dot(n); text(s, (9.55, n[1] - 0.45), 'N')
    s.w(n, (9.9, 1.6)); s.dot((9.9, 1.6))
    s.r((9.9, 1.6), (9.9, -0.4), 'R1 ' + R(v['r1']), 'top'); s.c((9.9, -0.4), (9.9, -2.4), 'C1 ' + C(v['c1']), 'top'); s.gnd((9.9, -2.4))
    o = (14.4, u['out'][1]); s.w(u['out'], o); s.dot(o)
    s.r((9.9, 1.6), (14.4, 1.6), 'R2 ' + R(v['r2']), 'bottom'); s.w((14.4, 1.6), o)
    if 'c2' in v:
        s.w((9.9, 1.6), (8.9, 0.6)) if False else None
        s.c((11.0, 0.5), (13.6, 0.5), 'C2 ' + C(v['c2']), 'bottom'); s.w((11.0, 0.5), (11.0, 1.6)); s.w((13.6, 0.5), (13.6, 1.6))
        s.dot((11.0, 1.6)); s.dot((13.6, 1.6))
    s.c(o, (o[0], o[1] + 2.4), 'CF ' + C(v['cf']), 'bottom'); s.net((o[0], o[1] + 2.4), gate_net, 'top')
    return o


def sk_lowpass(s, x, y, v, lab):
    s.r((x, y), (x + 2.6, y), 'RL1 ' + R(v['rlp'])); s.dot((x + 2.6, y))
    s.r((x + 2.6, y), (x + 5.2, y), 'RL2 ' + R(v['rlp'])); s.dot((x + 5.2, y))
    s.c((x + 5.2, y), (x + 5.2, y - 1.9), 'CLG ' + C(v['clp_g']), 'top'); s.gnd((x + 5.2, y - 1.9))
    u = opamp(s, 'in2', (x + 6.0, y), lab); s.w((x + 5.2, y), u['in2'])
    o = (u['out'][0] + 0.6, u['out'][1]); s.w(u['out'], o); s.dot(o)
    s.w(o, (o[0], y - 2.6)); s.w((o[0], y - 2.6), (x + 5.7, y - 2.6)); s.w((x + 5.7, y - 2.6), (x + 5.7, u['in1'][1])); s.w((x + 5.7, u['in1'][1]), u['in1'])
    s.w((x + 2.6, y), (x + 2.6, y + 1.6)); s.c((x + 2.6, y + 1.6), (o[0], y + 1.6), 'CLF ' + C(v['clp_f'])); s.w((o[0], y + 1.6), o)
    return o


def sk_highpass(s, x, y, v, lab, chp='chp', rf='rhp_f', rg='rhp_g'):
    s.c((x, y), (x + 2.6, y), 'CH1 ' + C(v[chp])); s.dot((x + 2.6, y))
    s.c((x + 2.6, y), (x + 5.2, y), 'CH2 ' + C(v[chp])); s.dot((x + 5.2, y))
    s.r((x + 5.2, y), (x + 5.2, y - 2.0), 'RHG ' + R(v[rg]), 'top'); s.gnd((x + 5.2, y - 2.0))
    u = opamp(s, 'in2', (x + 6.0, y), lab); s.w((x + 5.2, y), u['in2'])
    o = (u['out'][0] + 0.6, u['out'][1]); s.w(u['out'], o); s.dot(o)
    s.w(o, (o[0], y - 2.8)); s.w((o[0], y - 2.8), (x + 5.7, y - 2.8)); s.w((x + 5.7, y - 2.8), (x + 5.7, u['in1'][1])); s.w((x + 5.7, u['in1'][1]), u['in1'])
    s.w((x + 2.6, y), (x + 2.6, y + 1.6)); s.r((x + 2.6, y + 1.6), (o[0], y + 1.6), 'RHF ' + R(v[rf])); s.w((o[0], y + 1.6), o)
    s.r(o, (o[0] + 2.6, o[1]), 'RISO 100 Ω'); s.net((o[0] + 2.6, o[1]), 'OUT')
    return o


def draw_sh(fmt):
    v = se.equations(); s = S()
    text(s, (-1.4, 10.4), 'Single-ended hybrid cascode charge amplifier (designs/se_hybrid_cascode.py). Both JFE2325 halves in parallel; piezo gate-to-source;', 10.5)
    text(s, (-1.4, 9.8), 'no gate resistor. U1, U2, U3: OPA1692 (one and a half packages). Supplies ±18 V. Values from the design equations.', 10.5)
    o = front(s, v, 'G (PZP)', 'piezo', 'J1 ∥ J2\nJFE2325', 'Q BC847C')
    o2 = sk_lowpass(s, o[0], o[1], v, 'U2')
    text(s, (o[0] + 0.4, o[1] - 3.4), '20 kHz Sallen–Key low-pass', 9.5)
    sk_highpass(s, o2[0], o2[1], v, 'U3')
    text(s, (o2[0] + 0.4, o2[1] - 3.6), '60 Hz Sallen–Key high-pass', 9.5)
    s.save('se_hybrid_cascode')


def draw_bh(fmt):
    v = bal.equations(); s = S()
    text(s, (-1.4, 10.4), 'Balanced hybrid cascode charge amplifier (designs/balanced_hybrid_cascode.py). Half 1 drawn (gate PZP, output O1); half 2 is identical', 10.5)
    text(s, (-1.4, 9.8), '(gate PZN, output O2). The piezo floats across PZP and PZN. Base network shared. Supplies ±18 V. Values from the equations.', 10.5)
    o = front(s, v, 'PZP', 'ground', 'J1 JFE2325', 'Q1 BC847C')
    s.w(o, (o[0] + 1.0, o[1])); s.net((o[0] + 1.0, o[1]), 'O1')
    text(s, (o[0] - 3.8, -3.6), 'C2 with R2: second loop pole, so the charge loop is the 20 kHz Butterworth low-pass', 9.5)
    s.diffamp(23.0, 2.2, 'O1', 'O2', '2 kΩ', '2 kΩ', 'O3', 'U3')
    text(s, (18.0, -2.2), 'U3: O2 − O1', 9.5)
    s.w((28.0, 1.58), (29.2, 1.58))
    sk_highpass(s, 29.2, 1.58, dict(chp=v['chp'], rhp_f=v['rf'], rhp_g=v['rg']), 'U4')
    text(s, (29.6, -1.8), '60 Hz Sallen–Key high-pass', 9.5)
    s.a(elm.Capacitor().at((17.0, 6.6)).to((20.0, 6.6)).color(ACC).label('piezo 1 nF', fontsize=9.5, color=ACC))
    s.net((17.0, 6.6), 'PZP', 'left'); s.net((20.0, 6.6), 'PZN')
    s.save('balanced_hybrid_cascode')


if __name__ == '__main__':
    draw_sh(sys.argv[1]); draw_bh(sys.argv[1])
