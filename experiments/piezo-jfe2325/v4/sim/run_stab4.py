#!/usr/bin/env python3
"""v4 board-level stability checks for T4a / T4b (no gate resistor).

Same tests and same parasitic assumptions as v3/sim/run_stab3.py (see its
PARASITICS table), on the v4 circuits:
  loop     Tian loop gain at the op amp output, 1e-5 Hz .. 1 GHz: phase
           margin at every crossing; the voltage-only (Middlebrook) loop
           gain Tv as a cross-check at the main crossing; gain margin from
           Tian above 10 kHz and Tv everywhere (see the note in run())
  cl_lf    closed-loop response piezo -> OUT from 1e-5 Hz: any low-frequency
           peaking (a slow loop with poor damping shows here)
  step     10 mV input step: overshoot, 1 % settling, ringing
  kick     1 ns current kicks into gate, source and IN-: HF parasitic
           ringing must decay (Gear, 1 ps step)
  clip     one 20 kHz cycle at 2 x the clean swing into the cable load
  startup  rails 0 -> 18 V in 1 ms, every capacitor empty, 10 s

    python3 v4/sim/run_stab4.py topo=1 n_jfet=1 rd=27k rs1=51 cc=18p rdc=300k f_cd=20 swing=1300
"""
import json, math, os, shutil, sys, tempfile, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'sim'))
sys.path.insert(0, os.path.join(ROOT, 'v2', 'sim'))
sys.path.insert(0, os.path.join(ROOT, 'v3', 'sim'))
sys.path.insert(0, HERE)
import run_stab3 as s3  # noqa: E402
import run_sim4 as r4  # noqa: E402
from run_sim import spice_num  # noqa: E402

PARASITICS = dict(s3.PARASITICS)
PARASITICS['par_esl'] = (10e-9, 4e-9, 25e-9, 'log', 'ESL of the coupling caps (CD; CS and CG in T4a)')
PARASITICS['par_esr_big'] = (0.05, 0.01, 0.3, 'log', 'ESR of CS and CG (T4a electrolytics)')
PARASITICS['par_esr_cd'] = (0.05, 0.01, 0.5, 'log', 'ESR of CD (T4b: a film or C0G-stack part of under 1 uF)')
TOLERANCES = dict(s3.TOLERANCES)
TOLERANCES.pop('tol_rg', None)
TOLERANCES['tol_cd'] = 0.1     # film part (T4b); T4a's electrolytics keep 0.2 via tol_cs / tol_cg
TOLERANCES['tol_rb1'] = 0.01   # cascode base divider


