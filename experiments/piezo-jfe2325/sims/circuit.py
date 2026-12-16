"""The preamp circuit as a netlist, written from one design dict and one
process/sample dict, so every simulation uses the same circuit text.

Topology (see ../SCHEMATIC.md for the drawing and its check against this file):

  Piezo (floating) between the two JFET gates G1 and G2. No resistor at either
  gate: each gate floats to where the currents into it balance. In the TI
  model the drain-gate leakage rises steeply with VDS (1e14 ohm at 0.1 V to
  20 Mohm at 14 V), against the gate-source junction. So the gate settles a
  little forward of the source, and only if the source current is free to
  follow the JFET (no current source in the tail) and VDS stays low. Hence:

  J1, J2 (JFE2325 halves): common-source pair.
     drains D1, D2 -> RD each -> drain rail VX
     VX: divider RX from +18 V, RY to ground, CX to ground (low, quiet rail)
     sources S1, S2 -> RS each -> tail node T -> RT -> -18 V (RT large or
     none: the JFET DC current returns mainly through RF to the op-amp
     outputs, which sit at 0 V DC)
  Op amp A (OPA1692 half): differential transimpedance on the two drain
     currents. D1 -> CIN -> A+, D2 -> CIN -> A-.
     A- -> (RZ || CC) -> A out;  A+ -> (RZ || CC) -> ground.
  Op amp B (other half): unity inverter, B out = -(A out), via RI, RI.
  Feedback: A out -> RF -> S2,  B out -> RF -> S1 (antisymmetric, so the
     tail current is untouched and both JFET currents are held constant).
     Gain = (RF + RS) / (2 RS).
  Output: A out -> RISO -> OUT, load CL.
  Optional CG from each gate to ground (sets how far hum moves the gates).

All values chosen by me (not by SPEC.md) are design variables or are marked
ASSUMPTION below.
"""
import math

MODELS = None  # set by sim.py to the models directory

# ---- design defaults (a hand-picked starting point; every value is mine) ----
DEFAULT = {
    'rs': 47.0,       # source resistor to tail, each side (ohm)
    'rf': 893.0,      # feedback resistor to each source (ohm)
    'rt': 1e6,        # tail resistor to -18 V (large: see the header)
    'rd': 2.2e3,      # drain resistor to the drain rail VX
    'rx': 3.3e3,      # drain rail divider, top (from +18 V)
    'ry': 2.2e3,      # drain rail divider, bottom (to ground)
    'cx': 47e-6,      # drain rail decoupling (electrolytic)
    'cin': 100e-9,    # drain to op-amp coupling (film); with rz sets a 1.6 Hz high-pass that clears an overload offset fast
    'rz': 1e6,        # op-amp A DC feedback resistor (both sides)
    'cc': 5e-12,      # op-amp A compensation (C0G, both sides)
    'ri': 2.2e3,      # inverter resistors (op amp B)
    'riso': 100.0,    # output isolation resistor
    'cg': 47e-12,     # gate to ground (C0G), each gate; 0 = none
    'cb': 0.0,        # inverter feedback capacitor across RI2 (C0G); 0 = none
    'rng': 0.0,       # inverter noise-gain network BM to ground: resistor ...
    'cng': 0.0,       # ... in series with this capacitor (C0G); 0 = leave out
}

