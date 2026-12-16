"""The preamp circuits as netlists, written from one design dict and one
process/sample dict, so every simulation uses the same circuit text.

Four topologies (design key 'topo'), each a "superstructure": a skeleton I
chose plus optional branches whose values the optimizer picks, down to
"absent" (an optional capacitor under CMIN, or an optional resistor of 0 or
over RMAX, is left out of the netlist). The drawings are made by
scripts/draw_schematic.py and checked against this file by scripts/schematic.py.

Common to all four:
  Piezo (floating) between the two JFET gates G1 and G2. No resistor at either
  gate: each gate floats to where the currents into it balance. In the TI
  model the drain-gate leakage rises steeply with VDS (1e14 ohm at 0.1 V to
  20 Mohm at 14 V), against the gate-source junction. So the gate settles a
  little forward of the source.
  Drain rail VX: divider RX from +18 V, RY to ground, CX to ground.
  Optional CG from each gate to ground. Output: RISO, then the load.
  One OPA1692: op amp A (output AO) and op amp B (output BO); stability is
  checked at both outputs.

topo 1, differential composite, feedback to both sources:
  J1, J2 common-source, drains RD to VX, sources RS to tail T, RT to -18 V.
  A: differential transimpedance on the drain currents, D1 -> CIN -> A+,
  D2 -> CIN -> A-, A- -> (RZ || CC) -> AO, A+ -> (RZ || CC) -> ground.
  B: unity inverter of AO (RI, RI). Feedback AO -> RF -> S2, BO -> RF -> S1.
  Gain = (RF + RS) / (2 RS). Output from AO.
  Optional: CFF across each RF; CDS drain-source on each JFET; CDD drain to
  drain; CGX from AO to G1 and BO to G2; Zobel RC at the output; RC tail to
  ground; CB across the inverter's feedback resistor.
topo 2, single-loop composite plus a gain stage:
  Front end as topo 1, but feedback only AO -> RF -> S2; S1 -> RF -> ground.
  B: non-inverting gain stage on AO, RG2 from BO to B-, RG1 from B- to
  ground through CGB (CGB absent: RG1 straight to ground). Output from BO.
  Optional: CFF across RF2; CDS; CDD; CGX AO to G1; CBF across RG2; Zobel.
topo 3, JFET source followers into a two-op-amp instrumentation amplifier:
  J1, J2 followers: drains RD to VX, sources RSG to ground (and optional
  RSE to -18 V). Each source -> CIN -> P (RZ to ground).
  A: P1 at A+, A- (N1): RA1 = RN to ground, RA2 = RK to AO.
  B: P2 at B+, B- (N2): RB1 = RK from AO, RB2 = RN to BO.
  Gain (in-amp) = 1 + RN/RK (+ 2 RN/RGN with the optional RGN, N1 to N2).
  CC across RA1 and RB2. Output from BO.
  Optional: RSE; RGN and CGN between N1 and N2; CBS source to drain on each
  JFET (drain bootstrap); CSS source to source; CGX BO to G1; Zobel.
topo 4, degenerated JFET pair into an op-amp difference amplifier, no loop
  around the JFETs:
  J1, J2 common-source, drains RD to VX, sources RS to T, RT to ground
  (optional RTE to -18 V). D1 -> CIN -> RIN -> A+ (RFB || CC to ground),
  D2 -> CIN -> RIN -> A- (RFB || CC to AO). B: gain stage as topo 2.
  Optional: RTE; CDS; CDD; RC tail to ground; CBF across RG2; Zobel.

topo 5, topo 1 cascoded: J1, J2 drains go to C1, C2, the sources of
  cascode JFETs J3, J4 (a second JFE2325; ASSUMPTION: same process corner as
  the pair), whose drains are D1, D2. Cascode gates VG3 from a divider RCA
  (from VX) / RCB (to ground), CCG to ground; optional CBT from the tail T to
  VG3 (bootstraps the cascode gates). Optional CFF, CDD, CGX, Zobel as topo 1.
topo 6, topo 3 with each follower's drain bootstrapped by a cascode JFET:
  J1 drain C1 = source of J3, J3 drain D1 (RD to VX). J3's gate GB1 sits on
  the follower's source plus an offset: RBA from VX to GB1, RBB from GB1 to
  S1, CBG across RBB. So J1's VDS stays constant. Optional as topo 3 but CBS.
topo 7, current mode: drains held at op-amp virtual grounds (A- = D1,
  B- = D2, both + inputs grounded). RD from VX feeds each drain's DC
  current. A: RFA from D1 to AO (|| CC). B: RFA from AO to D2, RFB from D2
  to BO (|| CC), so BO = RFB (I2 - I1). Sources RS to T, RT to a negative
  rail VN (divider RNA from -18 V, RNB to ground, CN). Output from BO.
  Optional: global feedback RFG (AO to S1, BO to S2) with CFG across it; CDD;
  Zobel.
topo 8, topo 2's front end with a common-mode bootstrap: op amp B follows
  the tail T (the sources' common mode) and drives the drain rail VX through
  RBX and CBX; CX optional. Output from AO.
  Optional: CX; CFF across RF2; CDS; CDD; CGX AO to G1; Zobel.
topo 9, differential charge amplifier: topo 1 with feedback capacitors CGF
  from AO to G1 and BO to G2, the resistors RF to the sources optional (RFO),
  and RT from the tail to ground. Optional: RFO, CFF, CDS, CDD, Zobel.

All values chosen by me (not by SPEC.md) are design variables or are marked
ASSUMPTION below.
"""
import os
import math

MODELS = None  # set by sim.py to the models directory

