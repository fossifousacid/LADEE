"""BH: balanced hybrid-cascode charge amplifier, sized from design equations.

Per side x (gate Gx = PZP or PZN, sources grounded, piezo floating across the gates):
  JFE2325 -> BC847C cascode (base B, shared) -> collector Cx, load RCa + RCb from +18 V,
  split at Xx and bootstrapped from the op amp's feedback node Nx (which carries ~ the
  collector signal), AC-coupled into a non-inverting op-amp stage (gain k at AC, 1 at DC),
  whose output Ox feeds back to the gate through CF: charge mode, no gate resistor.
U3 takes the difference O2 - O1; U4 is a 60 Hz Sallen-Key high-pass. The charge loop itself is
the 20 kHz low-pass (two loop poles, Butterworth).
"""
import math

IDSS, VP_ABS, VGS0 = 373e-6, 1.1, 0.10        # JFE2325 typical (TI model); VGS where floating gates settle
VBE = 0.65


def equations(cp=1e-9, gain_db=20.0, vds=2.4, k=10.0, f_lo=1.0, f_hi=20e3, f_hp=60.0,
              split=0.5, vc_frac=0.5, r1=1e3):
    """Physical choices -> component values (one side)."""
    i_d = IDSS * (1 + VGS0 / VP_ABS) ** 2            # gates float: VGS ~ +0.1 V
    gm = 2 * IDSS / VP_ABS * (1 + VGS0 / VP_ABS)
    vb = vds + VBE                                   # sources at 0 V
    rb2 = 15e3; rb1 = rb2 * (18 - vb) / vb
    vlow = vds + 0.3                                 # where the cascode saturates
    vc = vlow + vc_frac * (18 - vlow)                # vc_frac 0.5: midway between that and the rail
    rc = (18 - vc) / i_d
    cf = 2 * cp / 10 ** (gain_db / 20)               # balanced charge gain = 2 Cp / CF
    r2 = (k - 1) * r1
    c1 = 1 / (2 * math.pi * f_lo * r1)               # op amp back to unity gain below f_lo
    # Compensation: a capacitor from each collector to ground makes the forward path an
    # integrator (gm k / jwC), independent of the bootstrapped collector impedance, so the
    # charge loop T = gm k beta / (2 pi f C) crosses unity at f_u. In differential mode each gate
    # sees the piezo as 2 Cp to the virtual midpoint, so beta = CF / (CF + 2 Cp).
    # A second loop pole f_p (C2 across R2) makes the closed loop a 2nd-order low-pass with
    # Q = sqrt(f_u / f_p) and corner sqrt(f_u f_p): f_p = 2 f_u gives Butterworth at sqrt(2) f_u.
    f_u = f_hi / math.sqrt(2)
    f_p = 2 * f_u
    beta = cf / (cf + 2 * cp)
    ccomp = gm * k * beta / (2 * math.pi * f_u)
    c2 = 1 / (2 * math.pi * r2 * f_p)
    # 60 Hz high-pass: unity-gain Sallen-Key, equal C, Butterworth (R to ground = 2 x R to output)
    chp = 100e-9
    rhp = 1 / (2 * math.pi * f_hp * chp)              # sqrt(Rf Rg)
    rf, rg = rhp / math.sqrt(2), rhp * math.sqrt(2)
    return dict(i_d=i_d, gm=gm, rb1=rb1, rb2=rb2, rca=rc * split, rcb=rc * (1 - split), cf=cf, r1=r1, r2=r2,
                c1=min(c1, 47e-6), cb=4.7e-6, cc=1e-6, ra=1e6, vc=vc, vb=vb, ccomp=ccomp, c2=c2,
                chp=chp, rf=rf, rg=rg, t_1k=f_u / 1e3)


def body(v):
    out = [f'RB1 VP B {v["rb1"]:.6g}', f'RB2 B 0 {v["rb2"]:.6g}', 'CBB B 0 10u']
    for x, g in ((1, 'PZP'), (2, 'PZN')):
        out += [f'XJ{x} {g} 0 E{x} JFE2325', f'Q{x} C{x} B E{x} DI_BC847C',
                f'RCA{x} VP X{x} {v["rca"]:.6g}', f'RCB{x} X{x} C{x} {v["rcb"]:.6g}', f'CB{x} N{x} X{x} {v["cb"]:.6g}',
                f'CK{x} C{x} 0 {v["ccomp"]:.6g}', f'CC{x} C{x} A{x} {v["cc"]:.6g}', f'RA{x} A{x} 0 {v["ra"]:.6g}',
                f'XU{x} A{x} N{x} VP VN O{x} OPA1692', f'R2{x} O{x} N{x} {v["r2"]:.6g}', f'C2{x} O{x} N{x} {v["c2"]:.6g}',
                f'R1{x} N{x} K{x} {v["r1"]:.6g}', f'C1{x} K{x} 0 {v["c1"]:.6g}',
                f'CF{x} O{x} {g} {v["cf"]:.6g}']
    # U3: difference O2 - O1; U4: 60 Hz Sallen-Key high-pass; 100 ohm isolates each output from the load
    out += ['XU3 P3 N3 VP VN O3 OPA1692', 'RA3 O1 N3 2k', 'RB3 O3 N3 2k', 'RC3 O2 P3 2k', 'RD3 P3 0 2k',
            f'CHP1 O3 Y {v["chp"]:.6g}', f'CHP2 Y P4 {v["chp"]:.6g}', f'RHF Y O4 {v["rf"]:.6g}', f'RHG P4 0 {v["rg"]:.6g}',
            'XU4 P4 O4 VP VN O4 OPA1692', 'RISO O4 OUT 100']
    facts = {'jfets': [('PZP', '0', 'E1'), ('PZN', '0', 'E2')], 'bjts': [('B', 'C1', 'E1'), ('B', 'C2', 'E2')],
             'opamps': 4, 'opamp_inputs': [('A1', 'N1'), ('A2', 'N2'), ('P3', 'N3'), ('P4', 'O4')], 'parts': 0,
             'largest_c': 47e-6}
    return out, facts
