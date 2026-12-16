#!/usr/bin/env python3
"""v4: the low-power front end with NO gate resistor (OPA1692, +-18 V).
One design at one corner. Two topologies (topo):
  0  T4a: v3's T3 without RG. Feedback into the sources through CS, RS1
     DC-blocked by CG, RB returns to ground or to -18 V (rb_ret).
  1  T4b: feedback DC coupled (RF from OUT to the sources, RS1 to ground),
     no CS, CG or RB; CD is the only coupling capacitor.
Every coupling cap is set by a corner frequency Dakota chooses (f_cd,
f_cs, f_cg) so the whole response meets the user's low end: no more than
3 dB down at 60 Hz. Biggest and total coupling capacitance are reported.

    python3 v4/sim/run_sim4.py topo=1 n_jfet=1 rd=27k rs1=51 cc=18p rdc=1.5M f_cd=5 temp=25

Design variables:
    topo     0 = T4a, 1 = T4b
    n_jfet   JFE2325 channels in parallel (1 or 2)
    rd       drain load [ohm]
    rs1      feedback shunt [ohm]; RF = (gain-1)*(RS1||RB) for T4a, (gain-1)*RS1 for T4b
    cc, rdc  op-amp compensation and DC feedback
    f_cd     corner of CD with RD [Hz]
    T4a only: rb, rb_ret (0 ground, 1 -VS), f_cs (CS with RS1||RB), f_cg (CG with RS1)
    pz_conn  where the piezo's second (cold) terminal goes; the user says the
             signal isn't ground referenced:
               0 ground (the old testbenches; kept only as a reference)
               1 bootstrapped: cold terminal on the JFET source / feedback node
               2 floating: cold terminal free; only its stray capacitance to
                 ground (c_cold, assumed 50 pF) and leakage (r_cold, 1 TOhm)
    casc     0: JFET drain straight to RD (as before); 1: JFET-BJT cascode, a
             BC84x NPN in common base on top of the JFET drain
    bjt      which vendor model: 1 Nexperia BC848B-Q, 2 Nexperia BC847QAS
             (matched BC847B), 3 Diodes Inc. BC847C (models/vendor/bc84x)
    vcasc    cascode base voltage [V], from a divider off +18 V with a 10 uF
             decoupler; it fixes the JFET's VDS near vcasc - VBE - V(S)
Fixed: vs = 18, gain 10, RISO 49.9 ohm (from the clipping check).
Hum pickup (hum_in_uV): 1 V rms at 60 Hz coupled through 1 pF to EACH piezo
terminal (an assumed field; the absolute number is arbitrary, the
comparison between connections is the point), referred to the input.

Noise is integrated 20 Hz .. 20 kHz at the output and divided by the 1 kHz
gain, so the deliberate roll-off below 60 Hz isn't counted as extra noise.
Gate shot noise: the model's drain-gate leakage switch and the JFET gate
junctions are noiseless in ngspice; their 2qI is added in Python (the
built-in diode's shot noise is simulated).
Start-up: rails 0 -> 18 V in 1 ms with every capacitor empty;
start_settle_s is when the output last strays more than 0.5 V from its
DC operating point (8 s simulated; 99 = never settled).
"""
import json, math, os, shutil, sys, tempfile, time
import numpy as np
if not hasattr(np, "trapezoid"):      # numpy < 2 (Ubuntu 24.04 apt)
    np.trapezoid = np.trapz

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'sim'))
sys.path.insert(0, os.path.join(ROOT, 'v2', 'sim'))
from run_sim import spice_num  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'specs'))
import specs as SPECS  # noqa: E402
import run_sim2 as r2  # noqa: E402

Q, KB = 1.602176634e-19, 1.380649e-23
VOUT_HEADROOM = 0.25     # OPA1692 model: 17.8 V out of 18 V at light load
IOUT_LIMIT = 45e-3       # OPA1692 model limits near 48 mA; 45 mA kept as usable
VDS_CLEAN = 0.3          # VDS kept above VDSsat at the signal peak

