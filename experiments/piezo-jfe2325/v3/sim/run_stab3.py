#!/usr/bin/env python3
"""v3 stability and HF parasitic-oscillation checks for one design, on a
"board" version of the circuit: v3/circuit/t3_lowpower.cir with the
parasitics a real build adds (none of these values came from the user;
they are my assumptions, listed in PARASITICS with their spreads).

    python3 v3/sim/run_stab3.py point=B            # nominal parasitics
    python3 v3/sim/run_stab3.py point=B startup=1  # also the power-up transient

Checks, each at one sample of parts / parasitics / temperature:
  loop   loop gain at the op amp output pin (Tian's method: one series
         voltage and one shunt current injection, exact for a bilateral
         loop). Every op-amp feedback path (CC/RDC local loop and the
         overall RF loop through the JFETs) passes through that pin.
         Reported: every 0 dB crossing from 0.01 Hz to 1 GHz, its phase
         margin, and the gain margin.
  step   10 mV input step (100 mV out): overshoot, ringing, settling.
  kick   1 ns current kicks into the gate and the source nodes, 0..2 us
         at 0.05 ns resolution: any ringing above 1 MHz must die away
         (decay ratio < 1) -- this is the HF parasitic-oscillation test,
         it also covers loops that don't pass through the op amp
         (JFET + lead inductance + trace capacitance).
  clip   1 kHz burst at 2.5 x the design's clean swing, then silence:
         HF energy while clipped (oscillation in current limit or at the
         rails), time to recover, and DC shift left on the coupling caps.
  startup (optional) both rails ramp 0 -> 18 V in 1 ms from a dead start.
"""
import json, math, os, re, shutil, sys, tempfile, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'sim'))
sys.path.insert(0, os.path.join(ROOT, 'v2', 'sim'))
import run_sim2 as r2  # noqa: E402
import run_sim3 as r3  # noqa: E402
from run_sim import spice_num  # noqa: E402

# name: (nominal, low, high, how it's spread, why)   -- all assumptions
PARASITICS = {
    'par_lg':    (50e-9, 10e-9, 200e-9, 'log', 'piezo leads to the gate: 1 to 20 cm of wire (amp is close to the piezo)'),
    'par_cgt':   (1e-12, 0.5e-12, 3e-12, 'lin', 'gate pad and trace to ground'),
    'par_ls':    (10e-9, 3e-9, 25e-9, 'log', 'source trace to RB / CS'),
    'par_ld':    (10e-9, 3e-9, 25e-9, 'log', 'drain trace to RD / CD'),
    'par_cst':   (2e-12, 1e-12, 5e-12, 'lin', 'source node to ground'),
    'par_cdt':   (2e-12, 1e-12, 5e-12, 'lin', 'drain node to ground'),
    'par_cinn':  (2e-12, 1e-12, 5e-12, 'lin', 'op amp IN- trace (plus the model\'s own input C)'),
    'par_crf':   (0.2e-12, 0.05e-12, 0.5e-12, 'lin', 'stray across RF (0805 resistor)'),
    'par_esl':   (10e-9, 4e-9, 25e-9, 'log', 'ESL of the electrolytics CS, CG, CD'),
    'par_esr_big': (0.05, 0.01, 0.3, 'log', 'ESR of CS and CG (2.2 mF, low-voltage)'),
    'par_esr_cd': (0.3, 0.05, 1.5, 'log', 'ESR of CD (100 uF)'),
    'par_cl':    (100e-12, 10e-12, 1e-9, 'log', 'load on OUT: a short cable or the next stage'),
    'par_lbat':  (1e-6, 0.2e-6, 3e-6, 'log', 'battery leads to the board, each rail'),
    'par_rbat':  (0.3, 0.05, 1.0, 'log', 'battery and lead resistance, each rail'),
    'par_esr_dec': (0.01, 0.003, 0.05, 'log', 'ESR of the 10 uF rail decoupling (ceramic)'),
    'par_esl_dec': (2e-9, 0.7e-9, 4e-9, 'log', 'ESL of the rail decoupling'),
    'par_cpad':  (0.5e-12, 0.3e-12, 1e-12, 'lin', 'pad and trace capacitance on every other node that touches a lead or ESL'),
    'par_cpin':  (20e-12, 10e-12, 40e-12, 'lin', 'supply pin, pad and plane capacitance at V+ and V-'),
    'par_kgbw':  (1.0, 0.7, 1.3, 'lin', 'op amp gain-bandwidth spread (scales the TI model\'s dominant-pole capacitor)'),
}
# part tolerances (multipliers), all assumptions: 1 % resistors, C0G CC 5 %, electrolytics 20 %
TOLERANCES = {'tol_rb': 0.01, 'tol_rd': 0.01, 'tol_rs1': 0.01, 'tol_rf': 0.01, 'tol_rdc': 0.01,
              'tol_rg': 0.05, 'tol_cc': 0.05, 'tol_cs': 0.2, 'tol_cg': 0.2, 'tol_cd': 0.2}

