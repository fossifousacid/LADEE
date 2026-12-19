"""Search spaces: fixed active devices ("cores") plus passive slots.

A core fixes what the JFE2325 and OPA1692s are and how their pins meet the
slot nodes. Dakota then picks, per slot, what goes there (sim/slots.py) and
a few discrete wiring choices. Every circuit sits in the same bench: floating
piezo (EMF in series with CP between PZP and PZN), hum through 1 pF into each
piezo terminal, +-18 V rails, load RL || CL on OUT.

Core DIFF  - piezo across the two gates, mirrored halves (both halves take
             the same slot values). Per half: JFET (G, S, D), op amp with
             input A (from the drain through a slot) and input N; optional
             BC847C cascode (bjt=1) between the JFET drain (E) and D, base B.
Core SE    - piezo between J1's gate and source. 'stack' picks the input stack:
             J1 alone, J1 || J2, J2 cascode on J1, J2 current-source load,
             BC847C cascode on J1, or BC847C cascode on J1 || J2.
"""
import slots as S

REF_TOTAL = 120e3   # REF divider: RR1 + RR2, with 10 uF on REF


def _side(x, g):
    """DIFF slots for half x (gate node g). Same value names on both halves."""
    G, Sx, D, O, A, N = g, f'S{x}', f'D{x}', f'O{x}', f'A{x}', f'N{x}'
    return [('dvp', D, 'VP'), ('d0', D, '0'), ('s0', Sx, '0'), ('svn', Sx, 'VN'),
            ('gs', G, Sx), ('g0', G, '0'), ('og', O, G), ('os', O, Sx), ('od', O, D),
            ('da', D, A), ('ar', A, 'REF'), ('on', O, N), ('rn', 'REF', N), ('n0', N, '0')]


BASE_SLOTS = ('bvp', 'bs', 'b0')     # BJT cascode base: to +18 V, to the JFET source, to ground


def _base(b, src):
    return [('bvp', b, 'VP'), ('bs', b, src), ('b0', b, '0')]


CORES = {
    'diff': {
        'slots': [s for s, _, _ in _side(1, 'PZP')] + list(BASE_SLOTS) + ['ss', 'dd', 'gg'],
        # discrete: op-amp polarity (0: drain side on IN+, 1: on IN-),
        #           output (0: difference amp U3 of O1, O2; 1: O1 alone), BC847C cascode
        'discrete': {'pol': [0, 1], 'outmode': [0, 1], 'bjt': [0, 1]},
        # continuous: REF voltage (V), U3 gain
        'continuous': {'vref': (0.5, 17.5), 'log_k3': (-1.0, 1.0)},
    },
    'se': {
        'slots': ['dvp', 'd0', 's0', 'svn', 'gs', 'g0', 'og', 'os', 'od', 'da', 'ar', 'on', 'rn', 'n0',
                  'g2vp', 'g2s', 'g2d', 'g20', 'd1vp'] + list(BASE_SLOTS),
        'discrete': {'pol': [0, 1], 'stack': list(range(6))},   # see SE_STACKS
        'continuous': {'vref': (0.5, 17.5)},
    },
}


# SE input stack: (what J2 does, BC847C cascode on top)
SE_STACKS = {0: ('none', False), 1: ('parallel', False), 2: ('cascode', False),
             3: ('load', False), 4: ('none', True), 5: ('parallel', True)}


def slot_vars(v, name):
    return (v[f'{name}_t'], v[f'{name}_r'], v[f'{name}_c'], v[f'{name}_l'])


def _opamp(ref, a, n, out, pol):
    plus, minus = (a, n) if int(pol) == 0 else (n, a)
    return f'X{ref} {plus} {minus} VP VN {out} OPA1692'


def _ref(vref):
    r2 = REF_TOTAL * vref / 18.0
    return [f'RR1 VP REF {REF_TOTAL - r2:.6g}', f'RR2 REF 0 {r2:.6g}', 'CR REF 0 10u']


