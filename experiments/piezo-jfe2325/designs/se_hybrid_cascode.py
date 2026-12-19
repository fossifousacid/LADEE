"""Single-ended hybrid-cascode charge amplifier, sized from design equations.

Both JFE2325 halves in parallel (gates = PZP, sources = PZN): half the voltage noise of one
JFET, where the balanced input has sqrt(2) times it. The piezo's cold end is the sources,
returned to ground through a small RS (its noise is in series with the piezo). BC847C
cascode; collector load split RCa + RCb, bootstrapped from the op amp's feedback node;
collector capacitor CK, returned to the JFET sources (the shortest loop through the
input pair and cascode, kept off RS and the ground trace), sets a single-pole charge loop crossing unity at f_u, wide enough
(~300 kHz) to cut the input's 2nd harmonic ~300x at 1 kHz. Band shaping is outside the
loop: U2 a 20 kHz Sallen-Key low-pass, U3 a 60 Hz Sallen-Key high-pass.
"""
import math

IDSS, VP_ABS, VGS0, VBE = 373e-6, 1.1, 0.10, 0.65


def equations(cp=1e-9, gain_db=20.0, vds=2.4, k=10.0, f_lo=1.0, f_u=300e3, f_hi=20e3, f_hp=60.0, rs=22.0,
              split=0.5, vc_frac=0.5, r1=1e3):
    i_d = 2 * IDSS * (1 + VGS0 / VP_ABS) ** 2       # two JFETs, floating gates at VGS ~ +0.1 V
    gm = 2 * 2 * IDSS / VP_ABS * (1 + VGS0 / VP_ABS)
    vs = i_d * rs
    vb = vs + vds + VBE
    rb2 = 15e3; rb1 = rb2 * (18 - vb) / vb
    vlow = vs + vds + 0.3                           # where the cascode saturates
    vc = vlow + vc_frac * (18 - vlow)               # vc_frac 0.5: midway between that and the rail
    rc = (18 - vc) / i_d
    cf = cp / 10 ** (gain_db / 20)                  # single-ended charge gain = Cp / CF
    beta = cf / (cf + cp)
    r2 = (k - 1) * r1
    ccomp = gm * k * beta / (2 * math.pi * f_u)     # T = gm k beta / (2 pi f C): unity at f_u
    # 20 kHz Sallen-Key low-pass, unity gain, equal R, Butterworth: C(feedback) = 2 C(ground)
    rlp = 10e3; c_m = 1 / (2 * math.pi * f_hi * rlp)
    # 60 Hz Sallen-Key high-pass, unity gain, equal C, Butterworth: R(ground) = 2 R(feedback)
    chp = 100e-9; rhp = 1 / (2 * math.pi * f_hp * chp)
    return dict(i_d=i_d, gm=gm, rs=rs, rb1=rb1, rb2=rb2, rca=rc * split, rcb=rc * (1 - split), cf=cf, r1=r1, r2=r2,
                c1=min(1 / (2 * math.pi * f_lo * r1), 47e-6), cb=4.7e-6, cc=1e-6, ra=1e6, ccomp=ccomp,
                rlp=rlp, clp_f=c_m * math.sqrt(2), clp_g=c_m / math.sqrt(2),
                chp=chp, rhp_f=rhp / math.sqrt(2), rhp_g=rhp * math.sqrt(2), vc=vc, vb=vb, t_1k=f_u / 1e3)


def body(v):
    out = [f'RB1 VP B {v["rb1"]:.6g}', f'RB2 B 0 {v["rb2"]:.6g}', 'CBB B 0 10u',
           'XJ1 PZP PZN E JFE2325', 'XJ2 PZP PZN E JFE2325', f'RS PZN 0 {v["rs"]:.6g}',
           'Q1 C B E DI_BC847C', f'RCA VP X {v["rca"]:.6g}', f'RCB X C {v["rcb"]:.6g}', f'CB N X {v["cb"]:.6g}',
           f'CK C PZN {v["ccomp"]:.6g}', f'CC C A {v["cc"]:.6g}', f'RA A 0 {v["ra"]:.6g}',
           'XU1 A N VP VN O1 OPA1692', f'R2 O1 N {v["r2"]:.6g}', f'R1 N K {v["r1"]:.6g}', f'C1 K 0 {v["c1"]:.6g}',
           f'CF O1 PZP {v["cf"]:.6g}',
           # U2: 20 kHz low-pass
           f'RL1 O1 L1 {v["rlp"]:.6g}', f'RL2 L1 P2 {v["rlp"]:.6g}', f'CLF L1 O2 {v["clp_f"]:.6g}', f'CLG P2 0 {v["clp_g"]:.6g}',
           'XU2 P2 O2 VP VN O2 OPA1692',
           # U3: 60 Hz high-pass, 100 ohm into the load
           f'CHP1 O2 Y {v["chp"]:.6g}', f'CHP2 Y P3 {v["chp"]:.6g}', f'RHF Y O3 {v["rhp_f"]:.6g}', f'RHG P3 0 {v["rhp_g"]:.6g}',
           'XU3 P3 O3 VP VN O3 OPA1692', 'RISO O3 OUT 100']
    facts = {'jfets': [('PZP', 'PZN', 'E'), ('PZP', 'PZN', 'E')], 'bjts': [('B', 'C', 'E')], 'opamps': 3,
             'opamp_inputs': [('A', 'N'), ('P2', 'O2'), ('P3', 'O3')], 'parts': 0, 'largest_c': 47e-6}
    return out, facts