DEFAULTS = dict(
    n_jfet=2,
    vs=18.0,            # the user's +-18 V
    topo=1,
    rb=500.0,           # T4a source DC return
    rb_ret=0,           # 0: RB to ground, 1: RB to -VS
    f_cd=5.0, f_cs=5.0, f_cg=5.0,
    riso=49.9,
    pz_conn=0, c_cold=50e-12, r_cold=1e12, c_hum=1e-12,
    casc=0, bjt=1, vcasc=3.0,
    rd=22e3,            # drain load
    rs1=100.0,          # feedback shunt; RF = (gain-1)*rs1
    cc=39e-12, rdc=680e3,
    gain=10.0,
    cpz=1e-9, rpz=1e12,   # piezo leakage: assumed 1 TOhm (a dry piezo disc); no RG
    startup=1,
    idss1=r2.IDSS_NOM, idss2=r2.IDSS_NOM, vto1=r2.VTO_NOM, vto2=r2.VTO_NOM,
    v_nom_rms=0.05, v_max_rms=0.30,
    thd=1,
    thd_sweep=1,        # 1: THD at THD_SWEEP_VRMS (specs.json conditions.thd_levels); 0: the old 50 / 300 mV points
)

# THD sweep: input rms at the piezo, 10 mV to 10 V, 5 points per decade (the user's choice, 2026-12-16).
THD_SWEEP_VRMS = [round(10 ** (-2 + i / 5), 4) for i in range(16)]
THD_SWEEP_F0 = 1e3
THD_PLAY_MAX_VRMS = 0.1      # top of the playing-level range the 0.01 % limit covers
CLIP_THD_PCT = 1.0           # clip onset: the lowest sweep level whose THD exceeds this


def derive(p):
    p['topo'] = int(round(p['topo']))
    if p['topo'] == 0:
        rsh = p['rs1'] * p['rb'] / (p['rs1'] + p['rb'])     # AC shunt: RS1 || RB (via CS)
        p['cs'] = 1 / (2 * math.pi * p['f_cs'] * rsh)
        p['cg'] = 1 / (2 * math.pi * p['f_cg'] * p['rs1'])
    else:
        rsh = p['rs1']
    p['cd'] = 1 / (2 * math.pi * p['f_cd'] * p['rd'])
    p['rsh'] = rsh
    p['rf'] = (p['gain'] - 1) * rsh
    p['beta1'], p['beta2'] = r2.beta_of(p['idss1'], p['vto1']), r2.beta_of(p['idss2'], p['vto2'])


def caps(p):
    """Coupling capacitors on the board (supply decoupling not counted)."""
    c = {'CD': p['cd']}
    if p['topo'] == 0:
        c.update(CS=p['cs'], CG=p['cg'])
    return c


def build(p, work):
    derive(p)
    n = int(round(p['n_jfet']))
    name = 't4a_blocked.cir' if p['topo'] == 0 else 't4b_dc.cir'
    with open(os.path.join(ROOT, 'v4', 'circuit', name)) as f:
        cir = f.read()
    if n == 1:
        cir = '\n'.join(l for l in cir.splitlines() if not l.rstrip().endswith(';N2'))
    p['pz_conn'] = int(round(p['pz_conn']))
    if p['pz_conn'] == 2:
        cir += ('\n* ---------- floating piezo: the cold terminal (PZC) only has strays\n'
                'CCOLD PZC 0 {c_cold}           ; cold terminal to ground/enclosure (assumed)\n'
                'RCOLD PZC 0 {r_cold}           ; its leakage (assumed)\n')
    if int(round(p['casc'])) == 1:
        cir = cascode(cir, p)
    cir = cir.replace('  OPAMP', '  OPAMP_OPA1692')
    if p['topo'] == 0:
        assert 'BRET' in cir
        cir = cir.replace('BRET', 'VN  ' if int(round(p['rb_ret'])) == 1 else '0   ')
    # fault injection, used only by the spec self-test (specs/preflight.py)
    if p.get('inj_bleed', 0) > 0:
        cir += '\nRINJB VP VN {inj_bleed}   ; self-test: extra load across the rails\n'
    if p.get('inj_rg', 0) > 0:
        cir += '\nRINJG G 0 {inj_rg}   ; self-test: a gate resistor\n'
    with open(os.path.join(work, 'frontend.cir'), 'w') as f:
        f.write(cir)
    with open(os.path.join(work, 'params.sp'), 'w') as f:
        for k, v in sorted(p.items()):
            f.write(f'.param {k} = {v:.10g}\n')
    with open(os.path.join(work, '.spiceinit'), 'w') as f:
        f.write('set ngbehavior=ps\n')       # TI's model uses PSpice syntax
    return n