POINTS = os.path.join(ROOT, 'v3', 'docs', 'frontier_points.json')
TIMEOUT = 300
# gear with modest tolerances: the tight v2 settings stop at t = 0+ on the board netlist
TRAN_SOLVERS = ['method=gear maxord=2 reltol=1e-4', 'method=gear maxord=2', 'method=gear reltol=1e-3 abstol=1e-11']


def point_design(name):
    pts = json.load(open(POINTS))
    return dict(pts[name]['design'])


def board_cir(p, n):
    """t3_lowpower.cir with parasitics added. Each drawn element is replaced by
    name, and every name must be found, so the board netlist can't drift from
    the drawn circuit."""
    cir = open(os.path.join(ROOT, 'v3', 'circuit', 't3_lowpower.cir')).read()
    if n == 1:
        cir = '\n'.join(l for l in cir.splitlines() if not l.rstrip().endswith(';N2'))
    rep = {
        'CPZ': 'CPZ   PZ   GL   {cpz}',
        'RPZ': 'RPZ   PZ   GL   {rpz}\nLG    GL   G    {par_lg}\nCGT   G    0    {par_cgt}',
        'RG':  'RG    G    0    {rg*tol_rg}',
        'XJ1': 'XJ1   G  SJ DJ  JFE2325P  beta={beta1} vto={vto1}',
        'XJ2': 'XJ2   G  SJ DJ  JFE2325P  beta={beta2} vto={vto2}',
        'RD':  'RD    VP D      {rd*tol_rd}\nLDT   DJ D      {par_ld}\nCDT   DJ 0      {par_cdt}',
        'RB':  'RB    S  0      {rb*tol_rb}\nLST   SJ S      {par_ls}\nCST   SJ 0      {par_cst}',
        'CD':  'CD    D   CDA   {cd*tol_cd}\nRCDE  CDA CDB   {par_esr_cd}\nLCDE  CDB INN   {par_esl}',
        'XU1': 'XU1   0   INN   VP  VN  OUTA  OPAMP_OPA1692K\nVBRK  OUTA OUT  DC 0\n'
               'IBRK  0 OUTA    DC 0\nCINN  INN 0     {par_cinn}\n'
               + ('RISO  OUT OUTX   {fix_riso}\nCL    OUTX 0    {par_cl}' if p.get('fix_riso', 0) > 0
                  else 'CL    OUT 0     {par_cl}'),
        'RDC': 'RDC   OUT INN   {rdc*tol_rdc}',
        'CC':  'CC    OUT INN   {cc*tol_cc}',
        'RF':  'RF    OUT FB    {rf*tol_rf}\nCRF   OUT FB    {par_crf}',
        'RS1': 'RS1   FB  FG    {rs1*tol_rs1}',
        'CG':  'CG    FG  CGA   {cg*tol_cg}\nRCGE  CGA CGB   {par_esr_big}\nLCGE  CGB 0     {par_esl}',
        'CS':  'CS    FB  CSA   {cs*tol_cs}\nRCSE  CSA CSB   {par_esr_big}\nLCSE  CSB S     {par_esl}',
        'CVP': 'CVP   VP  CVPA  10u\nRVPE  CVPA CVPB {par_esr_dec}\nLVPE  CVPB 0    {par_esl_dec}',
        'CVN': 'CVN   VN  CVNA  10u\nRVNE  CVNA CVNB {par_esr_dec}\nLVNE  CVNB 0    {par_esl_dec}',
    }
    if n == 1:
        rep.pop('XJ2')
    seen, out = set(), []
    for line in cir.splitlines():
        tok = line.split()[0] if line.strip() else ''
        if tok in rep:
            if tok in seen:
                raise RuntimeError(f'board_cir: {tok} appears twice')
            seen.add(tok)
            out.append(rep[tok])
        else:
            out.append(line)
    missing = set(rep) - seen
    if missing:
        raise RuntimeError(f'board_cir: not found in t3_lowpower.cir: {sorted(missing)}')
    # Every real node has some capacitance. Without it, a node reached only by
    # inductors and resistors (e.g. V+ between the battery lead and the
    # decoupler's ESL) makes the transient solver fail at t = 0+.
    pads, have = [], {'0', 'G', 'SJ', 'DJ', 'OUT', 'OUTX', 'VP', 'VN'}
    for line in out:
        for l in line.splitlines():
            m = re.match(r'^L\w+\s+(\w+)\s+(\w+)', l)
            if m:
                for nd in m.groups():
                    if nd not in have:
                        have.add(nd)
                        pads.append(f'CPAD_{nd} {nd} 0 {{par_cpad}}')
    pads += ['CPIN_VP VP 0 {par_cpin}', 'CPIN_VN VN 0 {par_cpin}', 'CPAD_VPB VPB 0 {par_cpad}', 'CPAD_VNB VNB 0 {par_cpad}']
    return '\n'.join(out) + '\n* pad / pin capacitance\n' + '\n'.join(pads) + '\n'


