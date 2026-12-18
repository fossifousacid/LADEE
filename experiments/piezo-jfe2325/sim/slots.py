"""Passive "slots": a place between two nodes where Dakota chooses what goes.

Each slot has a discrete type and three continuous values (log10 of R, C and
L). The type decides which of the values are used and how they connect;
unused values are ignored. Inductors carry a DC resistance that grows with
inductance (DCR = 2 ohm * (L / 1 mH)^0.75), so a large L is not free.
"""

TYPES = ['open', 'short', 'R', 'C', 'L', 'R||C', 'R+C', 'R||L', 'R+L', 'L||C', 'L+C']

# Bounds of the continuous values (log10). C stops at 47 uF: SPEC.md's largest capacitor.
LOG_R = (0.0, 9.0)          # 1 ohm .. 1 Gohm
LOG_C = (-12.0, -4.328)     # 1 pF .. 47 uF
LOG_L = (-6.0, 0.0)         # 1 uH .. 1 H


def dcr(l):
    return max(0.01, 2.0 * (l / 1e-3) ** 0.75)


def lines(name, n1, n2, kind, lr, lc, ll):
    """SPICE lines for one slot. kind: index into TYPES."""
    t = TYPES[int(kind)]
    r, c, l = 10 ** lr, 10 ** lc, 10 ** ll
    m = f'{name}_m'           # internal node for series parts

    def L(a, b, tag=''):     # inductor with its DC resistance
        return [f'L{name}{tag} {a} {m}{tag}l {l:.6g}', f'R{name}{tag}dcr {m}{tag}l {b} {dcr(l):.6g}']

    if t == 'open':
        return []
    if t == 'short':
        return [f'R{name} {n1} {n2} 1m']
    if t == 'R':
        return [f'R{name} {n1} {n2} {r:.6g}']
    if t == 'C':
        return [f'C{name} {n1} {n2} {c:.6g}']
    if t == 'L':
        return L(n1, n2)
    if t == 'R||C':
        return [f'R{name} {n1} {n2} {r:.6g}', f'C{name} {n1} {n2} {c:.6g}']
    if t == 'R+C':
        return [f'R{name} {n1} {m} {r:.6g}', f'C{name} {m} {n2} {c:.6g}']
    if t == 'R||L':
        return [f'R{name} {n1} {n2} {r:.6g}'] + L(n1, n2)
    if t == 'R+L':
        return [f'R{name} {n1} {m} {r:.6g}'] + L(m, n2)
    if t == 'L||C':
        return L(n1, n2) + [f'C{name} {n1} {n2} {c:.6g}']
    if t == 'L+C':
        return L(n1, m) + [f'C{name} {m} {n2} {c:.6g}']
    raise ValueError(t)


def parts(kind):
    """Number of physical parts a slot type uses."""
    t = TYPES[int(kind)]
    return 0 if t in ('open', 'short') else 1 if t in ('R', 'C', 'L') else 2


def largest_c(slots):
    """Largest capacitor used by any slot (F), for SPEC.md's 47 uF limit."""
    big = 0.0
    for kind, lr, lc, ll in slots:
        if 'C' in TYPES[int(kind)]:
            big = max(big, 10 ** lc)
    return big