# ---- tolerance classes (ASSUMPTION: which parts need thin film) -------------
# SPEC.md: resistors 5 % by default, 1 % or better where thin film is needed,
# C0G 5 %, film 10 %, electrolytic 20 %.  Treated as +-3 sigma in Monte Carlo.
TOL = {
    'rs': 0.001, 'rf': 0.001, 'ri': 0.001,   # set the gain and the DM/CM balance: 0.1 % thin film
    'rd': 0.001, 'rz': 0.01,                 # set the CM rejection of op amp A
    'rt': 0.05, 'riso': 0.05, 'rx': 0.05, 'ry': 0.05, 'cx': 0.20,
    'cin': 0.10, 'cc': 0.05, 'cg': 0.05, 'cb': 0.05, 'rng': 0.05, 'cng': 0.05,
    'cdec_e': 0.20, 'cdec_c': 0.10,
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


def netlist(d, p, *, src='', load_c=100e-12, extra='', probe=None, startup=False, opamps_as=None, jfets_as=None, opmodel='vendor'):
    """Return the circuit text.

    d : design dict (DEFAULT keys)
    p : process dict: idss1, idss2, vp1, vp2, cpz, and optional per-part
        multipliers m_<name> (Monte Carlo tolerances), par_scale.
    src : text that defines the piezo source between nodes PZP and PZN
          (in series with the piezo capacitance), the hum source etc.
    probe : None, 'A' or 'B': insert Tian's loop probe at that op-amp output.
    startup : rails ramp from 0 V (for the start-up transient).
    opamps_as : None, or (vao, vbo): replace both op amps by DC sources at
          those output voltages (used only to find the DC operating point).
    jfets_as : None, or (vs1, vs2): replace both JFETs by DC sources at those
          source voltages (likewise only for the DC operating point).
    opmodel : 'vendor' (TI macromodel) or 'behav' (OPBEH below). The vendor
          model stalls ngspice once both op amps clip inside this circuit, so
          the overload-recovery transient uses 'behav'. ASSUMPTION, see OPBEH.
    """
    v = dict(DEFAULT); v.update(d)
    m = lambda k: p.get('m_' + k, 1.0)
    ps = p.get('par_scale', 1.0)
    par = {k: (x * ps if k not in ('esr_e', 'esr_c', 'rsup', 'esr_film') else x) for k, x in PAR.items()}
    b1 = jfet_beta(p['idss1'], p['vp1'])
    b2 = jfet_beta(p['idss2'], p['vp2'])
    L = []
    L.append(f'.include {MODELS}/user/jfe2325_param.lib')
    L.append(f'.include {MODELS}/vendor/opa1692_ti_ngspice.lib')
    opn = 'OPA1692'
    if opmodel == 'behav':
        L.append(OPBEH.replace('{OPBEH_HEAD}', f'{OPBEH_HEAD:g}')); opn = 'OPBEH'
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
    # piezo: source text connects PZP/PZN; capacitance cpz between PZP and G1
    L.append(f'CPZ PZP G1 {p["cpz"]:.6g}')
    L.append('RPZN PZN G2 1m')
    L.append(src)
    # gate parasitics and optional gate capacitors
    L.append(f'CPAD1 G1 0 {par["cpad"]:.6g}\nCPAD2 G2 0 {par["cpad"]:.6g}')
    if v['cg'] > 0:
        L.append(f'CG1 G1 0 {v["cg"] * m("cg1"):.6g}\nCG2 G2 0 {v["cg"] * m("cg2"):.6g}')
    # JFET pair (pins G S D)
    if jfets_as is None:
        L.append(f'XJ1 G1 S1 D1 JFE2325P beta={b1:.6g} vto={-abs(p["vp1"]):.6g}')
        L.append(f'XJ2 G2 S2 D2 JFE2325P beta={b2:.6g} vto={-abs(p["vp2"]):.6g}')
    else:
        L.append(f'VJ1 S1 0 DC {jfets_as[0]:.9g}\nVJ2 S2 0 DC {jfets_as[1]:.9g}')
    # gate leakage (ASSUMPTION): a drain-gate conductance standing for the
    # junction leakage that sets each floating gate's DC level. p['gleak'] is
    # already scaled to the simulation temperature by sim.py.
    if p.get('gleak', 0) > 0:
        rl = 1.0 / p['gleak']
        L.append(f'RLK1 D1 G1 {rl:.6g}\nRLK2 D2 G2 {rl:.6g}')
    # gate holder (numerical aid, see sim.solve_op): from each gate to a source
    # at that gate's own balance voltage, through a 1e12 H inductor (or a
    # resistor if a number is given). At the operating point it carries only
    # the balance error (< 1e-14 A); at 1 Hz and up it is an open circuit.
    # Left out of the start-up transient.
    if p.get('hold') is not None and not startup:
        h1, h2, kind = p['hold']
        el = 'LHOLD{0} G{0} GH{0} 1e12' if kind == 'L' else 'RHOLD{0} G{0} GH{0} ' + f'{kind:.6g}'
        L.append(el.format(1) + f'\nVGH1 GH1 0 DC {h1:.9g}\n' + el.format(2) + f'\nVGH2 GH2 0 DC {h2:.9g}')
    # drain rail
    L.append(f'RX VCC VX {v["rx"] * m("rx"):.6g}\nRY VX 0 {v["ry"] * m("ry"):.6g}')
    L.append(_cap('X', 'VX', '0', v['cx'] * m('cx'), par['esr_e'], par['esl_e']).rstrip())
    L.append(f'RD1 VX D1 {v["rd"] * m("rd1"):.6g}\nRD2 VX D2 {v["rd"] * m("rd2"):.6g}')
    L.append(f'RS1 S1 T {v["rs"] * m("rs1"):.6g}\nRS2 S2 T {v["rs"] * m("rs2"):.6g}')
    L.append(f'RT T VEE {v["rt"] * m("rt"):.6g}')
    # op amp A: differential transimpedance on the drain currents
    L.append(_cap('IN1', 'D1', 'AP', v['cin'] * m('cin1'), par['esr_film'], par['esl_film']).rstrip())
    L.append(_cap('IN2', 'D2', 'AM', v['cin'] * m('cin2'), par['esr_film'], par['esl_film']).rstrip())
    L.append(f'RZ1 AP 0 {v["rz"] * m("rz1"):.6g}\nCC1 AP 0 {v["cc"] * m("cc1"):.6g}')
    aout = 'AO' if probe != 'A' else 'AO_int'
    L.append(f'RZ2 AM AO {v["rz"] * m("rz2"):.6g}\nCC2 AM AO {v["cc"] * m("cc2"):.6g}')
    if opamps_as is None:
        L.append(f'XUA AP AM VCC VEE {aout} {opn}')
    else:
        L.append(f'VUA {aout} 0 DC {opamps_as[0]:.9g}')
    # op amp B: unity inverter of A out
    bout = 'BO' if probe != 'B' else 'BO_int'
    L.append(f'RI1 AO BM {v["ri"] * m("ri1"):.6g}\nRI2 BM BO {v["ri"] * m("ri2"):.6g}')
    if v['cb'] > 0:
        L.append(f'CB BM BO {v["cb"] * m("cb"):.6g}')
    if v['rng'] > 0 and v['cng'] > 0:
        L.append(f'RNG BM NG {v["rng"] * m("rng"):.6g}\nCNG NG 0 {v["cng"] * m("cng"):.6g}')
    L.append(f'RBP BP 0 {v["ri"] / 2:.6g}')
    if opamps_as is None:
        L.append(f'XUB BP BM VCC VEE {bout} {opn}')
    else:
        L.append(f'VUB {bout} 0 DC {opamps_as[1]:.9g}')
    # feedback, with trace inductance
    L.append(f'LF2 AO AOF {par["ltr"]:.6g}\nRF2 AOF S2 {v["rf"] * m("rf2"):.6g}')
    L.append(f'LF1 BO BOF {par["ltr"]:.6g}\nRF1 BOF S1 {v["rf"] * m("rf1"):.6g}')
    # output
    L.append(f'RISO AO OUTI {v["riso"] * m("riso"):.6g}\nLOUT OUTI OUT {par["lout"]:.6g}')
    L.append(f'CLOAD OUT 0 {load_c:.6g}')
    if probe == 'A':
        L.append('VTI AO_int AO DC 0\nITI 0 AO DC 0')
    if probe == 'B':
        L.append('VTI BO_int BO DC 0\nITI 0 BO DC 0')
    L.append(extra)
    return '\n'.join(x for x in L if x) + '\n'


def caps_list(d):
    """Every capacitor value in the design and on the board (for the
    largest-capacitor requirement)."""
    v = dict(DEFAULT); v.update(d)
    return {'cin': v['cin'], 'cc': v['cc'], 'cg': v['cg'], 'cx': v['cx'],
            'cb': v['cb'], 'cng': v['cng'], 'cdec_e': PAR['cdec_e'], 'cdec_c': PAR['cdec_c']}