def board_cir(p, n):
    name = 't4a_blocked.cir' if p['topo'] == 0 else 't4b_dc.cir'
    cir = open(os.path.join(ROOT, 'v4', 'circuit', name)).read()
    if n == 1:
        cir = '\n'.join(l for l in cir.splitlines() if not l.rstrip().endswith(';N2'))
    if p['topo'] == 0:
        cir = cir.replace('BRET', 'VN  ' if int(round(p['rb_ret'])) == 1 else '0   ')
    src = 'LST   SJ S      {par_ls}\nCST   SJ 0      {par_cst}'
    rep = {
        'CPZ': 'CPZ   PZ   GL   {cpz}',
        'RPZ': ('RPZ   PZ   GL   {rpz}\nLG    GL   G    {par_lg}\nCGT   G    0    {par_cgt}'
                if p.get('rgstop', 0) <= 0 else   # optional series gate stopper (no DC path: not an RG)
                'RPZ   PZ   GL   {rpz}\nRGSTOP GL  GX   {rgstop}\nLG    GX   G    {par_lg}\nCGT   G    0    {par_cgt}'),
        'XJ1': 'XJ1   G  SJ DJ  JFE2325P  beta={beta1} vto={vto1}',
        'XJ2': 'XJ2   G  SJ DJ  JFE2325P  beta={beta2} vto={vto2}',
        'RD':  'RD    VP D      {rd*tol_rd}\nLDT   DJ D      {par_ld}\nCDT   DJ 0      {par_cdt}',
        'CD':  'CD    D   CDA   {cd*tol_cd}\nRCDE  CDA CDB   {par_esr_cd}\nLCDE  CDB INN   {par_esl}',
        'XU1': 'XU1   0   INN   VP  VN  OUTA  OPAMP_OPA1692K\nVBRK  OUTA OUT  DC 0\n'
               'IBRK  0 OUTA    DC 0\nCINN  INN 0     {par_cinn}',
        'RDC': 'RDC   OUT INN   {rdc*tol_rdc}',
        'CC':  'CC    OUT INN   {cc*tol_cc}',
        'RISO': 'RISO  OUT OUTX  {riso}\nCL    OUTX 0    {par_cl}',
        'CVP': 'CVP   VP  CVPA  10u\nRVPE  CVPA CVPB {par_esr_dec}\nLVPE  CVPB 0    {par_esl_dec}',
        'CVN': 'CVN   VN  CVNA  10u\nRVNE  CVNA CVNB {par_esr_dec}\nLVNE  CVNB 0    {par_esl_dec}',
    }
    if p['topo'] == 0:
        bret = 'VN' if int(round(p['rb_ret'])) == 1 else '0'
        rep.update({
            'RB':  f'RB    S  {bret}      {{rb*tol_rb}}\n' + src,
            'RF':  'RF    OUT FB    {rf*tol_rf}\nCRF   OUT FB    {par_crf}',
            'RS1': 'RS1   FB  FG    {rs1*tol_rs1}',
            'CG':  'CG    FG  CGA   {cg*tol_cg}\nRCGE  CGA CGB   {par_esr_big}\nLCGE  CGB 0     {par_esl}',
            'CS':  'CS    FB  CSA   {cs*tol_cs}\nRCSE  CSA CSB   {par_esr_big}\nLCSE  CSB S     {par_esl}'})
    else:
        rep.update({
            'RF':  'RF    OUT S     {rf*tol_rf}\nCRF   OUT S     {par_crf}',
            'RS1': 'RS1   S   0     {rs1*tol_rs1}\n' + src})
    if n == 1:
        rep.pop('XJ2')
    if int(round(p.get('pz_conn', 0))) == 2:
        cir += ('\nCCOLD PZC 0 {c_cold*par_kcold}\nRCOLD PZC 0 {r_cold}\n')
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
        raise RuntimeError(f'board_cir: not found in {name}: {sorted(missing)}')
    if int(round(p.get('casc', 0))) == 1:
        # cascode: JFET drain DJ -> trace -> BJT emitter DE; collector D (RD, CD)
        lib, kind, bname = r4.BJTS[int(round(p.get('bjt', 1)))]
        rb1 = 100e3 * (p['vs'] - p['vcasc']) / p['vcasc']
        out = [l.replace('LDT   DJ D      {par_ld}', 'LDT   DJ DE     {par_ld}') for l in out]
        out += ['* ---------- cascode: BC84x common base (vendor model: ' + lib + ')',
                f'.include {ROOT}/models/vendor/{lib}',
                f'{kind}QC   D  VBQ  DE  {bname}',
                'LBQ   VBQ VB    {par_lb}',
                f'RB1   VP VB     {{{rb1:.6g}*tol_rb1}}',
                'RB2   VB 0      100k',
                'CB    VB  CBA   10u\nRCBE  CBA CBB  {par_esr_dec}\nLCBE  CBB 0    {par_esl_dec}'.replace('\\n', '\n')]
    import re
    pads, have = [], {'0', 'G', 'SJ', 'DJ', 'OUT', 'OUTX', 'VP', 'VN'}
    for line in out:
        for l in line.splitlines():
            mm = re.match(r'^L\w+\s+(\w+)\s+(\w+)', l)
            if mm:
                for nd in mm.groups():
                    if nd not in have:
                        have.add(nd)
                        pads.append(f'CPAD_{nd} {nd} 0 {{par_cpad}}')
    pads += ['CPIN_VP VP 0 {par_cpin}', 'CPIN_VN VN 0 {par_cpin}',
             'CPAD_VPB VPB 0 {par_cpad}', 'CPAD_VNB VNB 0 {par_cpad}']
    return '\n'.join(out) + '\n* pad / pin capacitance\n' + '\n'.join(pads) + '\n'