# ---- design defaults (hand-picked starting points; every value is mine) ----
DEFAULT = {   # topo 1 (the first circuit); keys of the optional branches at 0 = absent
    'topo': 1,
    'rs': 47.0,       # source resistor to tail, each side (ohm)
    'rf': 893.0,      # feedback resistor to each source (ohm)
    'rt': 1e6,        # tail resistor to -18 V (large: the JFET DC current returns through RF)
    'rd': 2.2e3,      # drain resistor to the drain rail VX
    'rx': 3.3e3,      # drain rail divider, top (from +18 V)
    'ry': 2.2e3,      # drain rail divider, bottom (to ground)
    'cx': 47e-6,      # drain rail decoupling (electrolytic)
    'cin': 100e-9,    # drain to op-amp coupling (film)
    'rz': 1e6,        # op-amp A DC feedback resistor (both sides)
    'cc': 5e-12,      # op-amp A compensation (C0G, both sides)
    'ri': 2.2e3,      # inverter resistors (op amp B)
    'riso': 100.0,    # output isolation resistor
    'cg': 47e-12,     # gate to ground (C0G), each gate; 0 = none
    'cb': 0.0,        # inverter feedback capacitor across RI2 (C0G); 0 = none
    'rng': 0.0, 'cng': 0.0,   # inverter noise-gain network (unused by the studies)
    'cff': 0.0,       # across each RF (C0G)
    'cds': 0.0,       # drain to source, each JFET (C0G)
    'cdd': 0.0,       # drain to drain (C0G)
    'cgx': 0.0,       # op-amp output to the gate on the other side (C0G)
    'rzob': 0.0, 'czob': 0.0,  # output Zobel: resistor, capacitor (film)
    'rtl': 0.0, 'ctl': 0.0,    # tail to ground: resistor, capacitor (electrolytic)
}
DEFAULT_T2 = {
    'topo': 2, 'rs': 47.0, 'rf': 470.0, 'rt': 1e6, 'rd': 2.2e3, 'rx': 3.3e3, 'ry': 2.2e3, 'cx': 47e-6,
    'cin': 100e-9, 'rz': 1e6, 'cc': 47e-12, 'riso': 100.0, 'cg': 47e-12,
    'rg1': 1e3, 'rg2': 2e3,   # op amp B gain resistors (gain 1 + rg2/rg1)
    'cgb': 0.0,               # in series with RG1 to ground (electrolytic); 0 = RG1 straight to ground
    'cff': 0.0, 'cds': 0.0, 'cdd': 0.0, 'cgx': 0.0, 'cbf': 0.0, 'rzob': 0.0, 'czob': 0.0,
}
DEFAULT_T3 = {
    'topo': 3, 'rd': 100.0, 'rx': 3.3e3, 'ry': 2.2e3, 'cx': 47e-6,
    'rsg': 2e3,       # follower source resistor to ground
    'rse': 0.0,       # follower source resistor to -18 V; 0 = none
    'cin': 1e-6, 'rz': 1e6, 'cg': 47e-12,
    'rk': 1e3,        # in-amp RA2 = RB1
    'rn': 10e3,       # in-amp RA1 = RB2 (gain 1 + rn/rk)
    'cc': 10e-12,     # across RA1 and RB2 (C0G)
    'rgn': 0.0, 'cgn': 0.0, 'cbs': 0.0, 'css': 0.0, 'cgx': 0.0, 'rzob': 0.0, 'czob': 0.0,
    'riso': 100.0,
}
DEFAULT_T4 = {
    'topo': 4, 'rs': 100.0, 'rd': 4.7e3, 'rt': 1e3, 'rte': 0.0, 'rx': 3.3e3, 'ry': 2.2e3, 'cx': 47e-6,
    'cin': 1e-6, 'rin': 1e3, 'rfb': 2e3, 'cc': 22e-12, 'cg': 47e-12,
    'rg1': 1e3, 'rg2': 1e3, 'cgb': 0.0, 'riso': 100.0,
    'cds': 0.0, 'cdd': 0.0, 'rtl': 0.0, 'ctl': 0.0, 'cbf': 0.0, 'rzob': 0.0, 'czob': 0.0,
}
DEFAULT_T5 = dict(DEFAULT, topo=5, rs=47.0, rf=887.0, cc=47e-12, ri=1e3,
                  rca=10e3, rcb=5.1e3,  # cascode gate divider (from VX, to ground)
                  ccg=1e-6,             # cascode gate decoupling (film)
                  cbt=0.0)              # tail to cascode gates (film); 0 = none
for _k in ('rng', 'cng', 'cds', 'rtl', 'ctl'):
    DEFAULT_T5.pop(_k)
DEFAULT_T5['rcb'] = 6.8e3
DEFAULT_T6 = dict(DEFAULT_T3, topo=6, rd=1e3,
                  rba=10e3, rbb=3.3e3,  # bootstrap divider: VX to GB, GB to the source
                  cbg=1e-6)             # across RBB (film)
DEFAULT_T6.pop('cbs')
DEFAULT_T7 = {
    'topo': 7, 'rs': 47.0, 'rt': 100.0, 'rd': 18e3, 'rx': 3.3e3, 'ry': 2.2e3, 'cx': 47e-6,
    'rna': 4.7e3, 'rnb': 1e3,   # negative rail VN: divider from -18 V
    'cn': 47e-6,                # VN decoupling (electrolytic)
    'rfa': 4.7e3, 'rfb': 15e3,  # transimpedances
    'cc': 22e-12, 'riso': 100.0, 'cg': 47e-12,
    'rfg': 0.0, 'cfg': 0.0,     # optional global feedback to the sources
    'rzob': 0.0, 'czob': 0.0,
}
DEFAULT_T8 = dict(DEFAULT_T2, topo=8, rbx=100.0, cbx=10e-6, cx=0.0)
for _k in ('rg1', 'rg2', 'cgb', 'cbf'):
    DEFAULT_T8.pop(_k)
DEFAULT_T9 = dict(DEFAULT, topo=9, rt=1e3, rfo=0.0, cgf=100e-12, cc=47e-12, ri=1e3)
for _k in ('rng', 'cng', 'cgx', 'rtl', 'ctl', 'rf'):
    DEFAULT_T9.pop(_k)
