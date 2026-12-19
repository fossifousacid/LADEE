"""Structure layer: which slot types make sense where, and which topologies can work at all.

A topology is the discrete part of a design: the core's discrete choices plus a
type for every slot. Every slot has a role; a role allows a few types and sets
the value ranges the sizing layer (size.py) searches. rules() rejects
topologies that cannot work, by netlist inspection only, before anything is
simulated. Slots a topology does not use are forced open, so each topology has
one canonical form.
"""
import random
import cores

DC = {'short', 'R', 'L', 'R||C', 'R||L', 'L||C', 'R+L'}    # types that pass DC

ROLE_TYPES = {
    'load':   ['open', 'R', 'L', 'R||C'],                   # to +18 V
    'shunt':  ['open', 'R', 'C', 'R||C', 'R+C'],            # to ground or -18 V
    'bias':   ['open', 'R', 'R||C'],                         # gate / base bias
    'couple': ['short', 'C', 'R'],                           # drain into the op amp
    'ref':    ['open', 'short', 'R'],                        # op-amp inputs to REF
    'fb':     ['open', 'short', 'R', 'C', 'R||C', 'R+C'],   # from the op-amp output
    'tie':    ['open', 'R', 'C', 'R||C'],                    # between two signal nodes
    'gate':   ['open', 'C'],                                 # touches a JFET gate: no resistors (SPEC.md)
}
# log10 ranges per role: (R, C, L)
ROLE_RANGES = {
    'load':   ((3, 6), (-12, -8), (-3, 0)),
    'shunt':  ((1, 7), (-11, -4.33), (-6, 0)),
    'bias':   ((4, 9), (-9, -5), (-6, 0)),
    'couple': ((3, 6), (-8, -4.33), (-6, 0)),
    'ref':    ((3, 7), (-12, -6), (-6, 0)),
    'fb':     ((1, 9), (-12, -8), (-6, 0)),
    'tie':    ((1, 9), (-12, -6), (-6, 0)),
    'gate':   ((1, 9), (-12, -8), (-6, 0)),
}
ROLES = {
    'dvp': 'load', 'd1vp': 'load', 'g2vp': 'bias', 'bvp': 'bias',
    'd0': 'shunt', 's0': 'shunt', 'svn': 'shunt', 'n0': 'shunt', 'g20': 'bias', 'b0': 'bias', 'g0': 'gate',
    'da': 'couple', 'ar': 'ref', 'rn': 'ref',
    'og': 'gate', 'os': 'fb', 'od': 'fb', 'on': 'fb',
    'gs': 'gate', 'g2s': 'tie', 'g2d': 'tie', 'bs': 'tie', 'ss': 'tie', 'dd': 'tie', 'gg': 'gate',
}
DISCRETE = {'se': {'pol': [0, 1], 'stack': list(range(6))},
            'diff': {'pol': [0, 1], 'outmode': [0, 1], 'bjt': [0, 1]}}


def used_slots(core, disc):
    """Slots that exist in the circuit for these discrete choices."""
    slots = list(cores.CORES[core]['slots'])
    if core == 'se':
        j2, bjt = cores.SE_STACKS[disc['stack']]
        slots = [s for s in slots if not (s.startswith('g2') and j2 not in ('cascode', 'load'))
                 and not (s == 'd1vp' and not (bjt or j2 == 'cascode'))
                 and not (s in cores.BASE_SLOTS and not bjt)]
    else:
        slots = [s for s in slots if not (s in cores.BASE_SLOTS and not disc['bjt'])]
    return slots


def rules(core, disc, types):
    """Reasons this topology cannot work (empty list: worth sizing)."""
    dc = lambda *ss: any(types.get(s) in DC for s in ss)
    why = []
    if not dc('s0', 'svn', 'os'):
        why.append('no DC path out of the JFET source')
    supplied = dc('dvp', 'od') or (core == 'se' and cores.SE_STACKS[disc['stack']][0] == 'load')
    if not supplied:
        why.append('nothing supplies the drain')
    if not dc('da', 'ar'):
        why.append('op-amp input A floats')
    if not dc('on', 'rn', 'n0'):
        why.append('op-amp input N floats')
    if not dc('og', 'os', 'od', 'on'):
        why.append('no DC feedback around the op amp')
    if 'g2vp' in types and not dc('g2vp', 'g2s', 'g2d', 'g20'):
        why.append("J2's gate floats")
    if 'bvp' in types and not dc('bvp'):
        why.append('nothing supplies the BJT base')
    if types.get('da') == 'short' and types.get('ar') == 'short':
        why.append('drain shorted to REF')
    if types.get('on') == 'short' and types.get('rn') == 'short':
        why.append('output shorted to REF')
    return why


def sample(core, rnd):
    """A random valid topology: (discrete choices, slot types)."""
    while True:
        disc = {k: rnd.choice(v) for k, v in DISCRETE[core].items()}
        types = {s: rnd.choice(ROLE_TYPES[ROLES[s]]) for s in used_slots(core, disc)}
        if not rules(core, disc, types):
            return disc, types


def key(core, disc, types):
    """Canonical identity of a topology."""
    return core + '|' + ','.join(f'{k}={disc[k]}' for k in sorted(disc)) + '|' + \
        ','.join(f'{s}={t}' for s, t in sorted(types.items()) if t != 'open')