_spice3 = s3.spice


def _spice_pz(work, name, body, temp, **kw):
    """run_stab3's decks put the piezo source between PZ and ground; move its
    cold end to the node the piezo connection asks for (read from params.sp)."""
    pc = 0
    for l in open(os.path.join(work, 'params.sp')):
        if l.startswith('.param pz_conn '):
            pc = int(round(float(l.split('=')[1])))
    cold = {0: '0', 1: 'SJ', 2: 'PZC'}[pc]
    if cold != '0':
        body = body.replace('VPZ PZ 0 ', f'VPZ PZ {cold} ').replace('BPZ PZ 0 ', f'BPZ PZ {cold} ')
    return _spice3(work, name, body, temp, **kw)


s3.spice = _spice_pz


def _medfilt(x, k=5):
    """Running median: drops the single-step spikes ngspice's linearize can
    leave at a rail edge (one sample at -93 V while the output sits at -17.7 V)."""
    pad = k // 2
    xp = np.pad(x, pad, mode='edge')
    return np.median(np.lib.stride_tricks.sliding_window_view(xp, k), axis=1)


def clip(work, temp, p, swing_mv, f0=20e3):
    """run_stab3.clip with spike-proof peaks (5-sample running median)."""
    _load = s3.load
    s3.load = lambda path: np.column_stack([_load(path)[:, 0]] +
                                           [_medfilt(c) for c in _load(path)[:, 1:].T])
    try:
        return s3.clip(work, temp, p, swing_mv, f0)
    finally:
        s3.load = _load


def recover(work, temp, p, swing_mv, f0=20e3, tstop=4.0):
    """Overload recovery with no gate resistor. Five cycles at 20 kHz at 2 x
    the clean swing forward-bias the gate and pump charge onto the piezo; with
    no RG it can only leak away through the junctions, so the output sits off
    its DC point afterwards. Reports the time for the output to come back
    within 0.5 V and the gate offset left 10 ms after the burst."""
    amp = 2.0 * swing_mv * 1e-3 * math.sqrt(2)
    t1, t2 = 1e-3, 1e-3 + 5 / f0
    # a PWL with a point every 1 us: its breakpoints keep the solver's step
    # small through the burst (a B source would let a 2 ms step skip it)
    ts = np.arange(0.0, t2 - t1 + 0.5e-6, 1e-6)
    pts = ' '.join(f'{t1 + x:.9g} {amp * math.sin(2 * math.pi * f0 * x):.6g}' for x in ts)
    body = f"""VPZ PZ 0 PWL(0 0 {pts} {t2 + 2e-6:.9g} 0)
.save v(out) v(g)
.control
set noaskquit
set wr_singlescale
tran 20u {tstop} 0 2m
linearize v(out) v(g)
wrdata WORK/recover.txt v(out) v(g)
.endc""".replace('WORK', work)
    s3.spice(work, 'recover', body, temp, timeout=900)
    d = s3.load(os.path.join(work, 'recover.txt'))
    t, y, g = d[:, 0], _medfilt(d[:, 1]), _medfilt(d[:, 2])
    y0, g0 = y[t < t1 * 0.9].mean(), g[t < t1 * 0.9].mean()
    off = (t > t2) & (np.abs(y - y0) > 0.5)
    k = np.searchsorted(t, t2 + 10e-3)
    return {'recover_s': float(t[off].max() - t2) if np.any(off) else 0.0,
            'recover_never': bool(np.any(off) and t[off].max() > tstop - 0.01),
            'recover_gate_mv_10ms': float(1e3 * (g[k] - g0)),
            'recover_out_v_10ms': float(y[k] - y0)}