# hybrid cascodes (vendor models, see models/vendor/README.md)
DEFAULT_T10 = dict(DEFAULT_T5, topo=10, rcb=10e3)          # BC847C cascode on topo 5
DEFAULT_T11 = dict(DEFAULT_T5, topo=11, rca=2.2e3, rcb=10e3)  # 2N7002 cascode on topo 5
DEFAULT_T12 = dict(DEFAULT_T6, topo=12, rbb=6.8e3)          # BC847C cascode on topo 6
DEFAULTS = {1: DEFAULT, 2: DEFAULT_T2, 3: DEFAULT_T3, 4: DEFAULT_T4, 5: DEFAULT_T5, 6: DEFAULT_T6,
            7: DEFAULT_T7, 8: DEFAULT_T8, 9: DEFAULT_T9, 10: DEFAULT_T10, 11: DEFAULT_T11, 12: DEFAULT_T12}
# the cascode device of each cascoded topology
CASCODE = {5: 'jfet', 6: 'jfet', 10: 'bjt', 11: 'mos', 12: 'bjt'}
# the skeleton each hybrid topology shares (netlist, node lists)
BASE = {10: 5, 11: 5, 12: 6}
ALL_KEYS = sorted(set().union(*DEFAULTS.values()))
TOPO_NAMES = {1: 'differential composite, feedback to both sources',
              2: 'single-loop composite plus a gain stage',
              3: 'JFET followers into a two-op-amp in-amp',
              4: 'degenerated JFET pair into a difference amp',
              5: 'differential composite, cascoded',
              6: 'cascode-bootstrapped followers into an in-amp',
              7: 'current mode, drains at op-amp virtual grounds',
              8: 'single-loop composite with a common-mode bootstrap',
              9: 'differential charge amplifier',
              10: 'differential composite, BC847C cascode',
              11: 'differential composite, 2N7002 cascode',
              12: 'bootstrapped followers, BC847C cascode'}
# optional parts: a capacitor under CMIN is absent (the board's pads already
# add about 0.3 pF), a resistor of 0 or over RMAX is absent. ASSUMPTION.
CMIN = 0.5e-12
RMAX = 1e9
OPT_C = ('cg', 'cb', 'cff', 'cds', 'cdd', 'cgx', 'czob', 'ctl', 'cgb', 'cbf', 'cgn', 'cbs', 'css', 'cng',
         'cbt', 'cfg')
OPT_R = ('rse', 'rgn', 'rte', 'rzob', 'rtl', 'rng', 'rfg', 'rfo')
# operating-point nodes (sim.solve_op): every node, and the ones the op amps
# set; the op-amp input nodes; the range searched for each gate's balance (V)
_OPN = {
    1: 'G1 G2 S1 S2 D1 D2 T VX AO BO AP AM BM OUT AOF BOF PZP PZN VCC VEE',
    2: 'G1 G2 S1 S2 D1 D2 T VX AO BO AP AM BM BG OUT AOF PZP PZN VCC VEE',
    3: 'G1 G2 S1 S2 D1 D2 VX P1 P2 N1 N2 AO BO OUT PZP PZN VCC VEE',
    4: 'G1 G2 S1 S2 D1 D2 T VX Q1 Q2 AP AM AO BM BG BO OUT PZP PZN VCC VEE',
    5: 'G1 G2 S1 S2 C1 C2 D1 D2 VG3 T VX AO BO AP AM BM OUT AOF BOF PZP PZN VCC VEE',
    6: 'G1 G2 S1 S2 C1 C2 GB1 GB2 D1 D2 VX P1 P2 N1 N2 AO BO OUT PZP PZN VCC VEE',
    7: 'G1 G2 S1 S2 D1 D2 T VN VX AO BO OUT PZP PZN VCC VEE',
    8: 'G1 G2 S1 S2 D1 D2 T VX AO BO AP AM OUT AOF PZP PZN VCC VEE',
    9: 'G1 G2 S1 S2 D1 D2 T VX AO BO AP AM BM OUT AOF BOF PZP PZN VCC VEE',
}
_SIDE = {1: 'AO BO AP AM BM AOF BOF OUT', 2: 'AO BO AP AM BM BG AOF OUT', 3: 'AO BO P1 P2 N1 N2 OUT',
         4: 'AO BO Q1 Q2 AP AM BM BG OUT', 5: 'AO BO AP AM BM AOF BOF OUT', 6: 'AO BO P1 P2 N1 N2 OUT',
         7: 'AO BO D1 D2 OUT', 8: 'AO BO AP AM AOF OUT', 9: 'AO BO AP AM BM AOF BOF OUT'}
OPAMP_INPUTS = {1: ('AP', 'AM'), 2: ('AP', 'AM'), 3: ('N1', 'N2'), 4: ('AP', 'AM'), 5: ('AP', 'AM'),
                6: ('N1', 'N2'), 7: ('D1', 'D2'), 8: ('AP', 'AM'), 9: ('AP', 'AM')}
GATE_RANGE = {1: (-0.5, 2.5), 2: (-0.5, 2.5), 3: (-3.0, 6.0), 4: (-1.0, 6.0), 5: (-0.5, 2.5),
              6: (-3.0, 6.0), 7: (-6.0, 1.0), 8: (-0.5, 2.5), 9: (-1.0, 6.0)}
# JFETs: (gate, source, drain, process side) for the VDS checks
JFETS = {t: (('G1', 'S1', 'D1', '1'), ('G2', 'S2', 'D2', '2')) for t in (1, 2, 3, 4, 7, 8, 9)}
JFETS[5] = (('G1', 'S1', 'C1', '1'), ('G2', 'S2', 'C2', '2'), ('VG3', 'C1', 'D1', '1'), ('VG3', 'C2', 'D2', '2'))
JFETS[6] = (('G1', 'S1', 'C1', '1'), ('G2', 'S2', 'C2', '2'), ('GB1', 'C1', 'D1', '1'), ('GB2', 'C2', 'D2', '2'))
# topologies whose op amps hold a JFET-network node at DC (topo 7: the
# drains): there the split operating-point search uses ideal op amps
# (VCVS, gain 1e6) instead of output sources
IDEAL_SPLIT = (7,)


for _t, _b in BASE.items():
    _OPN[_t], _SIDE[_t], OPAMP_INPUTS[_t], GATE_RANGE[_t] = _OPN[_b], _SIDE[_b], OPAMP_INPUTS[_b], GATE_RANGE[_b]