def opamp_lib(work):
    """TI's OPA1692 model with its dominant-pole capacitor scaled by 1/par_kgbw."""
    s = open(os.path.join(ROOT, 'models', 'vendor', 'opa1692_ti_ngspice.lib')).read()
    a = 'C_C5          CLAMP MID  790.507N'
    assert a in s
    s = s.replace(a, 'C_C5          CLAMP MID  {790.507N/par_kgbw}')
    with open(os.path.join(work, 'opa1692k.lib'), 'w') as f:
        f.write(s)
    with open(os.path.join(work, 'opampk.lib'), 'w') as f:
        f.write('.SUBCKT OPAMP_OPA1692K INP INN VP VN OUT\nXU INP INN VP VN OUT OPA1692\n.ENDS\n')


HEAD = """* v3 board-level stability testbench (generated by v3/sim/run_stab3.py)
.include {work}/opa1692k.lib
.include {work}/opampk.lib
.include {root}/v3/circuit/jfe2325_param.lib
.include {work}/params.sp
.include {work}/board.cir
VSP   VPS 0  {vsp}
VSN   VNS 0  {vsn}
RBP   VPS VPB {{par_rbat}}
LBP   VPB VP  {{par_lbat}}
RBN   VNS VNB {{par_rbat}}
LBN   VNB VN  {{par_lbat}}
.options gmin=1e-16 tnom=25 itl1=1000 gminsteps=200 srcsteps=200 {opts}
.temp {temp}
"""


