"""Measure one circuit against SPEC.md with ngspice.

measure(body, facts) -> dict of results. body is the netlist from
a design module's body(); the bench around it is fixed:

  PZN -VPZ- PZI -CP- PZP       floating piezo; VPZ is the EMF every number is referred to
                                (AC 1 + 1 kHz sine, a step, or a gated 20 kHz burst per test)
  VHUM -> 1 pF -> PZP and PZN   hum
  OUT: RL 10k || CL             load (10 pF and 1 nF)

Assumptions beyond SPEC.md (named so they can be changed):
  RL = 10 k; "clean input swing" = input level (1 kHz) where THD reaches 1 %;
  phase/gain margin are judged by closed-loop peaking at 10 pF and 1 nF loads
  (<= 2.3 dB, the peaking of a 45 degree loop) plus step overshoot, because
  the loops in a slot-built circuit are not known in advance.
"""
import math, os, re, subprocess, tempfile, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(os.path.dirname(HERE), 'models')
VP_PINCH = -1.1                         # JFE2325 pinch-off, TI model typical
THD_LEVELS = [0.01, 0.0316, 0.1, 0.316, 1.0, 3.16, 10.0]   # V rms at 1 kHz
SPEC_THD_LEVELS = (0.01, 0.0316, 0.1)  # V rms, 10 to 100 mV (SPEC.md)
THD_T0 = 30e-3                          # THD analysis starts here: a 60 Hz high-pass settles first
CL_LOADS = ('10p', '1n')

# -3 dB corners, as octaves from 60 Hz and 20 kHz: 48-72 Hz and 16-24 kHz (SPEC.md)
LO_OCT = (math.log2(48 / 60), math.log2(72 / 60))
HI_OCT = (math.log2(16e3 / 20e3), math.log2(24e3 / 20e3))
FLAT_BAND = (120, 10e3)                 # passband flatness band, Hz (SPEC.md, an assumption)
OBJECTIVES = ['noise_uv', 'power_mw', 'neg_swing_v', 'hum_uv']
CONSTRAINTS = [  # name, lower, upper (SPEC.md; dc_headroom_v and idle_drift_v are stand-ins, see above)
    ('thd_pct', None, 0.01), ('gain_db', 0.0, 40.0),
    ('lo_corner_oct', LO_OCT[0], LO_OCT[1]), ('hi_corner_oct', HI_OCT[0], HI_OCT[1]),
    ('flatness_db', None, 1.0), ('passband_peak_db', None, 1.0),
    ('overshoot_pct', None, 10.0), ('sat_margin_v', 0.5, None), ('recovery_s', None, 1.0),
    ('startup_s', None, 3.0), ('dc_headroom_v', 0.5, None), ('idle_drift_v', None, 0.5)]
SLOW = ('recovery_s', 'startup_s')    # measured only when every other constraint passes


def passes(res, names):
    return all((lo is None or res[n] >= lo) and (hi is None or res[n] <= hi)
               for n, lo, hi in CONSTRAINTS if n in names)


PENALTY = {'noise_uv': 1e6, 'power_mw': 1e4, 'neg_swing_v': 0.0, 'hum_uv': 1e6,
           'thd_pct': 100.0, 'gain_db': -100.0, 'lo_corner_oct': -10.0, 'hi_corner_oct': 10.0, 'flatness_db': 100.0,
           'passband_peak_db': 100.0, 'overshoot_pct': 1000.0,
           'sat_margin_v': -10.0, 'recovery_s': 100.0, 'startup_s': 100.0, 'dc_headroom_v': -100.0,
           'idle_drift_v': 100.0}


SRC_SINE = 'VPZ PZI PZN DC 0 AC 1 SIN(0 0 1k)'
SRC_STEP = 'VPZ PZI PZN DC 0 PULSE(0 0.01 10u 100n 100n 1 2)'
SRC_DC = 'VPZ PZI PZN DC 0'


def src_burst(amp_pk):
    """20 kHz burst from 1 ms to 6 ms (100 cycles), faded in and out over 0.2 ms (a burst cannot
    switch on in zero time, and ngspice cannot step through one that does)."""
    env = 'min(1, max(0, (time - 1m) / 0.2m)) * min(1, max(0, (6m - time) / 0.2m))'
    return f'BPZ PZI PZN V = {amp_pk:.6g} * {env} * sin(6.283185307 * 20e3 * (time - 1m))'