JFETS[10] = JFETS[11] = (('G1', 'S1', 'C1', '1'), ('G2', 'S2', 'C2', '2'))
JFETS[12] = JFETS[10]
# cascode transistors that are not JFETs: (kind, control node, emitter or
# source, collector or drain) for the headroom check (sim.m_op)
CASC_OTHER = {10: (('bjt', 'VG3', 'C1', 'D1'), ('bjt', 'VG3', 'C2', 'D2')),
              11: (('mos', 'VG3', 'C1', 'D1'), ('mos', 'VG3', 'C2', 'D2')),
              12: (('bjt', 'GB1', 'C1', 'D1'), ('bjt', 'GB2', 'C2', 'D2'))}


def op_nodes(d):
    v = normalize(d)
    n = _OPN[v['topo']].split()
    if v['topo'] == 9 and not v.get('rfo'):
        n = [x for x in n if x not in ('AOF', 'BOF')]
    return tuple(n)


def op_side(d):
    v = normalize(d)
    n = _SIDE[v['topo']].split()
    if v['topo'] == 9 and not v.get('rfo'):
        n = [x for x in n if x not in ('AOF', 'BOF')]
    return tuple(n)


def topo_of(d):
    return int(round(d.get('topo', 1)))


def normalize(d):
    """The design with its topology's defaults filled in and every optional
    part below its threshold set to 0 (absent)."""
    t = topo_of(d)
    v = dict(DEFAULTS[t]); v.update({k: x for k, x in d.items() if k in ALL_KEYS})
    v['topo'] = t
    for k in OPT_C:
        if k in v and v[k] < CMIN:
            v[k] = 0.0
    for k in OPT_R:
        if k in v and not (0 < v[k] <= RMAX):
            v[k] = 0.0
    return v


# ---- tolerance classes (ASSUMPTION: which parts need thin film) -------------
# SPEC.md: resistors 5 % by default, 1 % or better where thin film is needed,
# C0G 5 %, film 10 %, electrolytic 20 %.  Treated as +-3 sigma in Monte Carlo.
TOL = {
    'rs': 0.001, 'rf': 0.001, 'ri': 0.001,   # set the gain and the DM/CM balance: 0.1 % thin film
    'rd': 0.001, 'rz': 0.01,                 # set the CM rejection of op amp A
    'rt': 0.05, 'riso': 0.05, 'rx': 0.05, 'ry': 0.05, 'cx': 0.20,
    'cin': 0.10, 'cc': 0.05, 'cg': 0.05, 'cb': 0.05, 'rng': 0.05, 'cng': 0.05,
    'cdec_e': 0.20, 'cdec_c': 0.10,
    # added with the topology study (same classes: C0G 5 %, film 10 %,
    # electrolytic 20 %, thin film 0.1 % where it sets gain or balance)
    'cff': 0.05, 'cds': 0.05, 'cdd': 0.05, 'cgx': 0.05, 'cbf': 0.05, 'cgn': 0.05, 'css': 0.05,
    'rzob': 0.05, 'czob': 0.10, 'rtl': 0.05, 'ctl': 0.20, 'cgb': 0.20, 'cbs': 0.10,
    'rg1': 0.001, 'rg2': 0.001, 'rk': 0.001, 'rn': 0.001, 'rgn': 0.001, 'rin': 0.001, 'rfb': 0.001,
    'rsg': 0.001, 'rse': 0.01, 'rte': 0.05,
    'rca': 0.05, 'rcb': 0.05, 'ccg': 0.10, 'cbt': 0.10, 'rba': 0.05, 'rbb': 0.05, 'cbg': 0.10,
    'rna': 0.05, 'rnb': 0.05, 'cn': 0.20, 'rfa': 0.001, 'rfb': 0.001, 'rfg': 0.001, 'cfg': 0.05,
    'rbx': 0.05, 'cbx': 0.10, 'rfo': 0.001, 'cgf': 0.05,
}

# ---- board parasitics (ASSUMPTION: values for a small 2-layer board) --------
PAR = {
    'lsup': 200e-9, 'rsup': 0.3,      # supply lead to the board, each rail
    'cdec_e': 10e-6, 'esr_e': 1.0, 'esl_e': 5e-9,   # bulk electrolytic per rail
    'cdec_c': 100e-9, 'esr_c': 0.03, 'esl_c': 1e-9, # ceramic at the op amp per rail
    'cpad': 0.3e-12,                  # pad/trace capacitance to ground, each gate
    'ltr': 5e-9,                      # trace inductance in the feedback paths
    'esr_film': 0.05, 'esl_film': 10e-9,
    'lout': 20e-9,                    # output trace to the load
}


def jfet_beta(idss, vp):
    """SPICE JFET: IDSS = beta * VTO^2 at VDS ~ 0; LAMBDA ignored here."""
    return idss / (vp * vp)


def _cap(name, a, b, c, esr, esl):
    """A capacitor with series ESR and ESL (board parasitics)."""
    if esr <= 0 and esl <= 0:
        return f'C{name} {a} {b} {c:.6g}\n'
    n1, n2 = f'{name}_r', f'{name}_l'
    return (f'C{name} {a} {n1} {c:.6g}\n'
            f'R{name}esr {n1} {n2} {max(esr, 1e-4):.6g}\n'
            f'L{name}esl {n2} {b} {max(esl, 1e-12):.6g}\n')