def build(p, work):
    r3.derive(p)
    n = int(round(p['n_jfet']))
    with open(os.path.join(work, 'board.cir'), 'w') as f:
        f.write(board_cir(p, n))
    with open(os.path.join(work, 'params.sp'), 'w') as f:
        for k, v in sorted(p.items()):
            f.write(f'.param {k} = {v:.10g}\n')
    with open(os.path.join(work, '.spiceinit'), 'w') as f:
        f.write('set ngbehavior=ps\n')
    opamp_lib(work)
    return n


def spice(work, name, body, temp, vsp='DC {vs}', vsn='DC {-vs}', opts=None, timeout=TIMEOUT):
    """Run one deck; for transients retry with the v2 solver settings until one finishes."""
    tries = [opts] if opts else TRAN_SOLVERS
    for o in tries:
        net = HEAD.format(work=work, root=ROOT, vsp=vsp, vsn=vsn, temp=temp, opts=o) + body + '\n.end\n'
        rc, log = r2.ngspice(net, work, name, timeout)
        if rc == 0 and 'aborted' not in log:
            return rc, log
    raise RuntimeError(f'{name}: no solver setting finished ({log.strip().splitlines()[-3:] if log else rc})')


def load(path):
    return np.loadtxt(path, skiprows=1, ndmin=2)


# ---------------------------------------------------------------- loop gain
def loop(work, temp):
    body = """VPZ PZ 0 DC 0
.control
set noaskquit
set wr_singlescale
alter vbrk acmag=1
ac dec 40 0.01 1G
wrdata WORK/t1.txt v(outa) i(vbrk)
alter vbrk acmag=0
alter ibrk acmag=1
ac dec 40 0.01 1G
wrdata WORK/t2.txt v(outa) i(vbrk)
.endc""".replace('WORK', work)
    rc, log = spice(work, 'loop', body, temp, opts='reltol=1e-5 vntol=1e-9 abstol=1e-14')
    a, b = load(os.path.join(work, 't1.txt')), load(os.path.join(work, 't2.txt'))
    f = a[:, 0]
    v1, i1 = a[:, 1] + 1j * a[:, 2], a[:, 3] + 1j * a[:, 4]
    v2, i2 = b[:, 1] + 1j * b[:, 2], b[:, 3] + 1j * b[:, 4]
    d = 2 * (i1 * v2 - v1 * i2) + v1 + i2
    T = -1 / (1 - 1 / d)            # checked exact on a known loop (v3/sim/check_tian.py)
    return f, T


def margins(f, T):
    """Phase margin at every 0 dB crossing and gain margin at every -180 deg
    crossing, from the UNWRAPPED phase of T (referenced to 0 deg at 1 kHz,
    where the loop is plain negative feedback). Wrapped phase would read a
    loop with 200 deg of lag as 20 deg of margin."""
    mag = 20 * np.log10(np.abs(T))
    k0 = np.searchsorted(f, 1e3)
    ph = np.degrees(np.unwrap(np.angle(T)))
    ph -= 360 * np.round(ph[k0] / 360)          # 1 kHz phase in (-180, 180]
    out = {'crossings': []}
    for k in np.where(np.diff(np.sign(mag)) != 0)[0]:
        x = mag[k] / (mag[k] - mag[k + 1])
        fc = f[k] * (f[k + 1] / f[k]) ** x
        pc = ph[k] + x * (ph[k + 1] - ph[k])
        # margin to the nearest +-180 deg (lag below the crossing, lead above it)
        pm = 180 - abs(pc) if abs(pc) <= 540 else -999.0
        out['crossings'].append({'f_hz': float(fc), 'phase_deg': float(pc), 'pm_deg': float(pm),
                                 'falling': bool(mag[k] > mag[k + 1])})
    falling = [c for c in out['crossings'] if c['falling']]
    main = falling[-1] if falling else None
    out['fc_hz'] = main['f_hz'] if main else float('nan')
    out['pm_main_deg'] = main['pm_deg'] if main else float('nan')
    out['pm_min_deg'] = min((c['pm_deg'] for c in out['crossings']), default=float('nan'))
    out['n_cross'] = len(out['crossings'])
    gm = []
    for k in range(len(f) - 1):
        for lvl in (-180.0, 180.0, -540.0):
            if (ph[k] - lvl) * (ph[k + 1] - lvl) < 0:
                gm.append(-(mag[k] + (mag[k + 1] - mag[k]) * (lvl - ph[k]) / (ph[k + 1] - ph[k])))
    out['gm_db'] = float(min(gm)) if gm else 99.0   # negative = |T| > 1 where the phase is +-180: unstable
    out['t_lf_db'] = float(mag[k0])
    out['hf_max_db'] = float(mag[f > 10 * out['fc_hz']].max()) if main else float('nan')
    return out