BJTS = {1: ('bc84x/nxp_bc848b_q.lib', 'X', 'BC848B_Q'),
        2: ('bc84x/nxp_bc847qas.lib', 'X', 'BC847QAS'),
        3: ('bc84x/dio_bc847c.lib', 'Q', 'DI_BC847C')}


def cascode(cir, p):
    """Put a common-base BC84x on top of the JFET drain(s): JFET drain -> DJ,
    BJT emitter DJ, collector D (where RD and CD were), base VB."""
    lib, kind, name = BJTS[int(round(p['bjt']))]
    out = []
    for l in cir.splitlines():
        if l.startswith(('XJ1 ', 'XJ2 ')):
            f = l.split()
            assert f[3] == 'D', l
            f[3] = 'DJ'
            l = '  '.join(f[:4]) + '  ' + '  '.join(f[4:])
        out.append(l)
    out += ['* ---------- cascode: BC84x common base (vendor model: ' + lib + ')',
            f'.include {ROOT}/models/vendor/{lib}',
            f'{kind}QC   D  VB  DJ  {name}        ; collector D, base VB, emitter = JFET drain',
            'RB1   VP VB  {1e5*(vs-vcasc)/vcasc}  ; base divider: VB = vcasc',
            'RB2   VB 0   100k',
            'CB    VB 0   10u                ; holds the base at AC ground']
    return '\n'.join(out) + '\n'


def pzneg(p):
    """Node of the piezo's cold terminal."""
    return {0: '0', 1: 'S', 2: 'PZC'}[int(round(p['pz_conn']))]


def hum(p, work, temp_c, gain_db):
    """60 Hz pickup: 1 V through c_hum to each piezo terminal, input referred."""
    deck = f"""* hum pickup
.include {ROOT}/models/vendor/opa1692_ti_ngspice.lib
.include {ROOT}/v4/circuit/opamps.lib
.include {ROOT}/v4/circuit/jfe2325_param.lib
.include {work}/params.sp
.include {work}/frontend.cir
VSP VP 0 DC {{vs}}
VSN VN 0 DC {{-vs}}
VPZ PZ {pzneg(p)} DC 0
VHUM HUM 0 DC 0 AC 1
CHH HUM G {{c_hum}}
""" + (f"CHC HUM {pzneg(p)} {{c_hum}}\n" if pzneg(p) != '0' else '') + f"""
.options gmin=1e-16 tnom=25
.temp {temp_c:g}
.control
set noaskquit
ac lin 1 60 60
let h = vm(out)
echo "RESULT hum_out $&h"
.endc
.end
"""
    rc, log = r2.ngspice(deck, work, 'hum', 60)
    import re
    mm = re.search(r'^RESULT hum_out (\S+)', log, re.M)
    if not mm:
        return {}
    return {'hum_in_uV': 1e6 * float(mm.group(1)) / 10 ** (gain_db / 20)}


def fill(tpl, work, temp_c, **kw):
    s = (open(os.path.join(HERE, tpl)).read().replace('ROOT', ROOT)
         .replace('WORK', work).replace('TEMP_C', f'{temp_c:g}'))
    for k, v in kw.items():
        s = s.replace(k, v)
    return s


def run(params, temp_c=25.0, keep_dir=None, timeout=60):
    p = dict(DEFAULTS)
    p.update({k: float(v) for k, v in params.items()})
    work = keep_dir or tempfile.mkdtemp(prefix='pz4_')
    os.makedirs(work, exist_ok=True)
    try:
        return _run(p, temp_c, work, timeout)
    finally:
        if not keep_dir:
            shutil.rmtree(work, ignore_errors=True)


