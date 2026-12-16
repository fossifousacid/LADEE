"""Simulations that measure every requirement in SPEC.md for one design at
one process/temperature point, with ngspice.

    run(params, temp_c=25.0)  ->  dict of metrics

params holds the design variables (circuit.DEFAULT keys) and the process
values (idss, vp, d_idss, d_vp, cpz, gmin, m_<part> tolerances ...).
The checks run cheapest first; with params['stop_at_fail'] true the run
stops at the first failed requirement and names it in 'fail_check'.

Every limit lives in LIMITS below, written from SPEC.md. Every choice that
SPEC.md does not make (how a quantity is measured) is marked ASSUMPTION.
"""
import math, os, re, shutil, subprocess, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
import sys
sys.path.insert(0, HERE)
import circuit  # noqa: E402

circuit.MODELS = os.path.join(ROOT, 'models')
NGSPICE = os.environ.get('NGSPICE', 'ngspice')

# --------------------------------------------------------------------------
# Limits, from SPEC.md (rev at commit 913680c). Units in the names.
LIMITS = {
    'thd_pct_max': 0.01,          # THD <= 0.01 %, 1 kHz, 10 to 100 mV rms in
    'low_db_min': -3.0,           # >= -3 dB at 60 Hz rel. 1 kHz
    'gain_db_lo': 19.0, 'gain_db_hi': 21.0,   # 19 to 21 dB at 1 kHz
    'high_db_min': -3.0,          # >= -3 dB at 20 kHz rel. 1 kHz
    'peak_db_max': 1.0,           # passband peaking <= 1 dB
    'cap_max_f': 47e-6,           # largest capacitor <= 47 uF
    'vds_sat_min': 0.5,           # JFET VDS above saturation >= 0.5 V, idle
    'pm_deg_min': 45.0,           # phase margin >= 45 deg, load 10 pF to 1 nF
    'gm_db_min': 6.0,             # gain margin >= 6 dB, same
    'overshoot_pct_max': 10.0,    # step overshoot <= 10 %
    'recovery_s_max': 1.0,        # overload recovery <= 1 s
    'startup_s_max': 3.0,         # start-up <= 3 s to within 0.1 V of rest
    'settle_v': 0.1,              # "within 0.1 V of rest" (start-up; ASSUMPTION: also recovery)
    # not in SPEC.md: datasheet absolute maximum, checked as a safety rail
    'vds_abs_max': 30.0,          # JFE2325 VDS / VGD rating (ti.com product page)
}
LOADS = (10e-12, 1e-9)            # output load extremes for stability (SPEC.md*)
THD_LEVELS = (0.01, 0.0316, 0.1)   # V rms in: the two ends of the requirement and one between
SWEEP = [10 ** (k / 5) * 0.01 for k in range(16)]   # 10 mV .. 10 V rms, 5/decade

TNOM = 27.0     # model files' nominal temperature
# SPICE puts GMIN across every junction; at the default 1e-12 S that acts as a
# 1 TOhm drain-gate leak with no temperature dependence, which floats the gates
# to VGS ~ +0.5 V at -40 C. The leak comes from the JFET model's own drain-gate
# switch instead (plus an optional extra gleak25, 0 by default), so GMIN is
# set small enough not to matter.
GMIN = 1e-14
# The op-amp macromodel has internal nodes that are left with no DC path when
# its switches open, which makes the matrix singular at some operating
# points. A 1 POhm shunt from every node to ground removes that; it is 1000x
# weaker than the gate holder (solve_op) and 1e8x weaker than any resistor in
# the design, so it changes no result here.
RSHUNT = 1e15
# Rest-point agreement between decks. The transient decks hold the gates
# with 1 Tohm instead of the AC decks' 1e12 H, so a gate can sit a few mV
# from the AC decks' point when the leak at that drain voltage is of the same
# order (seen: 1.9 mV at a gate, and 19.5 mV, 0.7 %, at a 2.7 V drain with
# the gates near conduction at -40 C); a false operating point is off by
# volts. ASSUMPTION: agreement within 10 mV or 2 % of the node voltage,
# whichever is larger. Nothing judged on a transient deck depends on the rest
# point that finely: the step is small-signal, and recovery and start-up are
# judged at the output, which CIN keeps apart from the drain levels.
OP_TOL = 10e-3
OP_RTOL = 0.02


# --------------------------------------------------------------------------
def process_from(params):
    """Turn the flat params into the per-JFET process dict.

    idss, vp     : the pair's mean IDSS (A) and pinch-off magnitude (V)
    d_idss, d_vp : mismatch: J1 = mean*(1+d_idss/2), J2 = mean*(1-d_idss/2);
                   vp likewise with +-d_vp/2 (V)
    """
    idss = params.get('idss', 360e-6)
    vp = abs(params.get('vp', 1.0))
    di = params.get('d_idss', 0.0)
    dv = params.get('d_vp', 0.0)
    p = {'idss1': idss * (1 + di / 2), 'idss2': idss * (1 - di / 2),
         'vp1': vp + dv / 2, 'vp2': vp - dv / 2,
         'cpz': params.get('cpz', 1e-9),
         'par_scale': params.get('par_scale', 1.0)}
    # gate leakage at 25 C (S, drain to gate), ASSUMPTION: the product page
    # gives input impedance > 400 GOhm, so 2.5 pS is the worst case; doubles
    # every 10 C. Scaled to temperature in run().
    p['gleak25'] = params.get('gleak25', 0.0)
    for k, v in params.items():
        if k.startswith('m_'):
            p[k] = v
    return p


def design_from(params):
    return {k: params[k] for k in circuit.ALL_KEYS if k in params}