def bench(body, src=SRC_SINE, supplies='dc', cp='1n', hum=True, gear=False):
    """hum=False drops the hum injection: with the piezo and a large-signal source it forms a loop of
    capacitors and voltage sources that ngspice cannot step through in the overload test.
    gear: the stiffer-proof integration method, for the overload and start-up transients."""
    sup = (['VP VP 0 18', 'VN VN 0 -18'] if supplies == 'dc' else
           ['VP VP 0 PWL(0 0 10m 18)', 'VN VN 0 PWL(0 0 10m -18)'])
    return '\n'.join([
        '* LADEE bench',
        f'.include {MODELS}/jfe2325_ng.lib', f'.include {MODELS}/opa1692_ti_ngspice.lib',
        f'.include {MODELS}/dio_bc847c_ngspice.lib',
        ('.options rshunt=1e13 reltol=1e-3 itl1=500 itl4=500 method=gear' if gear else
         '.options rshunt=1e13 reltol=1e-4 itl1=500 itl4=50'),
        *sup, src, f'CP PZI PZP {cp}',
        *(['VHUM HUM 0 DC 0 AC 0', 'CH1 HUM PZP 1p', 'CH2 HUM PZN 1p'] if hum else []),
        *body,
        'RL OUT 0 10k', 'CL OUT 0 10p', ''])


TIMES = []          # (label, seconds, timed out) for every ngspice call in this process


def _run(netlist, control, workdir, timeout, label='?'):
    t0 = time.time()
    out = _run1(netlist, control, workdir, timeout)
    TIMES.append((label, round(time.time() - t0, 2), out == 'TIMEOUT'))
    return out