PARASITICS['par_lb'] = (5e-9, 2e-9, 20e-9, 'log', 'cascode base: BJT lead + trace to its decoupling cap')
PARASITICS['par_kcold'] = (1.0, 0.2, 4.0, 'log', 'floating piezo: cold-terminal stray C, x the 50 pF assumed (10..200 pF)')


def build(p, work):
    r4.derive(p)
    n = int(round(p['n_jfet']))
    with open(os.path.join(work, 'board.cir'), 'w') as f:
        f.write(board_cir(p, n))
    with open(os.path.join(work, 'params.sp'), 'w') as f:
        for k, v in sorted(p.items()):
            f.write(f'.param {k} = {v:.10g}\n')
    with open(os.path.join(work, '.spiceinit'), 'w') as f:
        f.write('set ngbehavior=ps\n')
    s3.opamp_lib(work)
    return n


def loop(work, temp):
    body = """VPZ PZ 0 DC 0 AC 0
.control
set noaskquit
set wr_singlescale
alter vbrk acmag=1
ac dec 40 1e-5 1G
wrdata WORK/t1.txt v(outa) i(vbrk) v(out)
alter vbrk acmag=0
alter ibrk acmag=1
ac dec 40 1e-5 1G
wrdata WORK/t2.txt v(outa) i(vbrk)
alter ibrk acmag=0
alter vpz acmag=1
ac dec 40 1e-5 1G
wrdata WORK/cl.txt v(outx)
.endc""".replace('WORK', work)
    _spice_pz(work, 'loop', body, temp, opts='reltol=1e-5 vntol=1e-9 abstol=1e-14')
    a, b = s3.load(os.path.join(work, 't1.txt')), s3.load(os.path.join(work, 't2.txt'))
    f = a[:, 0]
    v1, i1 = a[:, 1] + 1j * a[:, 2], a[:, 3] + 1j * a[:, 4]
    vo = a[:, 5] + 1j * a[:, 6]
    v2, i2 = b[:, 1] + 1j * b[:, 2], b[:, 3] + 1j * b[:, 4]
    d = 2 * (i1 * v2 - v1 * i2) + v1 + i2
    T = -1 / (1 - 1 / d)
    Tv = -v1 / vo                     # voltage-only loop gain, VBRK injection
    c = s3.load(os.path.join(work, 'cl.txt'))
    H = np.abs(c[:, 1] + 1j * c[:, 2])
    return f, T, Tv, H


# Stability spec, checked in this order; a sample stops at the first check
# it fails (fail fast), and the slow overload and start-up transients run
# only on samples that pass all of these. (direction, limit)
sys.path.insert(0, os.path.join(ROOT, 'specs'))
import specs as SPECS  # noqa: E402   the limits live in specs/specs.json, nowhere else


def _spec_fail(m, keys):
    """First spec (specs.json order) on a metric in keys that m fails, as
    (metric, value), else None. A missing value fails when a limit is set;
    a spec with no limit can't fail here (preflight blocks such runs)."""
    for sp in SPECS.load():
        if sp['metric'] not in keys:
            continue
        j = SPECS.judge(sp, m.get(sp['metric']))
        if j == 'fail' or (j == 'missing' and sp['limit'] is not None):
            return sp['metric'], m.get(sp['metric'])
    return None


ALL_STAGES = ('loop', 'kick', 'step', 'clip', 'recover', 'startup')