# Behavioural stand-in for one OPA1692 channel, used only where the vendor
# macromodel can't be simulated (hard clipping in the overload burst).
# ASSUMPTIONS (OPA1692 datasheet typicals, rounded): open-loop gain 120 dB,
# gain-bandwidth 10 MHz, slew rate 21 V/us, output clips at about 17.9 V on 18 V
# rails (an assumption: the vendor model can't be used for this, its output
# goes past the rails when clipped, see sim.validate_opbeh), output resistance 10 ohm, quiescent current 3.2 mA as a
# resistor between the rails. Not modelled: noise, input capacitance, output
# current limit, rail current that follows the load current.
OPBEH = '''.subckt OPBEH inp inn vcc vee out
BG 0 n1 I = 334u*tanh(v(inp,inn)*1m/334u)
R1 n1 0 1g
C1 n1 0 15.9p
BHI hi 0 V = v(vcc) - {OPBEH_HEAD}
BLO lo 0 V = v(vee) + {OPBEH_HEAD}
DHI n1 hi DOPBEH
DLO lo n1 DOPBEH
EO o1 0 n1 0 1
RO o1 out 10
RQ vcc vee 11.25k
.model DOPBEH D(IS=1e-15 RS=1)
.ends OPBEH'''
OPBEH_HEAD = 0.7

# Cascode JFET (topologies 5, 6): JFE2325P with its drain-gate leak switch
# left out. ASSUMPTION/NOTE: a cascode's gate sits on a divider of a few
# kilohms, where the leak (under 1e-10 A) moves it by under 1 uV, and the
# switch stalls ngspice's first transient steps in the cascode. Everything
# else is the same model text as models/user/jfe2325_param.lib.
_VENDOR = {'bjt': ('bc847c_diodes.spice.txt', '.MODEL DI_BC847C', ')'),
           'mos': ('2n7002_diodes.spice.txt', '.SUBCKT N7002', '.ENDS')}
_VCACHE = {}


def vendor_model(kind):
    """The model text of a vendor file (models/vendor), from its first
    model line through its end, unchanged: the files also hold licence
    text and, in the BC847C file, a stray line ('BJTs') that ngspice would
    read as an element."""
    if kind not in _VCACHE:
        fn, start, end = _VENDOR[kind]
        base = MODELS or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'models')
        txt = open(os.path.join(base, 'vendor', fn), encoding='latin-1').read().replace('\r', '')
        i = txt.index(start)
        j = txt.index(end, i) + len(end)
        _VCACHE[kind] = txt[i:j]
    return _VCACHE[kind]


JFEC = '''.SUBCKT JFE2325C G S D beta=308u vto=-1.1
.model NJFE2325C NJF (BETA={beta} BETATCE=.5 VTO={vto} VTOTC=2.5m LAMBDA=7m RD=5 RS=4
+ M=0.33 PB=0.705 IS=5.34f CGD=300f CGS=650f AF=1 KF=40e-18 FC=0.5)
.model SGJFE2325C D Is=5e-15 Cjo=20f Rs=5 BV=5 AF=1 KF=0
J_J1   D G S   NJFE2325C
D_D3   S G     SGJFE2325C
.ENDS JFE2325C'''




class _Net:
    """Netlist lines plus the parts written (for Monte Carlo and the
    largest-capacitor check)."""

    def __init__(self, v, p, par):
        self.v, self.p, self.par = v, p, par
        self.L, self.parts, self.caps = [], {}, {}

    def m(self, inst):
        return self.p.get('m_' + inst.lower(), 1.0)

    def r(self, inst, a, b, key, scale=1.0):
        self.L.append(f'{inst} {a} {b} {self.v[key] * scale * self.m(inst):.6g}')
        self.parts[inst.lower()] = key

    def c(self, inst, a, b, key, kind='c0g'):
        """kind: c0g (ideal), film or elec (series ESR and ESL)."""
        val = self.v[key] * self.m(inst)
        par = self.par
        esr, esl = {'c0g': (0, 0), 'film': (par['esr_film'], par['esl_film']),
                    'elec': (par['esr_e'], par['esl_e'])}[kind]
        self.L.append(_cap(inst[1:], a, b, val, esr, esl).rstrip())
        self.parts[inst.lower()] = key
        self.caps[key] = self.v[key]

    def opt_c(self, inst, a, b, key, kind='c0g'):
        if self.v.get(key, 0) > 0:
            self.c(inst, a, b, key, kind)

    def opt_r(self, inst, a, b, key):
        if self.v.get(key, 0) > 0:
            self.r(inst, a, b, key)

    def zobel(self, node):
        if self.v.get('czob', 0) > 0 and self.v.get('rzob', 0) > 0:
            self.r('RZOB', node, 'ZB', 'rzob')
            self.c('CZOB', 'ZB', '0', 'czob', 'film')

    def amp(self, inst, inp, inn, out, as_src):
        if as_src is None:
            self.L.append(f'X{inst} {inp} {inn} VCC VEE {out} {self.opn}')
        elif as_src == 'ideal':   # VCVS, gain 1e6 (operating point only)
            self.L.append(f'E{inst} {out} 0 {inp} {inn} 1e6')
        else:
            self.L.append(f'V{inst} {out} 0 DC {as_src:.9g}')

    def add(self, s):
        self.L.append(s)