# ---------------------------------------------------------------- transients
def step(work, temp):
    body = """VPZ PZ 0 DC 0 PWL(0 0 10u 0 10.1u 10m)
.save v(out)
.control
set noaskquit
set wr_singlescale
tran 5n 110u 0 5n
wrdata WORK/step.txt v(out)
.endc""".replace('WORK', work)
    rc, log = spice(work, 'step', body, temp)
    d = load(os.path.join(work, 'step.txt'))
    t, y = d[:, 0], d[:, 1]
    y0 = y[t < 9.9e-6].mean()
    late = (t > 90e-6)
    yf = y[late].mean()
    dy = yf - y0
    after = t > 10e-6
    over = 100 * (np.max(y[after] - y0) / dy - 1) if dy > 0 else float('nan')
    err = np.abs(y - yf) > 0.01 * abs(dy)
    tset = (t[after & err].max() - 10.05e-6) if np.any(after & err) else 0.0
    # ringing frequency from zero crossings of (y - yf) after the edge
    z = y[after] - yf
    zc = np.where(np.diff(np.sign(z)) != 0)[0]
    ringf = (len(zc) / 2 / (t[after][zc[-1]] - t[after][zc[0]])) if len(zc) > 3 else 0.0
    return {'step_overshoot_pct': float(over), 'step_settle_us': float(1e6 * tset),
            'step_gain': float(dy / 0.01), 'step_ring_khz': float(ringf / 1e3)}


def kick(work, temp):
    """1 ns, 10 uA current kicks into G, S and IN-. Any ringing above 20 MHz must
    die away (> 50 MHz: parasitic loops). Gear at a 1 ps step: below a few GHz it neither damps a real
    ring nor hides a growing one (trapezoidal integration rings numerically
    on this circuit and stops)."""
    body = """VPZ PZ 0 DC 0
IKG 0 G   DC 0 PULSE(0 10u 5n 0.2n 0.2n 1n)
IKS 0 SJ  DC 0 PULSE(0 10u 5n 0.2n 0.2n 1n)
IKN 0 INN DC 0 PULSE(0 10u 5n 0.2n 0.2n 1n)
.save v(out) v(g) v(sj) v(dj) v(vp)
.control
set noaskquit
set wr_singlescale
tran 1p 150n 0 1p
linearize v(out) v(g) v(sj) v(dj) v(vp)
wrdata WORK/kick.txt v(out) v(g) v(sj) v(dj) v(vp)
.endc""".replace('WORK', work)
    rc, log = spice(work, 'kick', body, temp, opts='method=gear maxord=2 reltol=1e-4')
    d = load(os.path.join(work, 'kick.txt'))
    t = d[:, 0]
    dt = t[1] - t[0]
    res, worst = {}, 0.0
    for col, nm in ((1, 'out'), (2, 'g'), (3, 's'), (4, 'd'), (5, 'vp')):
        y = d[:, col] - d[:, col][t < 4e-9].mean()
        w = int(round(10e-9 / dt))  # remove what's slower than ~50 MHz: the op amp loop's own
        lp = np.convolve(np.convolve(y, np.ones(w) / w, 'same'), np.ones(w) / w, 'same')
        hf = y - lp                 # ringing (MHz) is covered by the loop gain and step tests
        a = np.sqrt(np.mean(hf[(t > 10e-9) & (t < 40e-9)] ** 2))
        b = np.sqrt(np.mean(hf[(t > 110e-9) & (t < 140e-9)] ** 2))
        ratio = b / a if a > 5e-6 else 0.0   # below 5 uV is the solver's noise floor
        res[f'kick_decay_{nm}'] = float(ratio)
        res[f'kick_hf_uv_{nm}'] = float(1e6 * a)
        worst = max(worst, ratio)
        if nm == 'g':
            seg = hf[(t > 8e-9) & (t < 60e-9)]
            spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
            f2 = np.fft.rfftfreq(len(seg), dt)
            res['kick_ring_mhz'] = float(f2[np.argmax(spec[1:]) + 1] / 1e6)
    res['kick_decay_max'] = float(worst)
    return res