# --------------------------------------------------------------------------
class Ng:
    """One scratch directory per run; ngspice reads .spiceinit from it."""

    def __init__(self, temp_c, gmin=GMIN):
        self.dir = tempfile.mkdtemp(prefix='pz_')
        self.temp = temp_c
        self.gmin = gmin
        self.nodeset = ''      # filled by m_op, used by every later deck
        self.solver = 'klu'
        self.reltol, self.abstol = 1e-4, 1e-13
        with open(os.path.join(self.dir, '.spiceinit'), 'w') as f:
            f.write('set ngbehavior=ps\nset num_threads=1\n')

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def run(self, body, control, timeout=None, retry=True):
        noise = bool(re.search(r'^noise ', control, re.M))
        first = 'sparse' if noise else self.solver
        out, vals = self._attempt(first, body, control, timeout, retry)
        if retry and not noise and _op_failed(out):
            # NOTE: the rest point is sometimes found only with KLU (solve_op
            # falls back to it), and a later deck can then fail under KLU
            # where the sparse solver runs, or the other way round. One retry
            # with the other solver; the rest-point check still applies.
            other = 'klu' if first == 'sparse' else 'sparse'
            self.solver_retries = getattr(self, 'solver_retries', 0) + 1
            out2, vals2 = self._attempt(other, body, control, timeout, retry)
            if not _op_failed(out2):
                out, vals = out2, vals2
        return out, vals

    def _attempt(self, solver, body, control, timeout, retry):
        keep, self.solver = self.solver, solver
        try:
            out, vals = self._run_checked(body, control, timeout)
            if retry and re.search(r'^tran ', control, re.M) and 'imestep too small' in out and 'cshunt' not in body:
                # ASSUMPTION/NOTE: one retry with 1 fF from every node to ground
                # (.options cshunt), far below the board parasitics already in
                # the netlist. Some corners (gates near forward conduction at
                # -40 C) stall the vendor op-amp model's first steps without it.
                # Not used where the vendor model clips (retry=False): there the
                # retry crawls for minutes and the run goes to OPBEH instead.
                self.retries = getattr(self, 'retries', 0) + 1
                out, vals = self._run_checked(body + '.options cshunt=1e-15\n', control, timeout)
                if 'imestep too small' in out:
                    # NOTE: then once more with trapezoidal integration (the
                    # JFET-cascode topologies 5 and 6 stall under Gear in their
                    # first nanoseconds; trapezoidal runs them)
                    self.retries += 1
                    self.trap = True
                    try:
                        out, vals = self._run_checked(body + '.options cshunt=1e-15\n', control, timeout)
                    finally:
                        self.trap = False
                if 'imestep too small' in out:
                    # NOTE: last, once more under Gear with ngspice's default
                    # reltol (1e-3, this deck only). The JFET-cascode
                    # topologies 5 and 6 stall at t < 1 ns in the step test
                    # under both integration methods at reltol 1e-4 and run
                    # at 1e-3. Only a deck that would otherwise fail gets
                    # here; the rest-point check still applies.
                    self.retries += 1
                    keep_rt, self.reltol = self.reltol, 1e-3
                    try:
                        out, vals = self._run_checked(body + '.options cshunt=1e-15\n', control, timeout)
                    finally:
                        self.reltol = keep_rt
        finally:
            self.solver = keep
        return out, vals

    def _run_checked(self, body, control, timeout=None):
        ref = getattr(self, 'op_ref', None)
        if ref and 'uic' not in control:
            # Every deck after the rest point re-solves it first and must land
            # on the same point (within OP_TOL at every named node); otherwise
            # the deck counts as failed (a false operating point is a failure,
            # not a result).
            pre = 'op\n' + ''.join(f'let o_{n} = v({n})\necho "OPV {n} $&o_{n}"\n' for n in ref)
            out, vals = self._run(body, pre + control, timeout)
            got = dict(re.findall(r'^OPV (\w+) (\S+)', out, re.M))
            bad = [n for n in ref if not (_isnum(got.get(n, 'x')) and abs(float(got[n]) - ref[n]) < max(OP_TOL, OP_RTOL * abs(ref[n])))]
            if bad:
                out += f'\nOPCHECK FAILED at {",".join(bad[:4])} ' + ' '.join(f'{n}:{got.get(n)}vs{ref[n]:.6g}' for n in bad[:4]) + '\n'
                self.why = f'deck rest point moved at {",".join(bad[:4])}'
            return out, vals
        return self._run(body, control, timeout)

    def _run(self, body, control, timeout=None):
        timeout = DECK_TIMEOUT if timeout is None else timeout
        opts = (f'.options temp={self.temp} tnom={TNOM} gmin={self.gmin:g} {self.solver} '
                f'rshunt={RSHUNT:g} reltol={self.reltol:g} abstol={self.abstol:g} vntol=1e-7 itl1=500 itl4=100\n')
        if re.search(r'^tran ', control, re.M):
            # ASSUMPTION/NOTE: Gear (BDF2) integration for every transient.
            # Trapezoidal stalls on the JFET model's gate-leak switch within
            # 10 ns of t = 0 ('timestep too small'); Gear runs. Step overshoot
            # is cross-checked against the AC closed-loop peaking.
            opts += '.options method=trap\n' if getattr(self, 'trap', False) else '.options method=gear maxord=2\n'
        text = '* pz\n' + opts + body + self.nodeset + '.control\nset wr_singlescale\nset wr_vecnames\n' + \
            control + '\nquit\n.endc\n.end\n'
        path = os.path.join(self.dir, 'deck.cir')
        open(path, 'w').write(text)
        # no stale results: a failed run must not leave the last run's table
        for fn in os.listdir(self.dir):
            if fn.endswith('.dat'):
                os.remove(os.path.join(self.dir, fn))
        try:
            r = subprocess.run([NGSPICE, '-b', 'deck.cir'], cwd=self.dir, capture_output=True,
                               text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            self.timeouts = getattr(self, 'timeouts', 0) + 1
            return 'failed: timeout', {}
        out = r.stdout + r.stderr
        vals = dict(re.findall(r'^VAL (\w+) (\S+)', out, re.M))
        return out, {k: float(v) for k, v in vals.items() if _isnum(v)}

    def table(self, name):
        p = os.path.join(self.dir, name)
        if not os.path.exists(p):
            return None
        with open(p) as f:
            head = f.readline().split()
        data = np.loadtxt(p, skiprows=1, ndmin=2)
        return {h: data[:, i] for i, h in enumerate(head)}


def _isnum(s):
    try:
        float(s)
        return True
    except ValueError:
        return False


# --------------------------------------------------------------------------
# individual measurements
def m_static(d):
    caps = circuit.caps_list(d)
    return {'cap_max': max(caps.values())}


OP_NODES = circuit.op_nodes({'topo': 1})   # set per design by solve_op (circuit.op_nodes)


HOLD_L = 1e12    # gate holder inductance (H); see solve_op and circuit.netlist


# gate voltages searched for the leak balance (V to ground)
GATE_LO, GATE_HI = -0.5, 2.5
GATE_WIDE = (-15.0, 15.0)   # fallback gate search range (solve_op), inside the +-18 V rails


def _gate_sweep(ng, net, dv=0.0, lo=GATE_LO, hi=GATE_HI, step=0.005):
    """Gates forced, G2 = G1 + dv, G1 swept lo..hi. A DC sweep continues
    from each point to the next, so it converges where a cold op may not.
    Returns (vg1, ig1, ig2): current pushed into each gate by its
    surroundings (positive charges the gate up)."""
    body = net + f'VFG1 G1 0 DC 0\nEFG2 G2X 0 G1 0 1\nVOFF G2Y G2X DC {dv:.9g}\nVMG2 G2Y G2 DC 0\n'
    nodes = ' '.join(f'v({n})' for n in OP_NODES)
    ctl = f'dc VFG1 {lo:.9g} {hi:.9g} {step:.9g}\nwrdata sweep.txt i(VFG1) i(VMG2) {nodes}\n'
    ng.run(body, ctl, timeout=60)
    t = ng.table('sweep.txt')
    if t is None or len(t[list(t)[0]]) < 3:
        return None
    k = list(t)
    ng.sweep_nodes = {n: t[k[3 + i]] for i, n in enumerate(OP_NODES)}
    return t[k[0]], t[k[1]], t[k[2]]


def _root(x, y):
    """First sign change of y(x), interpolated on log|y| (junction currents
    are near-exponential in voltage), or None."""
    for i in range(len(x) - 1):
        if y[i] == 0:
            return x[i]
        if y[i] * y[i + 1] < 0:
            a, b = abs(y[i]), abs(y[i + 1])
            return x[i] + (x[i + 1] - x[i]) * a / (a + b)
    return None


def _forced(ng, net, g1, g2):
    """Operating point with both gates forced by sources. Returns (ok, v)
    with v['ig1'], v['ig2'] the current the circuit pushes into each gate.
    Tight tolerances: the gate currents are ~1e-13 A."""
    keep = ng.reltol, ng.abstol
    ng.reltol, ng.abstol = 1e-6, 1e-17
    try:
        return _forced_run(ng, net, g1, g2)
    finally:
        ng.reltol, ng.abstol = keep


def _forced_run(ng, net, g1, g2):
    body = net + f'VFG1 G1 0 DC {g1:.9g}\nVFG2 G2 0 DC {g2:.9g}\n'
    ctl = 'op\n'
    for n in OP_NODES:
        ctl += f'let x_{n} = v({n})\necho "VAL {n} $&x_{n}"\n'
    ctl += ('let x_ig1 = i(VFG1)\necho "VAL ig1 $&x_ig1"\nlet x_ig2 = i(VFG2)\necho "VAL ig2 $&x_ig2"\n'
            'let x_ipos = -i(VPOS)\necho "VAL ipos $&x_ipos"\nlet x_ineg = i(VNEG)\necho "VAL ineg $&x_ineg"\n')
    return _op_try(ng, body, ctl, 'ig1')


def _balance(ng, net, r1, r2):
    """Newton's method (finite-difference Jacobian) on the two gate currents
    of a network whose op amps are sources, gates forced: well conditioned,
    unlike the floating gates themselves. Returns (r1, r2, v) or None."""
    # Gate conductance at balance is 1e-11..1e-9 S, the two gates are coupled
    # about as strongly as each to itself (common sources), and ngspice
    # resolves a gate current to 1e-16..1e-13 A. So: difference step 3 mV,
    # Newton with step halving when the currents grow, and stop when the
    # Newton step is under 1 mV (or both currents under 1e-15 A). A 1 mV gate
    # error moves the JFET current by about 0.2 %.
    h = 3e-3
    best = None
    ok, v = _forced(ng, net, r1, r2)
    if not ok:
        return None
    for _ in range(20):
        ng.nodeset = '.nodeset ' + ' '.join(f'v({n})={v[n]:.9g}' for n in OP_NODES if n not in ('G1', 'G2')) + '\n'
        f = np.array([v['ig1'], v['ig2']])
        ok1, v1 = _forced(ng, net, r1 + h, r2)
        ok2, v2 = _forced(ng, net, r1, r2 + h)
        if not (ok1 and ok2):
            return None
        J = np.array([[v1['ig1'] - f[0], v2['ig1'] - f[0]],
                      [v1['ig2'] - f[1], v2['ig2'] - f[1]]]) / h
        try:
            step = -np.linalg.solve(J, f)
        except np.linalg.LinAlgError:
            return None
        err = 0.0 if np.all(np.abs(f) < 1e-15) else float(np.max(np.abs(step)))
        if best is None or err < best[0]:
            best = (err, r1, r2, v)
        if err < 1e-3:
            break
        step = np.clip(step, -0.02, 0.02)
        for _half in range(5):
            ok, vn = _forced(ng, net, r1 + step[0], r2 + step[1])
            if ok and max(abs(vn['ig1']), abs(vn['ig2'])) < max(abs(f[0]), abs(f[1])):
                break
            step = step / 2
        if not ok:
            return None
        r1, r2, v = r1 + step[0], r2 + step[1], vn
    err, r1, r2, v = best
    if err >= 1e-3:
        return None
    v['gate_err_v'] = err
    v['ig_resid'] = max(abs(v['ig1']), abs(v['ig2']))
    return r1, r2, v


def solve_op(ng, d, p):
    """DC operating point of the real circuit.

    With no gate resistor each gate sits where the currents into it balance:
    the model's drain-gate leakage (steep in VDS) against the gate-source
    junction. The gate conductance there is 1e-13 S or less. ngspice judges
    convergence by how much node voltages change, not by the current error at
    each node, so on such a node it can report convergence far from the
    balance; and the TI op-amp macromodel has switches and IF() sources that
    make a cold start fail. So the balance is found with the gates forced
    (well conditioned), and the op amps apart (they are AC-coupled to the
    drains, so their DC state depends on the JFETs only through a small load
    current):
      1. JFET network, op-amp outputs as 0 V sources, gates forced and swept
         together (a DC sweep converges by continuation): each gate's balance
         is near where its current crosses zero. Newton's method on the two
         gate currents then finds the balance (|Ig| < 1e-15 A or step < 0.1 mV).
      2. Op amps alone, the JFETs replaced by sources at their source voltages.
      3. Step 1's Newton again with the op-amp outputs from 2, until those
         outputs change by under 0.1 mV.
      4. Whole circuit, started (.nodeset) from 2 and 3, each gate held at its
         balance voltage through a 1e12 H inductor: exact at DC, and an open
         circuit at every frequency analysed (6e12 ohm at 1 Hz). Every later
         analysis keeps the holder (circuit.netlist), except start-up, which
         has none.
    Any step not converging, or a gate with no balance in GATE_LO..GATE_HI, is a
    failure (LESSONS), with the reason in ng.why."""
    global OP_NODES, GATE_LO, GATE_HI
    topo = circuit.topo_of(d)
    OP_NODES = circuit.op_nodes(d)
    GATE_LO, GATE_HI = circuit.GATE_RANGE[topo]
    ideal = topo in circuit.IDEAL_SPLIT
    p.pop('hold', None)
    ng.nodeset = ''
    # topo 7: the op amps hold the drains, so the split search keeps them in
    # the circuit as ideal amplifiers and skips the op-amps-alone step
    oa = ('ideal', 'ideal') if ideal else (0.0, 0.0)
    net = circuit.netlist(d, p, src='VPZ PZP PZN DC 0', opamps_as=oa)
    sw = None
    for solver in ('sparse', 'klu'):
        ng.solver = solver
        sw = _gate_sweep(ng, net, lo=GATE_LO, hi=GATE_HI)
        if sw is not None:
            break
    if sw is None:
        ng.why = 'op: gate sweep did not converge'
        return None
    r1, r2 = _root(sw[0], sw[1]), _root(sw[0], sw[2])
    if (r1 is None or r2 is None) and (GATE_LO, GATE_HI) != GATE_WIDE:
        # NOTE: the per-topology range was set for the default designs; the
        # optional branches and wider part ranges of the searches move the
        # sources, and the gates with them, outside it (topology 4 designs
        # with real rest points near +8 V failed here). Only when the
        # narrow range has no balance: once more over GATE_WIDE, inside the
        # rails. Designs that balance in the narrow range are unchanged.
        GATE_LO, GATE_HI = GATE_WIDE
        sw2 = _gate_sweep(ng, net, lo=GATE_LO, hi=GATE_HI)
        if sw2 is not None:
            sw = sw2
            r1, r2 = _root(sw[0], sw[1]), _root(sw[0], sw[2])
    if r1 is None or r2 is None:
        ng.why = 'op: a gate has no balance point in the searched range'
        return None
    vm = 0.5 * (r1 + r2)
    ng.nodeset = '.nodeset ' + ' '.join(
        f'v({n})={np.interp(vm, sw[0], ng.sweep_nodes[n]):.9g}' for n in OP_NODES
        if n not in ('G1', 'G2')) + '\n'
    vo = vj = None
    for _ in range(4):
        res = _balance(ng, circuit.netlist(d, p, src='VPZ PZP PZN DC 0', opamps_as=oa), r1, r2)
        if res is None:
            ng.why = f'op: gate balance not found (near {r1:.3f}, {r2:.3f} V)'
            ng.nodeset = ''
            return None
        r1, r2, vj = res
        if ideal:
            vo = vj
            break
        jn = ng.nodeset
        ng.nodeset = ''
        good, vo = _op_once(ng, circuit.netlist(d, p, src='VPZ PZP PZN DC 0', jfets_as=(vj['S1'], vj['S2'])))
        if not good:
            ng.why = 'op: op amps alone did not converge'
            return None
        new = (vo['AO'], vo['BO'])
        moved = max(abs(new[0] - oa[0]), abs(new[1] - oa[1]))
        oa = new
        ng.nodeset = jn
        if moved < 1e-4:
            break
    if not (GATE_LO <= r1 <= GATE_HI and GATE_LO <= r2 <= GATE_HI):
        ng.why = 'op: a gate has no balance point in the searched range'
        return None
    start = {n: vj[n] for n in OP_NODES}
    for n in circuit.op_side(d):
        start[n] = vo[n]
    start['G1'], start['G2'] = r1, r2
    p['hold'] = (r1, r2, 'L')
    ng.nodeset = '.nodeset ' + ' '.join(f'v({n})={x:.9g}' for n, x in start.items()) + '\n'
    good, v = _op_once(ng, circuit.netlist(d, p, src='VPZ PZP PZN DC 0'), dump=True)
    drift = max(abs(v[n] - start[n]) for n in OP_NODES) if good else 0.0
    if not good or drift > 0.01:
        ng.why = ('op: whole circuit did not converge from the split solution' if not good else
                  f'op: whole circuit moved {drift*1e3:.0f} mV from the split solution')
        p.pop('hold', None)
        ng.nodeset = ''
        return None
    v['ig_resid'] = vj['ig_resid']
    # Every later deck starts from every node of this solution, op-amp
    # macromodel internals included, and is checked against it (Ng.run).
    allv = _read_all(ng)
    ng.nodeset = _nodeset_lines(allv)
    ng.op_ref = {n: v[n] for n in OP_NODES}
    ng.allv = allv
    return v


def _read_all(ng):
    out = {}
    path = os.path.join(ng.dir, 'allv.txt')
    if not os.path.exists(path):
        return out
    for line in open(path):
        k, _, x = line.partition(' = ')
        k = k.strip()
        if k and '#' not in k and _isnum(x.strip()):
            out[k] = float(x)
    return out


def _nodeset_lines(allv, extra=None):
    items = dict(allv)
    items.update(extra or {})
    parts = [f'v({k})={x:.9g}' for k, x in items.items()]
    return ''.join('.nodeset ' + ' '.join(parts[i:i + 8]) + '\n' for i in range(0, len(parts), 8))


def _op_once(ng, net, dump=False):
    """One DC operating point of a complete netlist."""
    ctl = 'op\n' + ('print all > allv.txt\n' if dump else '')
    for n in OP_NODES:
        ctl += f'let x_{n} = v({n})\necho "VAL {n} $&x_{n}"\n'
    ctl += 'let x_ipos = -i(VPOS)\necho "VAL ipos $&x_ipos"\nlet x_ineg = i(VNEG)\necho "VAL ineg $&x_ineg"\n'
    return _op_try(ng, net, ctl, 'ipos')


# Solver attempts for every operating point, in order. Sparse converged on
# every case tried; KLU and extra gmin/source steps are fall-backs.
OP_TRIES = (('sparse', ''), ('klu', ''))


def _op_failed(out):
    """ngspice prints 'Warning: Dynamic gmin stepping failed' and then goes
    on to converge by another method, so only its final verdicts count."""
    bad = ('could not be simulated', 'simulation(s) aborted', 'Timestep too small',
           'failed: timeout', 'OPCHECK FAILED', 'singular matrix' if 'Transient op failed' in out else '\0')
    return any(b in out for b in bad)


def _op_try(ng, body, ctl, key):
    keep = ng.solver
    for solver, extra in OP_TRIES:
        ng.solver = solver
        out, v = ng.run(extra + body, ctl, timeout=30)
        # NOTE: a supply current over 1 A is a false point too: after its gmin
        # and source stepping fail, ngspice's 'transient op' can report a
        # state that breaks KCL (seen in topology 9: drain rail at 0 V, 6.5 A
        # from each supply). The circuit draws tens of mA.
        good = all(n in v and math.isfinite(v[n]) and abs(v[n]) < 40 for n in OP_NODES) and \
            key in v and not _op_failed(out) and \
            all(abs(v.get(k, 0.0)) < 1.0 for k in ('ipos', 'ineg'))
        if good:
            ng.op_solver = (solver, extra)
            return True, v
    ng.solver = keep
    return False, v


def m_op(ng, d, p):
    """DC operating point: JFET headroom, power, rest output."""
    v = solve_op(ng, d, p)
    if v is None:
        return {'op_ok': 0.0}
    v = {k.lower(): x for k, x in v.items()}
    dT = ng.temp - TNOM
    marg, vds_max, vgs = [], [], []
    for g, s_, dn, j in circuit.JFETS[circuit.topo_of(d)]:   # every JFET, cascodes included
        g, s_, dn = g.lower(), s_.lower(), dn.lower()
        vto = -abs(p['vp' + j]) + 2.5e-3 * dT          # VTOTC = 2.5 mV/K in the model
        vgsj = v[g] - v[s_]
        vdsj = v[dn] - v[s_]
        vdsat = max(vgsj - vto, 0.0)
        marg.append(vdsj - vdsat)
        vds_max.append(max(vdsj, v[dn] - v[g]))
        vgs.append(vgsj)
    # hybrid cascodes (circuit.CASC_OTHER). ASSUMPTION: the same 0.5 V margin
    # rule, measured above VCE(sat) = 0.3 V for the BC847C (its datasheet's
    # VCE(sat) at 10 mA, 0.5 mA base) and above VGS - VTO for the 2N7002
    # (VTO = 2.154 V in the Diodes model)
    for kind, g, s_, dn in circuit.CASC_OTHER.get(circuit.topo_of(d), ()):
        g, s_, dn = g.lower(), s_.lower(), dn.lower()
        vds = v[dn] - v[s_]
        sat = 0.3 if kind == 'bjt' else max(v[g] - v[s_] - 2.154, 0.0)
        marg.append(vds - sat)
        vds_max.append(max(vds, v[dn] - v[g]))
    power = 18.0 * v['ipos'] + 18.0 * v['ineg']
    return {'op_ok': 1.0, 'vds_sat': min(marg), 'vds_max': max(vds_max),
            'vgs1': vgs[0], 'vgs2': vgs[1], 'power_mw': power * 1e3,
            'out_dc': v['out'], 'ao_dc': v['ao'],
            'opamp_in_dc': max(abs(v[n.lower()]) for n in circuit.OPAMP_INPUTS[circuit.topo_of(d)]),
            'vt': v.get('t', float('nan'))}


def m_ac(ng, d, p):
    """Frequency response at both load extremes, and hum (AC, linear)."""
    res = {}
    worst = None
    for cl in LOADS:
        net = circuit.netlist(d, p, load_c=cl,
                              src='VPZ PZP PZN DC 0 AC 1\nVHUM HUM 0 DC 0 AC 0\n'
                                  'CH1 HUM G1 1p\nCH2 HUM PZN 1p')
        ctl = ('ac dec 40 1 30meg\nlet gr = real(v(OUT))\nlet gi = imag(v(OUT))\n'
               'wrdata ac.dat gr gi\n'
               'alter @VPZ[acmag]=0\nalter @VHUM[acmag]=1\n'
               'ac lin 1 60 60\nlet hr = real(v(OUT))\nlet hi = imag(v(OUT))\n'
               'echo "VAL humr $&hr"\necho "VAL humi $&hi"\n')
        out, v = ng.run(net, ctl)
        t = ng.table('ac.dat')
        if t is None or _op_failed(out):
            return {'ac_ok': 0.0}
        f = t['frequency']
        g = np.abs(t['gr'] + 1j * t['gi'])
        gdb = 20 * np.log10(np.maximum(g, 1e-30))
        g1k = float(np.interp(3.0, np.log10(f), gdb))
        r = {'gain_db': g1k,
             'low_db': float(np.interp(math.log10(60), np.log10(f), gdb)) - g1k,
             'high_db': float(np.interp(math.log10(20e3), np.log10(f), gdb)) - g1k,
             'peak_db': float(gdb.max() - g1k),
             'hum_out_v': math.hypot(v.get('humr', float('nan')), v.get('humi', float('nan')))}
        for k, x in r.items():
            key = f'{k}_{"10p" if cl < 1e-10 else "1n"}'
            res[key] = x
        if worst is None:
            worst = r
        else:
            for k in ('low_db', 'high_db'):
                worst[k] = min(worst[k], r[k])
            worst['peak_db'] = max(worst['peak_db'], r['peak_db'])
            worst['hum_out_v'] = max(worst['hum_out_v'], r['hum_out_v'])
            worst['gain_db_hi'] = max(worst['gain_db'], r['gain_db'])
            worst['gain_db_lo'] = min(worst['gain_db'], r['gain_db'])
    res.update(worst)
    res['ac_ok'] = 1.0
    res['hum_in_v'] = res['hum_out_v'] / 10 ** (res['gain_db'] / 20)
    res['hum_dbv'] = 20 * math.log10(max(res['hum_out_v'], 1e-15))
    return res


def tian(ng, d, p, where, cl):
    """Loop gain at an op-amp output pin by double injection (all loops
    through that pin are broken there). A 0 V source VTI runs from the op-amp
    side (y = AO_int) to the network side (x = AO); a 0 A source ITI injects
    into x. Run 1: VTI = 1 V AC. Run 2: ITI = 1 A AC.
        Tv = -V(y)/V(x)               (run 1)
        Ti = I_y/I_x, I_y = -i(VTI), I_x = i(VTI) + 1   (run 2)
        T  = (Tv*Ti - 1) / (Tv + Ti + 2)       (Middlebrook, exact)
    Checked against a circuit with a known loop gain (validate_loop below).
    Returns f, T(f) complex; T > 0 at low frequency for negative feedback."""
    net = circuit.netlist(d, p, load_c=cl, probe=where, src='VPZ PZP PZN DC 0')
    pin = 'AO' if where == 'A' else 'BO'
    return _double_injection(ng, net, pin)


def _double_injection(ng, net, pin):
    ctl = ''
    for k, (va, ia) in enumerate(((1, 0), (0, 1)), 1):
        ctl += (f'alter @VTI[acmag]={va}\nalter @ITI[acmag]={ia}\n'
                'ac dec 40 10 300meg\n'
                f'let x{k} = v({pin})\nlet y{k} = v({pin}_int)\nlet i{k} = i(VTI)\n'
                f'let xr{k} = real(x{k})\nlet xi{k} = imag(x{k})\n'
                f'let yr{k} = real(y{k})\nlet yi{k} = imag(y{k})\n'
                f'let ir{k} = real(i{k})\nlet ii{k} = imag(i{k})\n'
                f'wrdata t{k}.dat xr{k} xi{k} yr{k} yi{k} ir{k} ii{k}\n')
    # the AC sources on VTI/ITI need an AC spec to be altered
    net = net.replace(f'VTI {pin}_int {pin} DC 0', f'VTI {pin}_int {pin} DC 0 AC 0') \
             .replace(f'ITI 0 {pin} DC 0', f'ITI 0 {pin} DC 0 AC 0')
    # The probe splits the pin into two nodes; start the new one from the
    # solved rest voltage too (without it the op can run off to NaN).
    keep = ng.nodeset
    allv = getattr(ng, 'allv', {})
    if pin.lower() in allv:
        ng.nodeset = _nodeset_lines(allv, {f'{pin.lower()}_int': allv[pin.lower()]})
    try:
        out, _ = ng.run(net, ctl)
    finally:
        ng.nodeset = keep
    t1, t2 = ng.table('t1.dat'), ng.table('t2.dat')
    if t1 is None or t2 is None or _op_failed(out):
        return None, None
    c = lambda t, a: t[a[0] + 'r' + a[1]] + 1j * t[a[0] + 'i' + a[1]]
    x1, y1 = c(t1, 'x1'), c(t1, 'y1')
    i2 = c(t2, 'i2')
    tv = -y1 / x1
    ti = (-i2) / (i2 + 1)
    T = (tv * ti - 1) / (tv + ti + 2)
    if not np.all(np.isfinite(T)):
        return None, None
    return t1['frequency'], T


def validate_margins():
    """margins() on known loops (LESSONS.md: a check must tell pass from
    fail): three-pole loops whose phase and gain margins are found on a grid
    100x finer. One loop passes the 45 deg / 6 dB limits (about 63 deg,
    27 dB), one fails both (about 7 deg, 2.3 dB). Grid as in m_loop: 40 points/decade."""
    def loop(f, a0, poles):
        s = 1j * f
        T = a0 + 0j
        for fp in poles:
            T = T / (1 + s / fp)
        return T

    def exact(a0, poles):
        f = np.logspace(1, 9, 800001)
        T = loop(f, a0, poles)
        mag, ph = np.abs(T), np.degrees(np.unwrap(np.angle(T)))
        i = np.where(mag < 1)[0][0]
        j = np.where(ph < -180)[0][0]
        return 180 + ph[i], -20 * np.log10(mag[j])

    res, ok = {}, True
    for name, a0, poles in (('pass', 1000.0, (1e3, 2e6, 2e7)), ('fail', 1000.0, (1e3, 3e5, 1e6))):
        f = np.logspace(1, 8.5, 301)
        pm, gm, _ = margins(f, loop(f, a0, poles))
        pe, ge = exact(a0, poles)
        res[name] = {'pm': pm, 'pm_exact': pe, 'gm': gm, 'gm_exact': ge}
        ok = ok and abs(pm - pe) < 0.5 and abs(gm - ge) < 0.2
    ok = ok and res['pass']['pm'] >= 45 and res['pass']['gm'] >= 6 and res['fail']['pm'] < 45 and res['fail']['gm'] < 6
    res['ok'] = ok
    return res


def validate_thd():
    """THD on a known distortion (LESSONS.md): a B-source y = x + k*x^2 with
    x = 1 V peak at 1 kHz has HD2 = k/2 exactly and nothing else. Run it with
    m_thd's time settings and read it with thd_fit, for k giving 0.001 %,
    0.01 % and 0.1 %, plus a clean sine (must read < 1e-5 %)."""
    res = {}
    f0 = 1e3
    step = 1 / f0 / 400
    for want in (0.0, 0.001, 0.01, 0.1):
        k = 2 * want / 100
        net = f'VIN X 0 SIN(0 1 {f0:g})\nRX X 0 1k\nBY Y 0 V = v(X) + {k:.6g}*v(X)*v(X)\nRY Y 0 1k\n'
        ng = Ng(25.0)
        ctl = (f'tran {step:.4g} {20 / f0:.6g} {12 / f0:.6g} {step:.4g}\n'
               f'linearize v(Y)\nlet vo = v(Y)\nwrdata th.dat vo\n')
        ng.run(net, ctl, timeout=60)
        t = ng.table('th.dat'); ng.close()
        if t is None:
            return {'ok': False, 'why': 'run failed'}
        thd, _ = thd_fit(t['time'], t['vo'], f0)
        res[f'thd_{want:g}'] = thd * 100
    res['ok'] = (res['thd_0'] < 1e-5 and all(abs(res[f'thd_{w:g}'] / w - 1) < 0.02 for w in (0.001, 0.01, 0.1)))
    return res


def validate_opbeh(d=None):
    """Check the behavioural op amp (circuit.OPBEH) against the vendor model
    where both can run. (1) Overdriven gain 11 non-inverting stage on
    +/-18 V, 20 kHz, 2 kohm load (non-inverting so the input can't push the
    clipped output): reports both clip levels. The vendor model's output
    goes about 2.3 V past the +/-18 V rails there, which a real part can't
    do, so its clip level is not used; the check is that OPBEH clips at
    its assumed level, 18 V minus about 0.1 V. (2) The full preamp with a 20 kHz
    burst that stays just below clipping: output waveforms must agree within
    5 % of their peak. Returns a dict with the numbers and 'ok'."""
    res = {}
    clip = {}
    for om in ('vendor', 'behav'):
        sub = circuit.OPBEH.replace('{OPBEH_HEAD}', f'{circuit.OPBEH_HEAD:g}') if om == 'behav' else ''
        name = 'OPBEH' if om == 'behav' else 'OPA1692'
        net = (f'.include {circuit.MODELS}/vendor/opa1692_ti_ngspice.lib\n{sub}\n'
               'VP VCC 0 18\nVN VEE 0 -18\nVIN IN 0 SIN(0 2.5 20k)\nR1 M 0 1k\nR2 M O 10k\n'
               f'XU IN M VCC VEE O {name}\nRL O 0 2k\nCL O 0 100p\n')
        ng = Ng(25.0)
        out, _ = ng.run(net, 'tran 0.05u 200u 0 0.1u\nlet vo=v(O)\nwrdata rc.dat vo\n', timeout=120)
        t = ng.table('rc.dat')
        if t is None:
            return {'ok': False, 'why': f'inverter run failed ({om})'}
        k = t['time'] > 100e-6
        clip[om] = (float(t['vo'][k].min()), float(t['vo'][k].max()))
    res['clip_vendor'] = clip['vendor']; res['clip_behav'] = clip['behav']
    # (2) in circuit, below clipping
    d = design_from(d or {})
    p = process_from({}); p['gleak'] = 0
    ng = Ng(25.0)
    if not m_op(ng, d, p)['op_ok']:
        return {'ok': False, 'why': 'op failed'}
    ng.op_ref = None; ng.nodeset = ''
    t0 = 1e-3
    src = (f'VPZ PZP PZX SIN(0 1.2 20k {t0:g})\nVPZ2 PZX PZN SIN(0 -1.2 20k {t0 + 5e-3:.9g})\n')
    w = {}
    for om in ('vendor', 'behav'):
        net = tran_netlist(d, p, load_c=100e-12, src=src, opmodel=om)
        out, _ = ng.run(net, 'tran 0.1u 1.2m 0 1u\nlet vo=v(OUT)\nwrdata rc.dat vo\n', timeout=300)
        t = ng.table('rc.dat')
        if t is None or t['time'][-1] < 1.19e-3 or _op_failed(out):
            return {'ok': False, 'why': f'burst run failed ({om})'}
        w[om] = t
    tt = np.linspace(1.05e-3, 1.2e-3, 3001)
    a = np.interp(tt, w['vendor']['time'], w['vendor']['vo'])
    b = np.interp(tt, w['behav']['time'], w['behav']['vo'])
    res['burst_peak'] = float(np.abs(a).max())
    res['burst_err_rel'] = float(np.abs(a - b).max() / np.abs(a).max())
    res['vendor_past_rails'] = max(-clip['vendor'][0], clip['vendor'][1]) > 18.0
    res['ok'] = abs(clip['behav'][1] - 17.9) < 0.2 and abs(clip['behav'][0] + 17.9) < 0.2 \
        and res['burst_err_rel'] < 0.05
    return res


def validate_loop():
    """The probe on a loop with a known gain: single-pole amplifier
    (A0 = 1000, pole 1 kHz) with 100 ohm output resistance, 1:2 feedback
    divider, 1 k load. Exact T = A(s) * 0.5 * Zl/(Zl + 100)."""
    net = ('EIN NP 0 0 INV 1\nRIN INV 0 1e12\nGA 0 N1 INV 0 1m\nRA N1 0 1meg\n'
           f'CA N1 0 {1 / (2 * math.pi * 1e3 * 1e6):.9g}\nEO OI 0 N1 0 -1\nRO OI AO_int 100\n'
           'VTI AO_int AO DC 0\nITI 0 AO DC 0\nRF1 AO INV 1k\nRF2 INV 0 1k\nRL AO 0 1k\n')
    ng = Ng(25.0)
    try:
        f, T = _double_injection(ng, net, 'AO')
    finally:
        ng.close()
    s = 2j * np.pi * f
    zl = 1 / (1 / 1e3 + 1 / 2e3)
    tex = 1000 / (1 + s / (2 * np.pi * 1e3)) * 0.5 * zl / (zl + 100)
    err = float(np.max(np.abs(T / tex - 1)))
    pm, gm, fc = margins(f, T)
    pm_ex, gm_ex, fc_ex = margins(f, tex)
    return {'max_rel_err': err, 'pm': pm, 'pm_exact': pm_ex, 'fc': fc, 'fc_exact': fc_ex}


def margins(f, T):
    """Phase margin (deg) at every unity crossing (worst one) and gain
    margin (dB) at every -180 crossing below unity gain (worst one)."""
    mag = np.abs(T)
    ph = np.unwrap(np.angle(T))           # radians, continuous
    # Negative feedback: T = A*beta with the sign convention above is positive
    # at low frequency; phase margin = 180 + phase at |T| = 1 with phase taken
    # relative to the low-frequency (0 deg) value.
    ph = ph - 2 * np.pi * np.round(ph[0] / (2 * np.pi))
    phd = np.degrees(ph)
    pm, gm = [], []
    for i in range(len(f) - 1):
        if (mag[i] - 1) * (mag[i + 1] - 1) <= 0 and mag[i] != mag[i + 1]:
            w = (1 - mag[i]) / (mag[i + 1] - mag[i])
            pc = phd[i] + w * (phd[i + 1] - phd[i])
            pm.append(180.0 + pc)
        # -180 crossings (also -540 ...)
        for k in (-180, -540, 180, 540):
            if (phd[i] - k) * (phd[i + 1] - k) < 0:
                w = (k - phd[i]) / (phd[i + 1] - phd[i])
                mc = mag[i] + w * (mag[i + 1] - mag[i])
                gm.append(-20 * math.log10(max(mc, 1e-30)))
    if mag[0] < 1:
        return float('nan'), float('nan'), float(f[0])
    pm_w = min(pm) if pm else float('nan')
    gm_vals = [g for g in gm if g > 0]
    gm_w = min(gm_vals) if gm_vals else 99.0
    # a -180 crossing above unity gain (conditional stability) is a failure
    if any(g <= 0 for g in gm):
        # fold into gm as the worst case: conditionally stable counts as failing
        gm_w = min(gm_w, min(gm))
    fc = None
    for i in range(len(f) - 1):
        if mag[i] >= 1 > mag[i + 1]:
            fc = f[i]
    return float(pm_w), float(gm_w), float(fc) if fc else float('nan')


def m_loop(ng, d, p):
    res = {}
    pms, gms = [], []
    for where in ('A', 'B'):
        for cl in LOADS:
            f, T = tian(ng, d, p, where, cl)
            if f is None:
                return {'loop_ok': 0.0}
            pm, gm, fc = margins(f, T)
            tag = f'{where}_{"10p" if cl < 1e-10 else "1n"}'
            res[f'pm_{tag}'] = pm; res[f'gm_{tag}'] = gm; res[f'fc_{tag}'] = fc
            if where == 'A':
                res[f'loopgain1k_{tag}'] = float(20 * np.log10(np.abs(np.interp(3.0, np.log10(f), np.abs(T)))))
            pms.append(pm); gms.append(gm)
    res['pm'] = min(x if math.isfinite(x) else -999 for x in pms)
    res['gm'] = min(x if math.isfinite(x) else -999 for x in gms)
    res['loop_ok'] = 1.0
    return res


def m_noise(ng, d, p, gain_db):
    """Input noise: output noise 20 Hz to 20 kHz, unweighted, divided by the
    gain at 1 kHz (LESSONS: refer with the mid-band gain)."""
    net = circuit.netlist(d, p, src='VPZ PZP PZN DC 0 AC 1')
    ctl = ('noise v(OUT) VPZ dec 50 20 20k\nsetplot noise1\n'
           'let on = onoise_spectrum\nwrdata nz.dat on\n')
    out, _ = ng.run(net, ctl)      # run() uses the sparse solver: KLU has no noise analysis
    t = ng.table('nz.dat')
    if t is None or _op_failed(out):
        return {'noise_ok': 0.0}
    f, on = t['frequency'], t['on']
    tot = math.sqrt(np.trapezoid(on ** 2, f))
    g = 10 ** (gain_db / 20)
    en1k = float(np.interp(3.0, np.log10(f), on)) / g
    return {'noise_ok': 1.0, 'noise_uv': tot / g * 1e6, 'en1k_nv': en1k * 1e9,
            'noise_dbv_in': 20 * math.log10(tot / g)}


HOLD_R_TRAN = 'S'   # switched holder (circuit.netlist): stiff at the transient's op, 1 Tohm after 1 ns


def tran_netlist(d, p, **kw):
    """Netlist for a transient from rest. The gate holders become 1 Tohm
    resistors: a 1e12 H inductor makes ngspice's first transient step
    singular (its companion term L/h is ~1e25), and 1 Tohm with the ~1 nF at
    each gate is a 1000 s time constant, an open circuit for every transient
    here (the longest is 1.2 s). It carries the balance error only, < 1 mV."""
    q = dict(p)
    if q.get('hold') is not None:
        q['hold'] = (q['hold'][0], q['hold'][1], HOLD_R_TRAN)
    return circuit.netlist(d, q, **kw)


def m_step(ng, d, p):
    """Step response overshoot. ASSUMPTION: a 10 mV step at the piezo source
    (output step 100 mV, small-signal) with a 100 ns edge, both load extremes."""
    worst = 0.0
    for cl in LOADS:
        net = tran_netlist(d, p, load_c=cl, src='VPZ PZP PZN PULSE(0 0.01 10u 100n 100n 1 2)')
        ctl = ('tran 5n 200u 0 20n\nlinearize v(OUT)\nlet vo = v(OUT)\nwrdata st.dat vo\n')
        out, _ = ng.run(net, ctl)
        t = ng.table('st.dat')
        if t is None or _op_failed(out):
            return {'step_ok': 0.0}
        tt, vo = t['time'], t['vo']
        v0 = float(np.mean(vo[(tt > 2e-6) & (tt < 9.5e-6)]))
        vf = float(np.mean(vo[(tt > 150e-6) & (tt < 200e-6)]))
        post = vo[tt > 10e-6]
        amp = vf - v0
        if abs(amp) < 1e-6:
            return {'step_ok': 0.0}
        ext = post.max() if amp > 0 else post.min()
        ov = max(0.0, (ext - vf) / amp * 100)
        worst = max(worst, ov)
    return {'step_ok': 1.0, 'overshoot_pct': worst}


def thd_fit(t, y, f0, nh=10, npoly=4):
    """THD by least squares: DC + a polynomial (absorbs slow settling from the
    coupling capacitors) + harmonics 1..nh of f0. Returns (thd, a1)."""
    tc = (t - t.mean()) / (t.max() - t.min())
    cols = [tc ** k for k in range(npoly + 1)]
    for h in range(1, nh + 1):
        cols += [np.sin(2 * np.pi * h * f0 * t), np.cos(2 * np.pi * h * f0 * t)]
    A = np.vstack(cols).T
    c, *_ = np.linalg.lstsq(A, y, rcond=None)
    amps = [math.hypot(c[npoly + 1 + 2 * (h - 1)], c[npoly + 2 + 2 * (h - 1)]) for h in range(1, nh + 1)]
    return math.sqrt(sum(a * a for a in amps[1:])) / amps[0], amps[0]


class _behav:
    """Run with the behavioural op amps (circuit.OPBEH): the stored node seeds
    and the rest-point check belong to the vendor model, so they are set
    aside for the duration."""
    def __init__(self, ng, on=True):
        self.ng, self.on = ng, on

    def __enter__(self):
        self.saved = (self.ng.nodeset, self.ng.op_ref)
        if self.on:
            self.ng.nodeset, self.ng.op_ref = '', None
        return 'behav' if self.on else 'vendor'

    def __exit__(self, *a):
        self.ng.nodeset, self.ng.op_ref = self.saved


def m_thd(ng, d, p, vrms, f0=1e3, cycles_settle=12, cycles=8, cl=100e-12, opmodel='vendor', retry=True):
    """THD at f0 for vrms at the piezo source, 100 pF load (ASSUMPTION: a
    mid-range load for the distortion tests)."""
    a = vrms * math.sqrt(2)
    tstop = (cycles_settle + cycles) / f0
    step = 1 / f0 / 400
    ctl = (f'tran {step:.4g} {tstop:.6g} {cycles_settle / f0:.6g} {step:.4g}\n'
           f'linearize v(OUT)\nlet vo = v(OUT)\nwrdata th.dat vo\n')
    with _behav(ng, opmodel == 'behav') as om:
        net = tran_netlist(d, p, load_c=cl, src=f'VPZ PZP PZN SIN(0 {a:.6g} {f0:g})', opmodel=om)
        out, _ = ng.run(net, ctl, timeout=THD_TIMEOUT, retry=retry)
    t = ng.table('th.dat')
    if t is None or len(t['time']) < 100 or _op_failed(out):
        return None, None
    thd, a1 = thd_fit(t['time'], t['vo'], f0)
    return thd * 100, a1 / a


def _thd_any(ng, d, p, x):
    """THD with the vendor op amps; if that run fails (the vendor model
    stalls ngspice once the op amps clip), the same point with OPBEH.
    Returns (thd %, model used) or (None, None)."""
    thd, _ = m_thd(ng, d, p, x, retry=False)
    if thd is not None:
        return thd, 'vendor'
    thd, _ = m_thd(ng, d, p, x, opmodel='behav')
    return (thd, 'behav') if thd is not None else (None, None)


def m_swing(ng, d, p, limit_pct, start=0.1, full=False, bisect=4):
    """Clean input swing (ASSUMPTION): the largest input, V rms at 1 kHz,
    with THD <= the THD limit. Walks SPEC.md's clip-onset sweep (10 mV to
    10 V rms, 5 points per decade) from `start` (from 10 mV with full=True,
    which also finishes the whole sweep for the report), then bisects (log
    scale) between the last pass and the first fail. Points where the vendor
    model stalls are run with OPBEH and marked."""
    pts = [x for x in SWEEP if x >= (SWEEP[0] if full else start) * 0.999]
    sweep, lo, hi = [], None, None
    for x in pts:
        thd, om = _thd_any(ng, d, p, x)
        if thd is None:
            return {'swing_ok': 0.0, 'sweep': sweep}
        sweep.append((x, thd, om))
        if thd <= limit_pct and hi is None:
            lo = x
        elif hi is None:
            hi = x
            if not full:
                break
    if hi is None:
        return {'swing_ok': 1.0, 'swing_v': pts[-1], 'swing_note': 'no fail up to 10 V rms', 'sweep': sweep}
    if lo is None:
        return {'swing_ok': 1.0, 'swing_v': 0.0, 'sweep': sweep}
    for _ in range(bisect):
        x = math.sqrt(lo * hi)
        thd, om = _thd_any(ng, d, p, x)
        if thd is None:
            return {'swing_ok': 0.0, 'sweep': sweep}
        sweep.append((x, thd, om))
        lo, hi = (x, hi) if thd <= limit_pct else (lo, x)
    return {'swing_ok': 1.0, 'swing_v': lo, 'sweep': sorted(sweep)}


def settle_time(t, y, rest, tol, t_from):
    """Time after t_from from which |y - rest| <= tol holds to the end."""
    bad = np.where((t >= t_from) & (np.abs(y - rest) > tol))[0]
    if len(bad) == 0:
        return 0.0
    i = bad[-1]
    if i >= len(t) - 1:
        return float('inf')
    return float(t[i + 1] - t_from)


RAIL_CAPS = ('CDEP', 'CDEN', 'CDCP', 'CDCN')


def _short_caps(net):
    """Every capacitor except the rail decouplers replaced by 1 mohm: the
    circuit at the instant after power-on with every capacitor discharged."""
    out = []
    for line in net.splitlines():
        w = line.split()
        if w and w[0][0] in 'cC' and w[0].upper() not in RAIL_CAPS and len(w) >= 4:
            out.append(f'RSHORT_{w[0]} {w[1]} {w[2]} 1m')
        else:
            out.append(line)
    return '\n'.join(out) + '\n'


# Run limits: passing designs finish these runs in seconds (start-up under
# 1 s, recovery about 2 s, one THD run about 5 s, the rest under 3 s); a run that has not
# finished by the limit counts as failed (LESSONS: no convergence = failure).
STARTUP_TIMEOUT = 60
DECK_TIMEOUT = 120      # every other deck (op, AC, loop, noise, step): passing designs take < 3 s
RECOVERY_TIMEOUT = 120
THD_TIMEOUT = 90


def m_startup(ng, d, p, rest_out, tstop=3.5):
    """Start-up (LESSONS: its own transient, from 0 V).
    ASSUMPTION: the rails come up at once to +-18 V and every capacitor in
    the circuit (piezo, gate, coupling, drain-rail, compensation and load
    capacitors) starts discharged; the rail decouplers start charged. The
    op-amp macromodel cannot be run through a supply ramp from 0 V (every
    ramp tried, 10 us to 10 ms, stops ngspice within 20 us at the op-amp
    supply pins), so the ramp is left out; at 3 s against a ramp of a few ms
    this changes little.
    How: (1) operating point with the capacitors shorted by 1 mohm, every
    node dumped; (2) transient of the real circuit with .ic on every node
    from (1), so it starts exactly in that state. Time until the output
    stays within 0.1 V of its rest (DC operating point) value."""
    hold = p.pop('hold', None)
    try:
        net = circuit.netlist(d, p, load_c=100e-12, src='VPZ PZP PZN DC 0')
    finally:
        if hold is not None:
            p['hold'] = hold
    keep_ns, keep_ref = ng.nodeset, getattr(ng, 'op_ref', None)
    ng.nodeset, ng.op_ref = '', None
    try:
        ctl = 'op\nprint all > allv.txt\necho "VAL done 1"\n'
        out, v = ng.run(_short_caps(net), ctl, timeout=60)
        if _op_failed(out) or 'done' not in v:
            ng.why = 'startup: initial state did not converge'
            return {'startup_ok': 0.0}
        init = _read_all(ng)
        ics = ''.join('.ic ' + ' '.join(f'v({k})={x:.9g}' for k, x in list(init.items())[i:i + 8]) + '\n'
                      for i in range(0, len(init), 8))
        ctl = (f'tran 10u {tstop} 0 2m\nlet vo = v(OUT)\nlet vg = v(G1)\nwrdata su.dat vo vg\n')
        # ASSUMPTION: a start-up run that ngspice cannot finish in
        # STARTUP_TIMEOUT counts as failed; some designs with no gate
        # capacitors crawl for over 20 minutes.
        out, _ = ng.run(net + ics, ctl, timeout=STARTUP_TIMEOUT)
    finally:
        ng.nodeset, ng.op_ref = keep_ns, keep_ref
    t = ng.table('su.dat')
    if t is None or t['time'][-1] < tstop * 0.99 or _op_failed(out):
        ng.why = 'startup: transient stopped'
        return {'startup_ok': 0.0}
    ts = min(settle_time(t['time'], t['vo'], rest_out, LIMITS['settle_v'], 0.0), tstop + 1.0)  # finite for Dakota
    return {'startup_ok': 1.0, 'startup_s': ts, 'startup_end_err': float(abs(t['vo'][-1] - rest_out)),
            'startup_g1_end': float(t['vg'][-1])}


def m_recovery(ng, d, p, swing_v, rest_out, tburst=5e-3, tafter=1.2):
    """Overload recovery: 20 kHz burst at 2x clean swing (V rms at the piezo
    source). ASSUMPTION: burst 5 ms (100 cycles), from rest; recovery = time
    after the burst ends until the output stays within 0.1 V of rest.
    Step size: the 2 ms cap gives the same answer as a 10 us cap (0.0540 s
    against 0.0534 s for the default design at 25 C)."""
    a = 2 * swing_v * math.sqrt(2)
    t0 = 1e-3
    n = int(round(tburst * 20e3))
    # burst: a sine that starts at t0 plus an opposite sine that starts
    # exactly n cycles later, so the sum is n whole cycles. (A B-source gated
    # on time gave ngspice no breakpoint and stalled at the burst start.)
    src = (f'VPZ PZP PZX SIN(0 {a:.6g} 20k {t0:g})\n'
           f'VPZ2 PZX PZN SIN(0 {-a:.6g} 20k {t0 + n / 20e3:.9g})\n')
    tend = t0 + n / 20e3
    ctl = (f'tran 0.5u {tend + tafter:.6g} 0 2m\nlet vo = v(OUT)\nwrdata rc.dat vo\n')
    # small steps during the burst, larger after: ngspice adapts; cap the step
    ctl = ctl.replace(' 0 2m\n', ' 0 1u\n') if tafter < 0.01 else ctl
    # the burst clips both op amps, which the vendor model can't simulate
    # (see circuit.OPBEH), so this transient uses OPBEH throughout
    with _behav(ng) as om:
        net = tran_netlist(d, p, load_c=100e-12, src=src, opmodel=om)
        for c in (ctl, ctl.replace(' 0 2m\n', ' 0 20u\n')):   # retry with a finer step
            out, _ = ng.run(net, c, timeout=RECOVERY_TIMEOUT)
            t = ng.table('rc.dat')
            if not (t is None or t['time'][-1] < (tend + tafter) * 0.99 or _op_failed(out)):
                break
    if t is None or t['time'][-1] < (tend + tafter) * 0.99 or _op_failed(out):
        return {'recovery_ok': 0.0}
    ts = settle_time(t['time'], t['vo'], rest_out, LIMITS['settle_v'], tend)
    # not settled inside the window: report the window length plus 1 s, a
    # finite number that fails the 1 s limit (Dakota needs finite values)
    return {'recovery_ok': 1.0, 'recovery_s': min(ts, tafter + 1.0),
            'recovery_end_err': float(abs(t['vo'][-1] - rest_out))}


# --------------------------------------------------------------------------
# the checks, cheapest first: (requirement name, metric, test)
def _req(name, ok):
    return name, bool(ok)


def run(params, temp_c=25.0):
    """Measure everything for one design at one process point."""
    d = design_from(params)
    p = process_from(params)
    stop = bool(params.get('stop_at_fail', False))
    want = params.get('checks', 'all')        # 'all' or a list of groups
    p['gleak'] = p['gleak25'] * 2 ** ((temp_c - 25.0) / 10.0)
    ng = Ng(temp_c, gmin=params.get('gmin', GMIN))
    m = {'ok': True}
    fails = []

    def fail(name):
        fails.append(name)
        return stop

    try:
        L = LIMITS
        m.update(m_static(d))
        if m['cap_max'] > L['cap_max_f'] and fail('cap_max'):
            return _done(m, fails)
        r = m_op(ng, d, p); m.update(r)
        if not r['op_ok']:
            m['ok'] = False; fails.append('op'); return _done(m, fails, hard=True)
        if m['vds_sat'] < L['vds_sat_min'] and fail('vds_sat'):
            return _done(m, fails)
        if m['vds_max'] > L['vds_abs_max'] and fail('vds_abs_max'):
            return _done(m, fails)
        r = m_ac(ng, d, p); m.update(r)
        if not r['ac_ok']:
            m['ok'] = False; fails.append('ac'); return _done(m, fails, hard=True)
        if not (L['gain_db_lo'] <= m['gain_db_lo'] and m['gain_db_hi'] <= L['gain_db_hi']) and fail('gain'):
            return _done(m, fails)
        if m['low_db'] < L['low_db_min'] and fail('low_end'):
            return _done(m, fails)
        if m['high_db'] < L['high_db_min'] and fail('top_end'):
            return _done(m, fails)
        if m['peak_db'] > L['peak_db_max'] and fail('peaking'):
            return _done(m, fails)
        r = m_loop(ng, d, p); m.update(r)
        if not r['loop_ok']:
            m['ok'] = False; fails.append('loop'); return _done(m, fails, hard=True)
        if m['pm'] < L['pm_deg_min'] and fail('phase_margin'):
            return _done(m, fails)
        if m['gm'] < L['gm_db_min'] and fail('gain_margin'):
            return _done(m, fails)
        r = m_noise(ng, d, p, m['gain_db']); m.update(r)
        r = m_step(ng, d, p); m.update(r)
        if not r['step_ok']:
            m['ok'] = False; fails.append('step'); return _done(m, fails, hard=True)
        if m['overshoot_pct'] > L['overshoot_pct_max'] and fail('overshoot'):
            return _done(m, fails)
        thds = []
        for lv in THD_LEVELS:
            t, g = m_thd(ng, d, p, lv)
            if t is None:
                m['ok'] = False; fails.append('thd_sim'); return _done(m, fails, hard=True)
            m[f'thd_{int(lv * 1000)}mv'] = t
            thds.append(t)
        m['thd_pct'] = max(thds)
        if m['thd_pct'] > L['thd_pct_max'] and fail('thd'):
            return _done(m, fails)
        if want == 'all' or 'swing' in want:
            r = m_swing(ng, d, p, L['thd_pct_max'], start=0.1)
            m['swing_v'] = r.get('swing_v', 0.0)
            m['swing_sweep'] = r.get('sweep', [])
        if want == 'all' or 'startup' in want:
            r = m_startup(ng, d, p, m['out_dc']); m.update(r)
            if not r['startup_ok']:
                m['ok'] = False; fails.append('startup_sim'); return _done(m, fails, hard=True)
            if m['startup_s'] > L['startup_s_max'] and fail('startup'):
                return _done(m, fails)
        if want == 'all' or 'recovery' in want:
            r = m_recovery(ng, d, p, max(m.get('swing_v', 0.1), 0.1), m['out_dc']); m.update(r)
            if not r['recovery_ok']:
                m['ok'] = False; fails.append('recovery_sim'); return _done(m, fails, hard=True)
            if m['recovery_s'] > L['recovery_s_max'] and fail('recovery'):
                return _done(m, fails)
        return _done(m, fails)
    finally:
        ng.close()


def _done(m, fails, hard=False):
    m['fails'] = fails
    m['pass'] = 0.0 if fails else 1.0
    if fails and not hard:
        m['fail_check'] = fails[0]
    if hard:
        m['ok'] = False
    return m


if __name__ == '__main__':
    import json
    args = dict(a.split('=') for a in sys.argv[1:])
    temp = float(args.pop('temp', 25))
    pr = {k: float(v) if _isnum(v) else v for k, v in args.items()}
    r = run(pr, temp)
    r.pop('swing_sweep', None)
    print(json.dumps(r, indent=1, default=float))