def _run1(netlist, control, workdir, timeout):
    cir = os.path.join(workdir, 'bench.cir')
    open(os.path.join(workdir, '.spiceinit'), 'w').write('set ngbehavior=ps\n')
    open(cir, 'w').write(netlist + '.control\nset noaskquit\n' + control + '\nquit\n.endc\n.end\n')
    try:
        p = subprocess.run(['ngspice', '-b', cir], cwd=workdir, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 'TIMEOUT'
    return p.stdout + p.stderr


def _vals(out):
    return {k: float(v) for k, v in re.findall(r'^([A-Z][A-Z0-9_]*)=([-+0-9.eE]+)\s*$', out, re.M)}


def _wave(path):
    d = np.loadtxt(path)
    return d[:, 0], d[:, 1]


def _ac(cl):
    """AC sweep at load cl: gain at 1 kHz, both -3 dB corners, flatness over FLAT_BAND, peak anywhere."""
    t = cl.upper()
    return [f'alter CL {cl}', 'ac dec 40 1 10meg',
            f'meas ac g1k{t} find vdb(OUT) at=1k', f'let tgt{t} = g1k{t} - 3',
            f'meas ac flo{t} when vdb(OUT)=$&tgt{t} from=1 to=1k', f'meas ac fhi{t} when vdb(OUT)=$&tgt{t} from=1k to=10meg',
            f'meas ac fmx{t} max vdb(OUT) from={FLAT_BAND[0]} to={FLAT_BAND[1]}',
            f'meas ac fmn{t} min vdb(OUT) from={FLAT_BAND[0]} to={FLAT_BAND[1]}',
            f'meas ac pk{t} max vdb(OUT) from=1 to=10meg'] + \
           [f'echo "{k}{t}=$&{k.lower()}{t}"' for k in ('G1K', 'FLO', 'FHI', 'FMX', 'FMN', 'PK')]


def _band(a, t):
    """Corner octaves, flatness and peak from one _ac run; a corner never crossed is the sweep's end."""
    g = a[f'G1K{t}']
    flo, fhi = a.get(f'FLO{t}', 1.0), a.get(f'FHI{t}', 10e6)
    return {'lo_corner_oct': math.log2(flo / 60), 'hi_corner_oct': math.log2(fhi / 20e3),
            'f_lo_hz': flo, 'f_hi_hz': fhi,
            'flatness_db': max(abs(a[f'FMX{t}'] - g), abs(a[f'FMN{t}'] - g)) if f'FMX{t}' in a else 100.0,
            'passband_peak_db': a[f'PK{t}'] - g}


def _thd(wd, i):
    """THD (%) of thd<i>.txt: numpy FFT of the last two 1 kHz cycles, harmonics 2..10."""
    try:
        t, y = _wave(f'{wd}/thd{i}.txt')
        if t[-1] < THD_T0 + 1.99e-3:
            return 100.0
        yy = np.interp(np.linspace(THD_T0, THD_T0 + 2e-3, 4096, endpoint=False), t, y)
        f = np.abs(np.fft.rfft(yy - yy.mean()))
        h = [f[2 * n] for n in range(2, 11)]          # 1 kHz is bin 2 over 2 ms
        return 100 * math.sqrt(sum(x * x for x in h)) / max(f[2], 1e-30)
    except Exception:
        return 100.0


def _overshoot(wd, cl):
    """Step overshoot (%); 1000 if the run stopped early or the output is still swinging.

    The step is at 10 us. "Final" is the value 60 us later: long enough for a ~20 kHz
    low-pass to settle, short enough that a 60 Hz high-pass has barely drooped (taking it
    later counts the high-pass droop as overshoot)."""
    try:
        t, y = _wave(f'{wd}/step{cl}.txt')
        if t[-1] < 299e-6:
            return 1000.0
        base, fin = np.interp(9e-6, t, y), np.interp(70e-6, t, y)
        sw = fin - base
        m = (t > 10e-6) & (t < 70e-6)
        peak = (y[m] - base).max() if sw > 0 else (y[m] - base).min()
        tail = y[(t > 230e-6) & (t < 280e-6)]
        if abs(sw) < 1e-6 or tail.max() - tail.min() > 0.1 * abs(sw):
            return 1000.0
        return 100 * max(0.0, (peak - sw) / sw)
    except Exception:
        return 1000.0


def _thd_at(body, wd, amp, tag):
    """THD (%) for one 1 kHz input level (V rms)."""
    _run(bench(body), f'alter @VPZ[sin] = [ 0 {amp * math.sqrt(2):.6g} 1k ]\n'
                      f'tran 1u {THD_T0 + 2e-3:.6g} {THD_T0:.6g} 2u\nwrdata {wd}/thd{tag}.txt v(OUT)', wd, 30, f'thd{tag}')
    return _thd(wd, tag)


def _swing_bisect(body, wd, thd, steps=4):
    """Clean input swing: the coarse levels bracket the 1 % point within 3.16x; halve that bracket
    (in log) `steps` times. Interpolating across the bracket instead overestimates badly, because
    the level past clipping often fails outright and reads 100 %."""
    if thd[0] >= 1.0:
        return 0.0
    i = next((k for k in range(1, len(THD_LEVELS)) if thd[k] >= 1.0), None)
    if i is None:
        return THD_LEVELS[-1]
    lo, hi = THD_LEVELS[i - 1], THD_LEVELS[i]
    for n in range(steps):
        mid = math.sqrt(lo * hi)
        if _thd_at(body, wd, mid, f'b{n}') < 1.0:
            lo = mid
        else:
            hi = mid
    return math.sqrt(lo * hi)


def _swing(thd):
    """Input rms where THD first reaches 1 % (log interpolation between levels)."""
    if thd[0] >= 1.0:
        return 0.0
    for i in range(1, len(THD_LEVELS)):
        if thd[i] >= 1.0:
            a0, a1, t0, t1 = THD_LEVELS[i - 1], THD_LEVELS[i], max(thd[i - 1], 1e-9), thd[i]
            return 10 ** (math.log10(a0) + (math.log10(a1) - math.log10(a0)) *
                          (0 - math.log10(t0)) / (math.log10(t1) - math.log10(t0)))
    return THD_LEVELS[-1]


def stage2(body, rest_v, bamp, wd, timeout=180):
    """Overload recovery (20 kHz burst, 1-6 ms) and start-up from 0 V rails."""
    res = {}
    # The 20 kHz clipping needs a 1 us step cap. Simulate 0.1 s first; only a circuit that has not
    # recovered by then gets the full 1.2 s (the limit is 1 s).
    out = ''
    for stop in (0.1, 1.2):
        out += _run(bench(body, src=src_burst(bamp), hum=False, gear=True),
                    f'tran 1u {stop} 0 1u\nwrdata {wd}/burst.txt v(OUT)', wd, timeout, 'burst')
        try:
            t, y = _wave(f'{wd}/burst.txt')
            if t[-1] < stop - 0.01:
                raise RuntimeError('burst run stopped early')
            bad = np.where((t > 6e-3) & (np.abs(y - rest_v) > 0.01))[0]
            done = not len(bad) or bad[-1] < len(t) - 2      # back within 10 mV before the end
            res['recovery_s'] = (t[bad[-1]] - 6e-3) if len(bad) else 0.0
            if done:
                break
            res['recovery_s'] = 100.0
        except Exception:
            res['recovery_s'] = 100.0
            break
    out2 = _run(bench(body, src=SRC_DC, supplies='ramp', hum=False, gear=True), f'tran 100u 4 uic\nwrdata {wd}/start.txt v(OUT)', wd, timeout, 'startup')
    try:
        t, y = _wave(f'{wd}/start.txt')
        if t[-1] < 3.99:
            raise RuntimeError('start-up run stopped early')
        bad = np.where(np.abs(y - rest_v) > 0.1)[0]
        res['startup_s'] = t[bad[-1]] if len(bad) else 0.0
        if len(bad) and bad[-1] >= len(t) - 2:
            res['startup_s'] = 100.0
    except Exception:
        res['startup_s'] = 100.0
    return res, out + out2


def measure(body, facts, keep=None, upto=6, slow_timeout=180, swing=False):
    """Every response for one circuit, cheapest checks first; stops at the first gate it fails.

    'stage' says how far it got: 0 no DC point, 1 DC point (op amps railed),
    2 gain at 1 kHz outside 0..40 dB, 3 AC/noise/hum done, 4 drifts at idle or unstable step at 10 pF,
    5 THD done, 6 overload and start-up done (only when every other constraint passes).
    What was not reached keeps its penalty.
    keep: directory to leave the ngspice files in. upto: last stage to run (5 = the fast
    checks only: bias, AC at both loads, noise, hum, idle, step, THD at 10-100 mV). swing=True with
    upto=5 also sweeps THD to clipping for the clean input swing, without the slow tests.
    """
    wd = keep or tempfile.mkdtemp(prefix='ladee_')
    TIMES.clear()
    res = dict(PENALTY)
    res.update({'parts': facts['parts'], 'opamps': facts['opamps'], 'stage': 0, 'times': TIMES})

    # 1. DC operating point
    nodes = sorted({n for j in facts['jfets'] + facts.get('bjts', []) + facts.get('opamp_inputs', []) for n in j} | {'OUT'} |
                   ({'O1', 'O2'} if any(' O1 ' in f' {l} ' for l in body) else set()))
    c = ['op', 'echo "IVP=$&i(VP)"', 'echo "IVN=$&i(VN)"']
    c += [f'echo "V_{n}=$&v({n})"' for n in nodes if n not in ('VP', 'VN', '0')]
    v = _vals(_run(bench(body), '\n'.join(c), wd, 10, 'op'))
    if any(k not in v for k in ('IVP', 'IVN', 'V_OUT')):
        return res
    idle = facts['opamps'] % 2            # unused half of a dual OPA1692 still draws current
    res['power_mw'] = 18e3 * (abs(v['IVP']) + abs(v['IVN'])) + idle * 36 * 0.65
    sat = []
    for gn, sn, dn in facts['jfets']:
        vg, vs, vd = (v.get(f'V_{n}', 18.0 if n == 'VP' else 0.0) for n in (gn, sn, dn))
        vgs, vds = vg - vs, vd - vs
        sat.append(vds - (vgs - VP_PINCH) if vgs > VP_PINCH + 0.02 else -10.0)
    for bn, cn, en in facts.get('bjts', []):   # BC847C cascode: on, and VCE - 0.2 V counted like VDS - VDSsat
        vb, vc, ve = (v.get(f'V_{n}', 18.0 if n == 'VP' else 0.0) for n in (bn, cn, en))
        sat.append(vc - ve - 0.2 if vb - ve > 0.4 else -10.0)
    res['sat_margin_v'] = min(sat)
    res['dc_headroom_v'] = min(18.0 - abs(v[f'V_{n}']) for n in ('OUT', 'O1', 'O2') if f'V_{n}' in v)
    # how far the op-amp loops are from balance at DC: uV when they work, volts when an output is railed
    res['dc_error_v'] = max([abs(v.get(f'V_{a}', 0.0) - v.get(f'V_{n}', 0.0)) for a, n in facts.get('opamp_inputs', [])] or [0.0])
    res['stage'] = 1
    if res['dc_headroom_v'] < 0.5:
        # How far past the rails the loops want to go: re-solve DC with rail-less ideal op amps
        ideal = [l.replace(' OPA1692', ' OPIDEAL') for l in body] + [
            '.subckt OPIDEAL P N VCC VEE OUT', 'E1 OUT 0 P N 1e5', '.ends']
        outs = [n for n in ('OUT', 'O1', 'O2') if f'V_{n}' in v]
        w = _vals(_run(bench(ideal), '\n'.join(['op'] + [f'echo "V_{n}=$&v({n})"' for n in outs]), wd, 10, 'op-ideal'))
        if all(f'V_{n}' in w for n in outs):
            res['dc_overdrive_v'] = max(abs(w[f'V_{n}']) for n in outs) - 17.5
        return res

    # 2. gain and band at 10 pF
    a = _vals(_run(bench(body), '\n'.join(_ac('10p')), wd, 10, 'ac10p'))
    if 'G1K10P' not in a:
        return res
    g = a['G1K10P']
    res['gain_db'] = g
    res.update(_band(a, '10P'))         # corners are those at the 10 pF load
    res['stage'] = 2
    if not 0 <= g <= 40:
        return res

    # 3. 1 nF load, noise, hum
    c = _ac('1n') + ['alter CL 10p', 'noise v(OUT) VPZ dec 20 20 20k 1', 'echo "NOISE=$&onoise_total"',
                     'alter VPZ ac=0', 'alter VHUM ac=1', 'ac lin 3 59 61', 'meas ac hum find vm(OUT) at=60',
                     'echo "HUM=$&hum"']
    b = _vals(_run(bench(body), '\n'.join(c), wd, 15, 'ac1n+noise'))
    if any(k not in b for k in ('G1K1N', 'NOISE', 'HUM')):
        return res
    b1 = _band(b, '1N')                 # at 1 nF: flatness and peaking must hold too
    res['flatness_db'] = max(res['flatness_db'], b1['flatness_db'])
    res['passband_peak_db'] = max(res['passband_peak_db'], b1['passband_peak_db'])
    res['noise_uv'] = b['NOISE'] / 10 ** (g / 20) * 1e6    # output noise 20 Hz-20 kHz / 1 kHz gain
    res['hum_uv'] = b['HUM'] / 10 ** (g / 20) * 1e6
    res['stage'] = 3
    if upto <= 3:
        return res

    # 4. idle: 5 ms from the DC point with no input. A DC point the circuit runs away from
    #    (latch-up, slow oscillation) or a transient ngspice cannot even integrate fails here.
    _run(bench(body, src=SRC_DC), f'tran 5u 5m 0 10u\nwrdata {wd}/idle.txt v(OUT)', wd, 20, 'idle')
    try:
        t, y = _wave(f'{wd}/idle.txt')
        res['idle_drift_v'] = float(np.abs(y - v['V_OUT']).max()) if t[-1] >= 4.99e-3 else 100.0
    except Exception:
        res['idle_drift_v'] = 100.0
    if res['idle_drift_v'] > 0.5:
        res['stage'] = 4
        return res
    # step at both loads; an oscillating 10 pF step makes every transient below meaningless
    st = []
    for cl in CL_LOADS:
        st += [f'alter CL {cl}', 'tran 0.2u 300u 0 0.5u', f'wrdata {wd}/step{cl}.txt v(OUT)']
    _run(bench(body, src=SRC_STEP), '\n'.join(st), wd, 20, 'step')
    ov = {cl: _overshoot(wd, cl) for cl in CL_LOADS}
    res['overshoot_pct'] = max(ov.values())
    res['stage'] = 4
    if ov['10p'] >= 1000 or upto <= 4:
        return res

    # 5. THD per level, stopping once it reaches 1 % (upto=5: only SPEC.md's 10-100 mV levels)
    thd = []
    for i, amp in enumerate(THD_LEVELS if upto > 5 or swing else SPEC_THD_LEVELS):
        _run(bench(body), f'alter @VPZ[sin] = [ 0 {amp * math.sqrt(2):.6g} 1k ]\n'
                          f'tran 1u {THD_T0 + 2e-3:.6g} {THD_T0:.6g} 2u\nwrdata {wd}/thd{i}.txt v(OUT)', wd, 30, f'thd{i}')
        thd.append(_thd(wd, i))
        if thd[-1] >= 1.0:
            break
    thd += [100.0] * (len(THD_LEVELS) - len(thd))
    res['thd_pct'] = max(thd[THD_LEVELS.index(x)] for x in SPEC_THD_LEVELS)
    res['stage'] = 5
    if upto <= 5:
        if swing:
            res['neg_swing_v'] = -_swing_bisect(body, wd, thd)
            res['thd_levels'] = thd
        return res
    swing = _swing_bisect(body, wd, thd)
    res['neg_swing_v'] = -swing
    res['thd_levels'] = thd
    res['stage'] = 5
    if swing <= 0 or not passes(res, [c[0] for c in CONSTRAINTS if c[0] not in SLOW]):
        return res

    # 6. overload recovery and start-up (slow): only for candidates that pass everything else
    res.update(stage2(body, v['V_OUT'], 2 * swing * math.sqrt(2), wd, slow_timeout)[0])
    res['stage'] = 6
    return res