def netlist(d, p, *, src='', load_c=100e-12, extra='', probe=None, startup=False, opamps_as=None, jfets_as=None,
            opmodel='vendor', _net=None):
    """Return the circuit text.

    d : design dict (DEFAULTS[topo] keys; 'topo' picks the topology)
    p : process dict: idss1, idss2, vp1, vp2, cpz, and optional per-part
        multipliers m_<name> (Monte Carlo tolerances), par_scale.
    src : text that defines the piezo source between nodes PZP and PZN
          (in series with the piezo capacitance), the hum source etc.
    probe : None, 'A' or 'B': insert Tian's loop probe at that op-amp output.
    startup : rails ramp from 0 V (for the start-up transient).
    opamps_as : None, or (vao, vbo): replace both op amps by DC sources at
          those output voltages, or by ideal amplifiers where a value is
          'ideal' (used only to find the DC operating point).
    jfets_as : None, or (vs1, vs2): replace both JFETs by DC sources at those
          source voltages (likewise only for the DC operating point).
    opmodel : 'vendor' (TI macromodel) or 'behav' (OPBEH above). The vendor
          model stalls ngspice once both op amps clip inside this circuit, so
          the overload-recovery transient uses 'behav'. ASSUMPTION, see OPBEH.
    """
    v = normalize(d)
    t = BASE.get(v['topo'], v['topo'])   # hybrids share their skeleton's netlist
    cas = CASCODE.get(v['topo'])
    ps = p.get('par_scale', 1.0)
    par = {k: (x * ps if k not in ('esr_e', 'esr_c', 'rsup', 'esr_film') else x) for k, x in PAR.items()}
    N = _Net(v, p, par)
    m = N.m
    b1 = jfet_beta(p['idss1'], p['vp1'])
    b2 = jfet_beta(p['idss2'], p['vp2'])
    L = N.L
    L.append(f'.include {MODELS}/user/jfe2325_param.lib')
    L.append(f'.include {MODELS}/vendor/opa1692_ti_ngspice.lib')
    N.opn = 'OPA1692'
    if opmodel == 'behav':
        L.append(OPBEH.replace('{OPBEH_HEAD}', f'{OPBEH_HEAD:g}')); N.opn = 'OPBEH'
    # supplies with lead impedance and local decoupling
    if startup:
        L.append('VPOS vp_src 0 PWL(0 0 1m 18)')
        L.append('VNEG vn_src 0 PWL(0 0 1m -18)')
    else:
        L.append('VPOS vp_src 0 18')
        L.append('VNEG vn_src 0 -18')
    L.append(f'RSUPP vp_src vp_l {par["rsup"]}\nLSUPP vp_l VCC {par["lsup"]:.6g}')
    L.append(f'RSUPN vn_src vn_l {par["rsup"]}\nLSUPN vn_l VEE {par["lsup"]:.6g}')
    L.append(_cap('DEP', 'VCC', '0', par['cdec_e'] * m('cdec_ep'), par['esr_e'], par['esl_e']).rstrip())
    L.append(_cap('DEN', '0', 'VEE', par['cdec_e'] * m('cdec_en'), par['esr_e'], par['esl_e']).rstrip())
    L.append(_cap('DCP', 'VCC', '0', par['cdec_c'] * m('cdec_cp'), par['esr_c'], par['esl_c']).rstrip())
    L.append(_cap('DCN', '0', 'VEE', par['cdec_c'] * m('cdec_cn'), par['esr_c'], par['esl_c']).rstrip())
    N.parts.update({'cdec_ep': 'cdec_e', 'cdec_en': 'cdec_e', 'cdec_cp': 'cdec_c', 'cdec_cn': 'cdec_c'})
    N.caps.update({'cdec_e': PAR['cdec_e'], 'cdec_c': PAR['cdec_c']})
    # piezo: source text connects PZP/PZN; capacitance cpz between PZP and G1
    L.append(f'CPZ PZP G1 {p["cpz"]:.6g}')
    L.append('RPZN PZN G2 1m')
    L.append(src)
    # gate parasitics and optional gate capacitors
    L.append(f'CPAD1 G1 0 {par["cpad"]:.6g}\nCPAD2 G2 0 {par["cpad"]:.6g}')
    N.opt_c('CG1', 'G1', '0', 'cg'); N.opt_c('CG2', 'G2', '0', 'cg')
    # JFET pair (pins G S D)
    # topologies 5 and 6: the pair's drains are C1, C2, the sources of the
    # cascode JFETs J3, J4 (ASSUMPTION: same process values as the pair side)
    jd1, jd2 = ('C1', 'C2') if t in (5, 6) else ('D1', 'D2')
    cg3 = {5: ('VG3', 'VG3'), 6: ('GB1', 'GB2')}.get(t)
    if jfets_as is None:
        L.append(f'XJ1 G1 S1 {jd1} JFE2325P beta={b1:.6g} vto={-abs(p["vp1"]):.6g}')
        L.append(f'XJ2 G2 S2 {jd2} JFE2325P beta={b2:.6g} vto={-abs(p["vp2"]):.6g}')
        if cg3:
            # the node between the pair and its cascode has pad capacitance too
            L.append(f'CPADC1 C1 0 {par["cpad"]:.6g}\nCPADC2 C2 0 {par["cpad"]:.6g}')
            if cas == 'jfet':
                L.append(JFEC)
                L.append(f'XJ3 {cg3[0]} C1 D1 JFE2325C beta={b1:.6g} vto={-abs(p["vp1"]):.6g}')
                L.append(f'XJ4 {cg3[1]} C2 D2 JFE2325C beta={b2:.6g} vto={-abs(p["vp2"]):.6g}')
            elif cas == 'bjt':   # Diodes Inc. BC847C, pins C B E
                L.append(vendor_model('bjt'))
                L.append(f'Q3 D1 {cg3[0]} C1 DI_BC847C\nQ4 D2 {cg3[1]} C2 DI_BC847C')
            else:                # Diodes Inc. 2N7002, pins D G S
                L.append(vendor_model('mos'))
                L.append(f'XM3 D1 {cg3[0]} C1 N7002\nXM4 D2 {cg3[1]} C2 N7002')
    else:
        L.append(f'VJ1 S1 0 DC {jfets_as[0]:.9g}\nVJ2 S2 0 DC {jfets_as[1]:.9g}')
        # NOTE: with the JFETs out, the gates and the piezo float, joined to
        # the rest only by capacitors (and the nA-level leak RLK). ngspice
        # treats that island as singular (rshunt and gmin are under its pivot
        # tolerance) once a capacitor ties it to an op-amp output (CGX, CGF),
        # and the op-amps-alone step failed for every such design. 1 Gohm to
        # ground fixes the island's DC level; the op amps' DC state does not
        # depend on it.
        L.append('RJG1 G1 0 1e9\nRJG2 G2 0 1e9')
        if cg3:
            L.append('RJC1 C1 0 1e6\nRJC2 C2 0 1e6')
    # gate leakage (ASSUMPTION): a drain-gate conductance standing for the
    # junction leakage that sets each floating gate's DC level. p['gleak'] is
    # already scaled to the simulation temperature by sim.py.
    if p.get('gleak', 0) > 0:
        rl = 1.0 / p['gleak']
        L.append(f'RLK1 {jd1} G1 {rl:.6g}\nRLK2 {jd2} G2 {rl:.6g}')
    # gate holder (numerical aid, see sim.solve_op): from each gate to a source
    # at that gate's own balance voltage, through a 1e12 H inductor (or a
    # resistor if a number is given). At the operating point it carries only
    # the balance error (< 1e-14 A); at 1 Hz and up it is an open circuit.
    # Left out of the start-up transient.
    if p.get('hold') is not None and not startup:
        h1, h2, kind = p['hold']
        if kind == 'L':
            el = 'LHOLD{0} G{0} GH{0} 1e12'
        elif kind == 'S':
            # switched holder for transients: 1 kohm at the transient's own
            # operating point (so it lands exactly on the balance found by
            # solve_op), decaying to 1 Tohm with a 10 ns time constant
            el = 'BHOLD{0} G{0} GH{0} I = V(G{0},GH{0}) * (1e-12 + 1e-3 * exp(-time / 1e-8))'
        else:
            el = 'RHOLD{0} G{0} GH{0} ' + f'{kind:.6g}'
        L.append(el.format(1) + f'\nVGH1 GH1 0 DC {h1:.9g}\n' + el.format(2) + f'\nVGH2 GH2 0 DC {h2:.9g}')
    # drain rail
    N.r('RX', 'VCC', 'VX', 'rx'); N.r('RY', 'VX', '0', 'ry')
    if t != 8:
        N.c('CX', 'VX', '0', 'cx', 'elec')
    elif v['cx'] >= 1e-9:   # topo 8: CX optional (absent below 1 nF)
        N.c('CX', 'VX', '0', 'cx', 'elec')
    N.r('RD1', 'VX', 'D1', 'rd'); N.r('RD2', 'VX', 'D2', 'rd')
    aout = 'AO' if probe != 'A' else 'AO_int'
    bout = 'BO' if probe != 'B' else 'BO_int'
    oa = opamps_as or (None, None)
    out_from = {1: 'AO', 2: 'BO', 3: 'BO', 4: 'BO', 5: 'AO', 6: 'BO', 7: 'BO', 8: 'AO', 9: 'AO'}[t]
    if t in (1, 2, 5, 8, 9):
        N.r('RS1', 'S1', 'T', 'rs'); N.r('RS2', 'S2', 'T', 'rs')
        N.r('RT', 'T', '0' if t == 9 else 'VEE', 'rt')
        # op amp A: differential transimpedance on the drain currents
        N.c('CIN1', 'D1', 'AP', 'cin', 'film'); N.c('CIN2', 'D2', 'AM', 'cin', 'film')
        N.r('RZ1', 'AP', '0', 'rz'); N.c('CC1', 'AP', '0', 'cc')
        N.r('RZ2', 'AM', 'AO', 'rz'); N.c('CC2', 'AM', 'AO', 'cc')
        N.amp('UA', 'AP', 'AM', aout, oa[0])
        rfk = 'rfo' if t == 9 else 'rf'

        def fb2():
            if v.get(rfk, 0) > 0:
                L.append(f'LF2 AO AOF {par["ltr"]:.6g}'); N.r('RF2', 'AOF', 'S2', rfk)
                N.opt_c('CFF2', 'AOF', 'S2', 'cff')
        if t in (1, 5, 9):
            # op amp B: unity inverter of A out
            N.r('RI1', 'AO', 'BM', 'ri'); N.r('RI2', 'BM', 'BO', 'ri')
            N.opt_c('CB', 'BM', 'BO', 'cb')
            if v.get('rng', 0) > 0 and v.get('cng', 0) > 0:
                N.r('RNG', 'BM', 'NG', 'rng'); N.c('CNG', 'NG', '0', 'cng')
            L.append(f'RBP BP 0 {v["ri"] / 2:.6g}')
            N.amp('UB', 'BP', 'BM', bout, oa[1])
            fb2()
            if v.get(rfk, 0) > 0:
                L.append(f'LF1 BO BOF {par["ltr"]:.6g}'); N.r('RF1', 'BOF', 'S1', rfk)
                N.opt_c('CFF1', 'BOF', 'S1', 'cff')
            if t == 9:   # charge feedback, always fitted
                N.c('CGF1', 'AO', 'G1', 'cgf'); N.c('CGF2', 'BO', 'G2', 'cgf')
            else:
                N.opt_c('CGX1', 'AO', 'G1', 'cgx'); N.opt_c('CGX2', 'BO', 'G2', 'cgx')
            if v.get('ctl', 0) > 0 and v.get('rtl', 0) > 0:
                N.r('RTL', 'T', 'TL', 'rtl'); N.c('CTL', 'TL', '0', 'ctl', 'elec')
            if t == 5:   # cascode gates
                N.r('RCA', 'VX', 'VG3', 'rca'); N.r('RCB', 'VG3', '0', 'rcb')
                N.c('CCG', 'VG3', '0', 'ccg', 'film')
                N.opt_c('CBT', 'T', 'VG3', 'cbt', 'film')
        else:
            fb2()
            N.r('RF1', 'S1', '0', 'rf')
            if t == 2:
                _gain_stage(N, v, bout, oa[1])
            else:   # topo 8: B follows the tail and bootstraps the drain rail
                N.amp('UB', 'T', 'BO', bout, oa[1])
                N.r('RBX', 'BO', 'BXC', 'rbx'); N.c('CBX', 'BXC', 'VX', 'cbx', 'elec')
            N.opt_c('CGX1', 'AO', 'G1', 'cgx')
        N.opt_c('CDS1', 'D1', 'S1', 'cds'); N.opt_c('CDS2', 'D2', 'S2', 'cds')
        N.opt_c('CDD', 'D1', 'D2', 'cdd')
    elif t in (3, 6):
        N.r('RSG1', 'S1', '0', 'rsg'); N.r('RSG2', 'S2', '0', 'rsg')
        N.opt_r('RSE1', 'S1', 'VEE', 'rse'); N.opt_r('RSE2', 'S2', 'VEE', 'rse')
        N.c('CIN1', 'S1', 'P1', 'cin', 'film'); N.c('CIN2', 'S2', 'P2', 'cin', 'film')
        N.r('RZ1', 'P1', '0', 'rz'); N.r('RZ2', 'P2', '0', 'rz')
        N.r('RA1', 'N1', '0', 'rn'); N.r('RA2', 'N1', 'AO', 'rk'); N.c('CC1', 'N1', '0', 'cc')
        N.amp('UA', 'P1', 'N1', aout, oa[0])
        N.r('RB1', 'AO', 'N2', 'rk'); N.r('RB2', 'N2', 'BO', 'rn'); N.c('CC2', 'N2', 'BO', 'cc')
        N.amp('UB', 'P2', 'N2', bout, oa[1])
        N.opt_r('RGN', 'N1', 'N2', 'rgn'); N.opt_c('CGN', 'N1', 'N2', 'cgn')
        if t == 3:
            N.opt_c('CBS1', 'S1', 'D1', 'cbs', 'film'); N.opt_c('CBS2', 'S2', 'D2', 'cbs', 'film')
        else:    # cascode gates ride on each follower's source
            for j in '12':
                N.r('RBA' + j, 'VX', 'GB' + j, 'rba'); N.r('RBB' + j, 'GB' + j, 'S' + j, 'rbb')
                N.c('CBG' + j, 'GB' + j, 'S' + j, 'cbg', 'film')
        N.opt_c('CSS', 'S1', 'S2', 'css')
        N.opt_c('CGX1', 'BO', 'G1', 'cgx')
    elif t == 4:
        N.r('RS1', 'S1', 'T', 'rs'); N.r('RS2', 'S2', 'T', 'rs')
        N.r('RT', 'T', '0', 'rt'); N.opt_r('RTE', 'T', 'VEE', 'rte')
        N.c('CIN1', 'D1', 'Q1', 'cin', 'film'); N.c('CIN2', 'D2', 'Q2', 'cin', 'film')
        N.r('RIN1', 'Q1', 'AP', 'rin'); N.r('RFB1', 'AP', '0', 'rfb'); N.c('CC1', 'AP', '0', 'cc')
        N.r('RIN2', 'Q2', 'AM', 'rin'); N.r('RFB2', 'AM', 'AO', 'rfb'); N.c('CC2', 'AM', 'AO', 'cc')
        N.amp('UA', 'AP', 'AM', aout, oa[0])
        _gain_stage(N, v, bout, oa[1])
        N.opt_c('CDS1', 'D1', 'S1', 'cds'); N.opt_c('CDS2', 'D2', 'S2', 'cds')
        N.opt_c('CDD', 'D1', 'D2', 'cdd')
        if v.get('ctl', 0) > 0 and v.get('rtl', 0) > 0:
            N.r('RTL', 'T', 'TL', 'rtl'); N.c('CTL', 'TL', '0', 'ctl', 'elec')
    elif t == 7:
        # current mode: drains at the op amps' virtual grounds
        N.r('RS1', 'S1', 'T', 'rs'); N.r('RS2', 'S2', 'T', 'rs')
        N.r('RT', 'T', 'VN', 'rt')
        N.r('RNA', 'VN', 'VEE', 'rna'); N.r('RNB', 'VN', '0', 'rnb'); N.c('CN', 'VN', '0', 'cn', 'elec')
        N.r('RFA1', 'D1', 'AO', 'rfa'); N.c('CC1', 'D1', 'AO', 'cc')
        N.amp('UA', '0', 'D1', aout, oa[0])
        N.r('RFA2', 'AO', 'D2', 'rfa')
        N.r('RFB', 'D2', 'BO', 'rfb'); N.c('CC2', 'D2', 'BO', 'cc')
        N.amp('UB', '0', 'D2', bout, oa[1])
        if v.get('rfg', 0) > 0:   # global feedback, each op amp to its own side's source
            N.r('RFG1', 'AO', 'S1', 'rfg'); N.r('RFG2', 'BO', 'S2', 'rfg')
            N.opt_c('CFG1', 'AO', 'S1', 'cfg'); N.opt_c('CFG2', 'BO', 'S2', 'cfg')
    # output
    N.r('RISO', out_from, 'OUTI', 'riso')
    L.append(f'LOUT OUTI OUT {par["lout"]:.6g}')
    N.zobel('OUTI')
    L.append(f'CLOAD OUT 0 {load_c:.6g}')
    if probe == 'A':
        L.append('VTI AO_int AO DC 0\nITI 0 AO DC 0')
    if probe == 'B':
        L.append('VTI BO_int BO DC 0\nITI 0 BO DC 0')
    L.append(extra)
    if _net is not None:
        _net.append(N)
    return '\n'.join(x for x in L if x) + '\n'