def gate_shot(p, m, f, n):
    """Input-referred shot noise of the gate current not already simulated
    (total gate current minus the diodes' share), per root Hz, at f."""
    # noiseless in ngspice: the leak switch and the JFET gate junctions
    ig = abs(m.get('ileak', 0.0)) + abs(m.get('ig_j', 0.0))
    cin = n * (650e-15 + 300e-15)
    w = 2 * math.pi * f
    yg = 1 / p['rpz'] + 1j * w * (p['cpz'] + cin)                  # admittance at G (no RG)
    h = (1 / p['rpz'] + 1j * w * p['cpz']) / yg                     # EMF -> G
    return ig, math.sqrt(2 * Q * ig) / np.abs(yg) / np.abs(h)


def _run(p, temp_c, work, timeout):
    t0 = time.time()
    n = build(p, work)
    opp = '\n'.join(f'let n_{x} = v({x})\necho "RESULT v_{x} $&n_{x}"' for x in ('g', 's', 'd', 'out') + (('dj', 'vb') if int(round(p['casc'])) == 1 else ()))
    opp += '\nlet n_idd = ' + ' + '.join(f'@d.xj{k}.d_d3[id]' for k in range(1, n + 1))
    opp += '\necho "RESULT idiode $&n_idd"'
    opp += '\nlet n_igj = ' + ' + '.join(f'@j.xj{k}.j_j1[ig]' for k in range(1, n + 1))
    opp += '\necho "RESULT ig_j $&n_igj"'
    tb = fill('tb4.sp', work, temp_c, PZNEG=pzneg(p), OP_PRINTS=opp, NOISE_BREAKDOWN='print all')
    tb = tb.replace('{vtest_pk}', '0').replace('{ftest}', '1k')
    rc, log = r2.ngspice(tb, work, 'tb', timeout)
    m = {}
    import re
    for name, val in re.findall(r'^RESULT (\w+) (\S+)\s*$', log, re.M):
        try:
            m[name] = float(val)
        except ValueError:
            pass
    # KCL at the gate (currents into G): leak + diode(S->G) - piezo leak(G->PZ) = JFET gate junctions
    if 'ig_j' in m and 'v_g' in m:
        m['ileak'] = m['ig_j'] + m['v_g'] / p['rpz'] - m.get('idiode', 0.0)
    parts = {k.lower(): float(v) for k, v in
             re.findall(r'^onoise_total_(\S+)\s*=\s*([-+\d.eE]+)', log, re.M)}
    tot = sum(v * v for v in parts.values()) or float('nan')
    groups = {'jfet': lambda k: 'xj' in k and ('j_j1' in k or 'd_d3' in k or 'x_s1' in k),
              'rd': lambda k: k == 'rd',
              'feedback_r': lambda k: k in ('rf', 'rs1', 'rdc'),
              'bias_r': lambda k: k == 'rb',
              'opamp': lambda k: k.startswith('xu') or '.xu' in k,
              'piezo_r': lambda k: k == 'rpz'}
    shares = {g: sum(v * v for k, v in parts.items() if fn(k)) / tot for g, fn in groups.items()}

    # gate-current shot noise, added to the simulated input noise
    try:
        d = np.loadtxt(os.path.join(work, 'noise.txt'), skiprows=1)
        f, ein_sim, eout = d[:, 0], d[:, 1], d[:, 3] if d.shape[1] > 3 else d[:, 2]
        g_mid = 10 ** (m['gain_db'] / 20)
        hmag = eout / ein_sim                 # |PZ -> OUT| at each frequency
        ein = eout / g_mid                    # output noise, referred by the 1 kHz gain
        ileak, eshot = gate_shot(p, m, f, n)
        eshot = eshot * hmag / g_mid
        m['ig_pA'] = 1e12 * m.get('ig_j', 0.0)
        m['idiode_pA'] = 1e12 * m.get('idiode', 0.0)
        m['ileak_pA'] = 1e12 * m.get('ileak', 0.0)
        m['ishot_pA'] = 1e12 * ileak
        sim2 = np.trapezoid(ein ** 2, f)
        shot2 = np.trapezoid(eshot ** 2, f)
        etot = np.sqrt(ein ** 2 + eshot ** 2)
        m['noise_sim_uVrms'] = m.get('noise_in_uVrms')
        m['noise_in_uVrms'] = 1e6 * math.sqrt(sim2 + shot2)
        m['noise_in_A_uVrms'] = 1e6 * math.sqrt(np.trapezoid((etot * r2.a_weight(f)) ** 2, f))
        m['en_1k_nV'] = 1e9 * float(np.exp(np.interp(math.log(1e3), np.log(f), np.log(etot))))
        m['en_100_nV'] = 1e9 * float(np.exp(np.interp(math.log(1e2), np.log(f), np.log(etot))))
        frac = sim2 / (sim2 + shot2)
        for g, s in shares.items():
            m['noise_share_' + g] = 100 * s * frac
        m['noise_share_gate_shot'] = 100 * (1 - frac)
    except (OSError, ValueError, IndexError, KeyError):
        m.pop('noise_in_uVrms', None)

    vs = p['vs']
    try:
        m['id_jfet_uA'] = 1e6 * (vs - m['v_d']) / p['rd']
        vdj = m.get('v_dj', m['v_d'])             # the JFET's own drain (cascode: the BJT emitter)
        m['v_ds'] = vdj - m['v_s']
        if 'v_dj' in m:
            m['vce_casc'] = m['v_d'] - m['v_dj']
        m['isup_p_mA'], m['isup_n_mA'] = 1e3 * m['isup_p'], 1e3 * m['isup_n']
        m['power_mW'] = 1e3 * vs * (m['isup_p'] + m['isup_n'])
        vds = m['v_ds']
        m['vgs'] = m['v_g'] - m['v_s']
        m['vds_margin'] = min(vds - (m['vgs'] - v) for v in ((p['vto1'], p['vto2'])[:n]))
        # largest clean input, peak, from three limits
        rsh = p['rsh']
        rload = 1 / (1 / (p['rf'] + rsh) + 1 / p['rdc'])
        vout_pk = min(vs - VOUT_HEADROOM - abs(m.get('v_out', 0.0)), IOUT_LIMIT * rload)  # DC offset eats swing
        g = 10 ** (m['gain_db'] / 20) if 'gain_db' in m else p['gain']
        lim = {'opamp': vout_pk / g, 'vds': m['vds_margin'] - VDS_CLEAN}
        m['swing_limit'] = min(lim, key=lim.get)
        m['swing_in_mVrms'] = 1e3 * max(0.0, min(lim.values())) / math.sqrt(2)
        m['rf'] = p['rf']
        cp = caps(p)
        for k, v in cp.items():
            m[k.lower() + '_uF'] = 1e6 * v
        m['c_max_uF'] = 1e6 * max(cp.values())
        m['c_total_uF'] = 1e6 * sum(cp.values())
        m['ipk_out_mA'] = 1e3 * vout_pk / rload
    except KeyError:
        pass
    if 'gain_db' in m:
        m['low60_db'] = m['g60_db'] - m['gain_db']      # spec: >= -3
        m['flat_db'] = m['g20k_db'] - m['gain_db']       # top end, as before: >= -1
        m['peak_db'] = m['gpk_db'] - m['gain_db']

    # an operating point that already fails (JFET out of saturation, gain off
    # by more than 1 dB) can't pass; skip its transients to save fleet time
    # gain limits come from specs/specs.json (gain_lo / gain_hi); with no limit set, nothing is skipped for gain
    glo = next((s['limit'] for s in SPECS.load() if s['id'] == 'gain_lo'), None)
    ghi = next((s['limit'] for s in SPECS.load() if s['id'] == 'gain_hi'), None)
    g = m.get('gain_db', 0)
    hopeless = m.get('vds_margin', -1) < 0 or (glo is not None and g < glo) or (ghi is not None and g > ghi)
    m['skipped_thd'] = bool(hopeless)
    if hopeless and 'gain_db' in m and 'vds_margin' in m:
        # Report the operating-point failure itself (how far out of saturation,
        # how far off in gain) so the optimizer sees by how much it missed,
        # and mark the skipped transient checks as failed.
        for k in (('thd_play_pct', 'thd_hi_max_pct') if p['thd_sweep'] >= 0.5 else
                  ('thd_nom_pct', 'thd_max_pct', 'thd_swing_pct')):
            m[k] = 99.0
        if p['thd_sweep'] >= 0.5:
            m['clip_onset_vrms'] = 0.0
        m['start_settle_s'] = 99.0
    if p['thd'] >= 0.5 and p['thd_sweep'] >= 0.5 and not hopeless:
        m.update(thd_sweep(p, work, temp_c))
    elif p['thd'] >= 0.5 and not hopeless:
        for tag, lvl, f0 in r2.THD_RUNS:
            v = thd_at(p, work, temp_c, p[lvl], f0, tag)
            if v:
                m[tag + '_pct'], m[tag + '_gain'] = v
            if not v or v[0] > 5.0:
                break                         # hopeless design: save the fleet's time
        if 'thd_max_1k_pct' in m and 'thd_max_10k_pct' in m:
            m['thd_max_pct'] = max(m['thd_max_1k_pct'], m['thd_max_10k_pct'])
        elif 'thd_max_1k_pct' in m:          # 10 kHz skipped because 1 kHz was already > 5 %
            m['thd_max_pct'] = m['thd_max_1k_pct']
        elif m.get('thd_nom_pct', 0) > 5.0:   # both skipped: the normal level already distorts
            m['thd_max_pct'] = m['thd_nom_pct']
        if m.get('swing_in_mVrms', 0) > 0:
            v = thd_at(p, work, temp_c, 0.9e-3 * m['swing_in_mVrms'], 1e4, 'thd_swing')
            if v:
                m['thd_swing_pct'] = v[0]
        else:
            m['thd_swing_pct'] = 100.0
    if 'gain_db' in m:
        m.update(hum(p, work, temp_c, m['gain_db']))
    if p['startup'] >= 0.5 and not hopeless and 'v_out' in m:
        m.update(startup(p, work, temp_c, m['v_out']))
    m['sim_seconds'] = time.time() - t0
    need = ['gain_db', 'noise_in_uVrms', 'vds_margin', 'power_mW', 'flat_db', 'low60_db', 'peak_db', 'hum_in_uV',
            'swing_in_mVrms'] + (['start_settle_s'] if p['startup'] >= 0.5 else [])
    if p['thd'] >= 0.5:
        need += (['thd_play_pct', 'thd_hi_max_pct', 'clip_onset_vrms'] if p['thd_sweep'] >= 0.5 else
                 ['thd_nom_pct', 'thd_max_pct', 'thd_swing_pct'])
    m['ok'] = rc == 0 and all(k in m and math.isfinite(m[k]) for k in need)
    return m