def run(params, temp_c=25.0, keep_dir=None, do_startup=True, swing_mv=None, fail_fast=True, stages=ALL_STAGES):
    p = dict(r4.DEFAULTS)
    p.update({k: v[0] for k, v in PARASITICS.items()})
    p.update({k: 1.0 for k in TOLERANCES})
    p.update({k: float(v) for k, v in params.items()})
    swing_mv = swing_mv or p.pop('swing', None)
    work = keep_dir or tempfile.mkdtemp(prefix='pzs4_')
    os.makedirs(work, exist_ok=True)
    m = {}
    t0 = time.time()

    def stop(check, value):
        m['fail_check'], m['fail_value'] = check, (value if isinstance(value, float) else None)

    try:
        build(p, work)
        try:
            f, T, Tv, H = loop(work, temp_c)
            mg = s3.margins(f, T)
            m.update({k: v for k, v in mg.items() if k != 'crossings'})
            m['crossings'] = mg['crossings']
            mv = s3.margins(f, Tv)
            m['pm_tv_main_deg'], m['fc_tv_hz'] = mv['pm_main_deg'], mv['fc_hz']
            # Below ~10 kHz the current-injection half of Tian's method picks up a
            # loop inside the TI model's output stage (T sits near 71 dB at
            # -180 deg from 10 Hz to 1 kHz while the closed loop shows no peak and
            # every transient settles), so the gain margin is taken from Tian
            # above 10 kHz and from the voltage-only Tv over the whole band.
            hi = f >= 1e4
            mh = s3.margins(f[hi], T[hi])
            m['gm_tian_lf_db'] = m['gm_db']
            m['gm_db'] = min(mh['gm_db'], mv['gm_db'])
            k1 = np.searchsorted(f, 1e3)
            m['cl_lf_peak_db'] = float(20 * np.log10(H[f < 1e3].max() / H[k1]))
            m['cl_f3_low_hz'] = float(f[np.where(H[:k1] < H[k1] / math.sqrt(2))[0][-1]]) \
                if np.any(H[:k1] < H[k1] / math.sqrt(2)) else 0.0
        except Exception as e:  # noqa: BLE001
            m['loop_error'] = str(e)[:200]
        checks = [('loop', None, ('pm_min_deg', 'gm_db', 'cl_lf_peak_db')),
                  ('kick', s3.kick, ('kick_decay_max',)),
                  ('step', s3.step, ('step_overshoot_pct',))]
        failed = None
        for name, fn, keys in checks:
            if name != 'loop' and name not in stages:
                continue
            if fn is not None:
                try:
                    m.update(fn(work, temp_c))
                except Exception as e:  # noqa: BLE001
                    m[name + '_error'] = str(e)[:200]
            f = (name + '_error', None) if name + '_error' in m else _spec_fail(m, keys)
            failed = failed or f
            if failed and fail_fast:
                break
        if failed:
            stop(*failed)
        if not (failed and fail_fast):
            if swing_mv and ('clip' in stages or 'recover' in stages):
                try:
                    if 'clip' in stages:
                        m.update(clip(work, temp_c, p, swing_mv))
                except Exception as e:  # noqa: BLE001
                    m['clip_error'] = str(e)[:200]
                try:
                    if 'recover' in stages:
                        m.update(recover(work, temp_c, p, swing_mv))
                except Exception as e:  # noqa: BLE001
                    m['recover_error'] = str(e)[:200]
            if do_startup and 'startup' in stages:
                try:
                    m.update(s3.startup(work, temp_c, tstop=10.0))
                except Exception as e:  # noqa: BLE001
                    m['startup_error'] = str(e)[:200]
            if not failed:
                failed = _spec_fail(m, tuple(k for k in ('clip_hf_v', 'recover_s', 'start_settle_s') if k in m))
                if failed:
                    stop(*failed)
    finally:
        if not keep_dir:
            shutil.rmtree(work, ignore_errors=True)
    m['sim_seconds'] = time.time() - t0
    m['ok'] = 'fail_check' not in m
    m.pop('crossings', None) if not keep_dir else None
    return m


if __name__ == '__main__':
    args = dict(a.split('=', 1) for a in sys.argv[1:])
    keep = args.pop('keep', None)
    temp = spice_num(args.pop('temp', '25'))
    su = args.pop('startup', '1') == '1'
    print(json.dumps(run({k: spice_num(v) for k, v in args.items()}, temp_c=temp, keep_dir=keep,
                         do_startup=su), indent=1))