def clip(work, temp, p, swing_mv, f0=20e3):
    """One cycle at 20 kHz (top of the audio band, hardest on the op amp) at
    2 x the design's clean input swing, so the output clips on both rails,
    then silence. Reports: HF (> ~5 MHz) on the output while clipped, how far
    the output goes past its rail, peak op amp output current, how long the
    output stays stuck after the burst, and the DC shift left on the output
    and the gate (the JFET gate diode conducts while the loop is open and
    charges the piezo capacitance; that drains away through RG)."""
    amp = 2.0 * swing_mv * 1e-3 * math.sqrt(2)
    t1, t2 = 10e-6, 10e-6 + 1 / f0
    body = f"""BPZ PZ 0 V=(time>{t1:g} && time<{t2:g}) ? {amp:.6g}*sin({2*math.pi*f0:.9g}*(time-{t1:g})) : 0
.save v(out) v(g) i(vbrk)
.control
set noaskquit
set wr_singlescale
tran 10n 120u 0 20n
linearize v(out) v(g) i(vbrk)
wrdata WORK/clip.txt v(out) v(g) i(vbrk)
.endc""".replace('WORK', work)
    rc, log = spice(work, 'clip', body, temp, timeout=900)
    d = load(os.path.join(work, 'clip.txt'))
    t, y, g, i = d[:, 0], d[:, 1], d[:, 2], d[:, 3]
    y0, g0 = y[t < t1 - 1e-6].mean(), g[t < t1 - 1e-6].mean()
    w = 20                                   # 0.2 us moving average
    hf = y - np.convolve(y, np.ones(w) / w, 'same')
    during = (t > t1) & (t < t2 + 5e-6)
    res = {'clip_hf_v': float(np.sqrt(np.mean(hf[during][w:-w] ** 2))),
           'clip_over_rail_v': float(np.max(np.abs(y[during])) - p['vs']),
           'clip_iout_ma': float(1e3 * np.max(np.abs(i[during])))}
    post = t > t2
    stuck = post & (np.abs(y) > p['vs'] - 1.0)
    res['clip_stuck_us'] = float(1e6 * (t[stuck].max() - t2)) if np.any(stuck) else 0.0
    end = t > 110e-6
    res['clip_dc_shift_v'] = float(y[end].mean() - y0)
    res['clip_gate_shift_mv'] = float(1e3 * (g[end].mean() - g0))
    return res