TRAN_TIMEOUT = 15        # s per transient; a design that slow is treated as failed
START_TSTOP = 8.0        # s of power-up simulated
START_OK_S = 5.0         # output must be within 0.5 V of its DC point after this


def startup(p, work, temp_c, vout_dc):
    """Power-up: both rails ramp 0 -> VS in 1 ms. The operating point is
    solved with the rails at 0 V, so every capacitor starts empty. Gear at a
    2 ms maximum step: this checks the seconds-long settling (coupling
    capacitors), not HF stability, which run_stab3.py's tests cover."""
    deck = f"""* T4 power-up
.include {ROOT}/models/vendor/opa1692_ti_ngspice.lib
.include {ROOT}/v4/circuit/opamps.lib
.include {ROOT}/v4/circuit/jfe2325_param.lib
.include {work}/params.sp
.include {work}/frontend.cir
VSP VP 0 PWL(0 0 1m {{vs}})
VSN VN 0 PWL(0 0 1m {{-vs}})
VPZ PZ {pzneg(p)} DC 0
.options gmin=1e-16 tnom=25 SOLVER
.temp {temp_c:g}
.save v(out)
.control
set noaskquit
set wr_singlescale
tran 1m {START_TSTOP:g} 0 2m
linearize v(out)
wrdata {work}/start.txt v(out)
.endc
.end
"""
    res = {}
    for k, solver in enumerate(('method=gear maxord=2 reltol=1e-4', 'method=gear maxord=2')):
        rc, log = r2.ngspice(deck.replace('SOLVER', solver), work, 'start', 60)
        if rc == 0 and 'aborted' not in log:
            res['start_solver'] = k
            break
    else:
        return {'start_settle_s': 99.0, 'start_failed': 1}
    d = np.loadtxt(os.path.join(work, 'start.txt'), skiprows=1)
    t, y = d[:, 0], d[:, 1]
    off = np.abs(y - vout_dc) > 0.5
    res['start_settle_s'] = float(t[off].max()) if np.any(off) else 0.0
    if off[-1]:
        res['start_settle_s'] = 99.0          # never settled in the window
    res['start_rail_s'] = float((t[1] - t[0]) * np.sum(np.abs(y) > p['vs'] - 1.0))
    res['start_end_v'] = float(y[-1])
    return res