def _gain_stage(N, v, bout, as_src):
    """Op amp B, non-inverting on AO: RG2 from BO to B-, RG1 from B- to
    ground, through CGB if it is fitted (unity gain at DC)."""
    N.amp('UB', 'AO', 'BM', bout, as_src)
    N.r('RG2', 'BM', 'BO', 'rg2')
    N.r('RG1', 'BM', 'BG', 'rg1')
    if v.get('cgb', 0) > 0:
        N.c('CGB', 'BG', '0', 'cgb', 'elec')
    else:
        N.add('VBG BG 0 DC 0')
    N.opt_c('CBF', 'BM', 'BO', 'cbf')


_DUMMY_P = {'idss1': 3.6e-4, 'idss2': 3.6e-4, 'vp1': 1.0, 'vp2': 1.0, 'cpz': 1e-9}


def parts(d):
    """{part instance (lower case): tolerance class} for the parts this
    design fits (for Monte Carlo multipliers m_<instance>)."""
    got = []
    netlist(d, dict(_DUMMY_P), _net=got)
    return dict(got[0].parts)


def caps_list(d):
    """Every capacitor value in the design and on the board (for the
    largest-capacitor requirement)."""
    got = []
    netlist(d, dict(_DUMMY_P), _net=got)
    return dict(got[0].caps)


def present_optional(d):
    """The optional parts this design fits, with their values."""
    v = normalize(d)
    return {k: v[k] for k in OPT_C + OPT_R if k in DEFAULTS[v['topo']] and v[k] > 0}
