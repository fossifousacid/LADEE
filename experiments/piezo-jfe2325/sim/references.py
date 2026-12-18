"""Hand-drawn reference topologies (topologies/t*.cir) in slot form, for seeding a study.

REFERENCES[core][name] -> Dakota variables. Values are the netlists' own
defaults; every slot not listed is open.
"""
import math
import cores, slots

T = {n: i for i, n in enumerate(slots.TYPES)}
lg = math.log10


def _design(core, extra, **placed):
    v = {}
    for s in cores.CORES[core]['slots']:
        v.update({f'{s}_t': 0, f'{s}_r': 3.0, f'{s}_c': -9.0, f'{s}_l': -3.0})
    for s, (kind, r, c, l) in placed.items():
        v.update({f'{s}_t': T[kind], f'{s}_r': lg(r) if r else 3.0, f'{s}_c': lg(c) if c else -9.0,
                  f'{s}_l': lg(l) if l else -3.0})
    v.update(extra)
    return v


def slot(kind, r=None, c=None, l=None):
    return kind, r, c, l


REFERENCES = {
    'se': {
        # T3: common source, JFET-JFET cascode with J2's gate bootstrapped to J1's source, op-amp follower
        't3': _design('se', {'stack': 2, 'pol': 0, 'vref': 0.5},
                      g0=slot('R', r=100e6), s0=slot('R', r=820), g2vp=slot('R', r=1e6),
                      g2s=slot('R||C', r=187e3, c=1e-6), dvp=slot('R', r=18e3), da=slot('C', c=1e-6),
                      ar=slot('R', r=1e6), on=slot('short')),
        # T5: single-ended charge amp, J1 || J2, lag-lead at the drain, CF || RF from OUT to the gates
        't5': _design('se', {'stack': 1, 'pol': 0, 'vref': 3.0},
                      s0=slot('R||C', r=400, c=47e-6), dvp=slot('R', r=30e3), d0=slot('R+C', r=1.6e3, c=2e-9),
                      da=slot('short'), rn=slot('short'), og=slot('R||C', r=1e9, c=100e-12)),
        # (T5's lag-lead went from the drain to +18 V; d0 puts it to ground, the same at AC)
    },
    'diff': {
        # T2: JFET composite INA, feedback into the sources
        't2': _design('diff', {'pol': 1, 'outmode': 0, 'log_k3': 0.0, 'vref': 3.0, 'bjt': 0},
                      dvp=slot('R', r=60e3), da=slot('short'), rn=slot('short'), od=slot('C', c=22e-12),
                      os=slot('R', r=1e3), ss=slot('R', r=222), g0=slot('R', r=100e6)),
    },
}