def thd_sweep(p, work, temp_c):
    """THD at every sweep level, clipping levels included (the user wants
    to see where it clips). Returns the per-level list and three summaries:
      thd_play_pct     worst THD from 10 mV to 100 mV rms in (the 0.01 % spec)
      thd_hi_max_pct   worst THD above 100 mV and below the clip onset (recorded, no limit)
      clip_onset_vrms  lowest level with THD > 1 %; 99 if none clips in the sweep"""
    rows = []
    for i, v in enumerate(THD_SWEEP_VRMS):
        r = thd_at(p, work, temp_c, v, THD_SWEEP_F0, f'thd_s{i:02d}')
        rows.append([v, r[0] if r else None, r[1] if r else None])
    out = {'thd_sweep': rows}
    lo = [t for v, t, _ in rows if v <= THD_PLAY_MAX_VRMS * 1.001]
    hi = [t for v, t, _ in rows if v > THD_PLAY_MAX_VRMS * 1.001]
    if lo and all(t is not None for t in lo):
        out['thd_play_pct'] = max(lo)
    out['clip_onset_vrms'] = clip = next((v for v, t, _ in rows if t is None or t > CLIP_THD_PCT), 99.0)
    clean_hi = [t for v, t, _ in rows if THD_PLAY_MAX_VRMS * 1.001 < v < clip]
    out['thd_hi_max_pct'] = max(clean_hi) if clean_hi else 100.0   # none clean above 100 mV: counts as 100 %
    return out