def startup(work, temp, tstop=30.0):
    """Both rails ramp 0 -> 18 V in 1 ms from a dead start (the operating
    point is solved with both rails at 0 V, so every capacitor starts empty). The coupling capacitors then charge through RD, RDC and RG, so
    the output takes seconds to come to its resting point; it must get there
    without oscillating or latching at a rail."""
    body = f"""VPZ PZ 0 DC 0
.save v(out) v(g) v(d)
.control
set noaskquit
set wr_singlescale
tran 1m {tstop} 0 2m
linearize v(out) v(g) v(d)
wrdata WORK/start.txt v(out) v(g) v(d)
.endc""".replace('WORK', work)
    # rails sit at 0 V for 10 us before the 1 ms ramp: ramping from t = 0
    # made ngspice fail its first time point on some Monte Carlo samples
    rc, log = spice(work, 'start', body, temp, vsp='PWL(0 0 10u 0 1.01m {vs})', vsn='PWL(0 0 10u 0 1.01m {-vs})',
                    timeout=600)
    d = load(os.path.join(work, 'start.txt'))
    t, y = d[:, 0], d[:, 1]
    yf = y[-1]
    off = np.abs(y - yf) > 0.1
    rail = np.abs(y) > 15
    late = t > tstop - 2.0                     # still moving at the end?
    return {'start_settle_s': float(t[off].max()) if np.any(off) else 0.0,
            'start_at_rail_s': float((t[1] - t[0]) * rail.sum()),
            'start_peak_v': float(y[np.argmax(np.abs(y))]), 'start_final_v': float(yf),
            'start_drift_end_mv': float(1e3 * np.ptp(y[late])),
            'start_hf_v': float(np.max(np.abs(np.diff(y[t > 2e-3]))))}  # 1 ms steps: a big jump = ringing/latch


# ---------------------------------------------------------------- one sample
def run(params, temp_c=25.0, keep_dir=None, do_startup=False, swing_mv=None):
    p = dict(r3.DEFAULTS)
    p.update({k: v[0] for k, v in PARASITICS.items()})
    p.update({k: 1.0 for k in TOLERANCES})
    p.update({k: float(v) for k, v in params.items()})
    if 'rf' not in params:
        r3.derive(p)
    work = keep_dir or tempfile.mkdtemp(prefix='pzs_')
    os.makedirs(work, exist_ok=True)
    m = {}
    t0 = time.time()
    try:
        build(p, work)
        if 'rf' in params:
            p['rf'] = float(params['rf'])
        with open(os.path.join(work, 'params.sp'), 'w') as f:
            for k, v in sorted(p.items()):
                f.write(f'.param {k} = {v:.10g}\n')
        try:
            f, T = loop(work, temp_c)
            mg = margins(f, T)
            m.update({k: v for k, v in mg.items() if k != 'crossings'})
            m['crossings'] = mg['crossings']
        except Exception as e:  # noqa: BLE001
            m['loop_error'] = str(e)[:200]
        for fn, args in ((step, ()), (kick, ())):
            try:
                m.update(fn(work, temp_c, *args))
            except Exception as e:  # noqa: BLE001
                m[fn.__name__ + '_error'] = str(e)[:200]
        if swing_mv:
            try:
                m.update(clip(work, temp_c, p, swing_mv))
            except Exception as e:  # noqa: BLE001
                m['clip_error'] = str(e)[:200]
        if do_startup:
            try:
                m.update(startup(work, temp_c))
            except Exception as e:  # noqa: BLE001
                m['startup_error'] = str(e)[:200]
    finally:
        if not keep_dir:
            shutil.rmtree(work, ignore_errors=True)
    m['sim_seconds'] = time.time() - t0
    need = ['pm_min_deg', 'gm_db', 'kick_decay_max', 'step_overshoot_pct']
    m['ok'] = all(k in m and isinstance(m[k], float) and math.isfinite(m[k]) for k in need)
    return m


if __name__ == '__main__':
    args = dict(a.split('=', 1) for a in sys.argv[1:])
    keep = args.pop('keep', None)
    temp = spice_num(args.pop('temp', '25'))
    su = args.pop('startup', '0') == '1'
    design = {}
    if 'point' in args:
        pts = json.load(open(POINTS))
        pt = pts[args.pop('point')]
        design = dict(pt['design']); design['rf'] = pt['rf']
        swing = pt['worst']['swing']
    else:
        swing = None
    design.update({k: spice_num(v) for k, v in args.items()})
    print(json.dumps(run(design, temp_c=temp, keep_dir=keep, do_startup=su, swing_mv=swing), indent=1))