def circuit(core, v):
    """Netlist body (devices + slots) and facts about it, from Dakota variables v."""
    out, used = [], []
    out += _ref(v['vref'])
    if core == 'diff':
        bjt = int(v['bjt'])
        bjts = []
        for x, g in ((1, 'PZP'), (2, 'PZN')):
            jd = f'E{x}' if bjt else f'D{x}'
            out.append(f'XJ{x} {g} S{x} {jd} JFE2325')
            if bjt:
                out.append(f'Q{x} D{x} B{x} E{x} DI_BC847C')
                bjts.append((f'B{x}', f'D{x}', f'E{x}'))
                for name, n1, n2 in _base(f'B{x}', f'S{x}'):
                    sv = slot_vars(v, name)
                    out += S.lines(f'{name}{x}', n1, n2, *sv)
                    used.append(sv)
            out.append(_opamp(f'U{x}', f'A{x}', f'N{x}', f'O{x}', v['pol']))
            for name, n1, n2 in _side(x, g):
                sv = slot_vars(v, name)
                out += S.lines(f'{name}{x}', n1, n2, *sv)
                used.append(sv)
        for name, n1, n2 in (('ss', 'S1', 'S2'), ('dd', 'D1', 'D2'), ('gg', 'PZP', 'PZN')):
            sv = slot_vars(v, name)
            out += S.lines(name, n1, n2, *sv)
            used.append(sv)
        if int(v['outmode']) == 0:
            k3 = 10 ** v['log_k3']
            out += ['XU3 P3 N3 VP VN OUT OPA1692', 'RA3 O2 N3 2k', f'RB3 OUT N3 {2e3 * k3:.6g}',
                    'RC3 O1 P3 2k', f'RD3 P3 0 {2e3 * k3:.6g}']
            opamps = 3
        else:
            out.append('ROUT O1 OUT 1m')
            opamps = 2
        jfets = [('PZP', 'S1', f'E1' if bjt else 'D1'), ('PZN', 'S2', f'E2' if bjt else 'D2')]
    elif core == 'se':
        j2, bjt = SE_STACKS[int(v['stack'])]
        do = 'DO'                       # node the op amp sees: top of the stack
        mid = 'M' if bjt or j2 == 'cascode' else None   # cascode's middle node
        d1 = mid or do                  # J1's drain
        out.append(f'XJ1 PZP PZN {d1} JFE2325')
        jfets = [('PZP', 'PZN', d1)]
        if j2 == 'parallel':
            out.append(f'XJ2 PZP PZN {d1} JFE2325')
            jfets.append(('PZP', 'PZN', d1))
        elif j2 == 'cascode':
            out.append(f'XJ2 G2 {mid} {do} JFE2325')
            jfets.append(('G2', mid, do))
        elif j2 == 'load':
            out.append(f'XJ2 G2 {d1} VP JFE2325')
            jfets.append(('G2', d1, 'VP'))
        bjts = []
        if bjt:
            out.append(f'Q1 {do} B {mid} DI_BC847C')
            bjts = [('B', do, mid)]
        out.append(_opamp('U1', 'A', 'N', 'OUT', v['pol']))
        nodes = {'dvp': (do, 'VP'), 'd0': (do, '0'), 's0': ('PZN', '0'), 'svn': ('PZN', 'VN'),
                 'gs': ('PZP', 'PZN'), 'g0': ('PZP', '0'), 'og': ('OUT', 'PZP'), 'os': ('OUT', 'PZN'),
                 'od': ('OUT', do), 'da': (do, 'A'), 'ar': ('A', 'REF'), 'on': ('OUT', 'N'),
                 'rn': ('REF', 'N'), 'n0': ('N', '0'),
                 'g2vp': ('G2', 'VP'), 'g2s': ('G2', 'PZN'), 'g2d': ('G2', d1), 'g20': ('G2', '0'),
                 'd1vp': (mid, 'VP'), 'bvp': ('B', 'VP'), 'bs': ('B', 'PZN'), 'b0': ('B', '0')}
        for name in CORES['se']['slots']:
            if name.startswith('g2') and j2 not in ('cascode', 'load'):
                continue                      # J2 has no gate node of its own
            if name == 'd1vp' and not mid:
                continue                      # a cascode's middle node only
            if name in BASE_SLOTS and not bjt:
                continue
            sv = slot_vars(v, name)
            out += S.lines(name, *nodes[name], *sv)
            used.append(sv)
        opamps = 1
    else:
        raise ValueError(core)
    inputs = ([('A1', 'N1'), ('A2', 'N2')] + ([('P3', 'N3')] if opamps == 3 else [])) if core == 'diff' else [('A', 'N')]
    return out, {'jfets': jfets, 'bjts': bjts, 'opamps': opamps, 'opamp_inputs': inputs, 'parts': sum(S.parts(s[0]) for s in used),
                 'largest_c': S.largest_c(used)}