def thd_at(p, work, temp_c, vrms, f0, tag, timeout=TRAN_TIMEOUT):
    """THD (%) and gain at one level; the circuit files must already be built.
    A timeout is not retried with other solvers: it would only repeat."""
    amp = vrms * math.sqrt(2)
    spc, ncyc = 1024, 8
    tstep = 1 / (f0 * spc)
    for solver in r2.SOLVERS:
        net = fill('tbthd4.sp', work, temp_c, PZNEG=pzneg(p), AMP=f'{amp:.9g}', FREQ=f'{f0:g}',
                   TSTEP=f'{tstep:.9g}', TSTOP=f'{ncyc / f0:.9g}', TAG=tag, SOLVER=solver)
        rc, log = r2.ngspice(net, work, tag, min(timeout, TRAN_TIMEOUT))
        if rc == 124:
            return None
        if rc == 0 and 'aborted' not in log:
            break
    else:
        return None
    d = np.loadtxt(os.path.join(work, tag + '.txt'), skiprows=1)
    t, y = d[:, 0], d[:, 1]
    keep = t >= (ncyc - 4) / f0 - tstep / 2
    thd, a1 = r2.thd_of(t[keep], y[keep], f0)
    return thd, a1 / amp


if __name__ == '__main__':
    args = dict(a.split('=', 1) for a in sys.argv[1:])
    keep = args.pop('keep', None)
    temp = spice_num(args.pop('temp', '25'))
    print(json.dumps(run({k: spice_num(v) for k, v in args.items()}, temp_c=temp, keep_dir=keep),
                     indent=1))
