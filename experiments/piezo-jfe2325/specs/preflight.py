#!/usr/bin/env python3
"""The gate between SPEC.md and a Dakota run.

    python3 specs/preflight.py separate            # run the good/bad tests (slow, ~2 min on 4 cores)
    python3 specs/preflight.py check <study.in> --sim piezo [--corners corners_opt.json]
    python3 specs/preflight.py report <study name>   # from the store

dakota/study.py calls check() before every run and report_text() after it.

REQS below maps every line of SPEC.md's requirement table to the metric
sims/sim.py returns, the worst case taken over corners, and the limit.

`separate` proves each hard check tells a good design from a bad one: it
simulates the hand-checked design (sims/circuit.DEFAULT) and, for every hard
requirement, a design made to fail it, and stores the numbers with a hash of
the simulator code in specs/separation.json. It also runs the measurement
self-tests (THD on a known distortion, loop margins on known loops, the loop
probe on a known loop, the behavioural op amp against the vendor model).

`check` refuses a study unless: the simulator is registered in spot/jobs.py;
separation.json is current for this simulator code and every hard check
separated and every self-test passed; and the study measures every hard
requirement with the right limit (optimization: as a constraint, worst case
over the corners it is given; sampling: as a response, judged afterwards by
`report`) and every SPEC objective.

`report` reads a study's evaluations from the store (dakota/store.py) and
says, per requirement, how many evaluations measured it, passed, failed, or
never got to it.
"""
import concurrent.futures as cf, hashlib, json, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SEP = os.path.join(HERE, 'separation.json')

# id, SPEC.md wording, kind, metric, worst-case side, limit, failing test design
#   kind: hard (a requirement), objective (minimize/maximize), safety (not in
#   SPEC.md: a part rating), report (report only; produced by scripts/verify.py)
#   worst: 'max' -> limit is an upper bound on the largest corner value,
#          'min' -> limit is a lower bound on the smallest corner value
REQS = [
    ('thd', 'THD <= 0.01 %, 1 kHz, 10 to 100 mV rms in', 'hard', 'thd_pct', 'max', 0.01, {'rz': 1e4}),
    ('low_end', 'Low end >= -3 dB at 60 Hz rel. 1 kHz', 'hard', 'low_db', 'min', -3.0, {'cin': 1e-9}),
    ('gain_lo', 'Gain 19 to 21 dB at 1 kHz (low side)', 'hard', 'gain_db_lo', 'min', 19.0, {'ry': 200}),
    ('gain_hi', 'Gain 19 to 21 dB at 1 kHz (high side)', 'hard', 'gain_db_hi', 'max', 21.0, {'rf': 2000}),
    ('top_end', 'Top end >= -3 dB at 20 kHz rel. 1 kHz', 'hard', 'high_db', 'min', -3.0, {'riso': 1e4}),
    ('peaking', 'Passband peaking <= 1 dB', 'hard', 'peak_db', 'max', 1.0, {'ri': 47e3}),
    ('cap_max', 'Largest capacitor <= 47 uF', 'hard', 'cap_max', 'max', 47e-6, {'cx': 100e-6}),
    ('vds_sat', 'JFET VDS above saturation >= 0.5 V, idle', 'hard', 'vds_sat', 'min', 0.5, {'ry': 200}),
    ('phase_margin', 'Phase margin >= 45 deg, load 10 pF to 1 nF', 'hard', 'pm', 'min', 45.0, {'ri': 47e3}),
    ('gain_margin', 'Gain margin >= 6 dB, same', 'hard', 'gm', 'min', 6.0, {'ri': 47e3}),
    ('overshoot', 'Overshoot <= 10 %, step', 'hard', 'overshoot_pct', 'max', 10.0, {'cin': 1e-9}),
    ('recovery', 'Overload recovery <= 1 s, 20 kHz burst at 2x clean swing', 'hard', 'recovery_s', 'max', 1.0,
     {'cin': 1e-6, 'rz': 1e7}),
    ('startup', 'Start-up <= 3 s to within 0.1 V of rest', 'hard', 'startup_s', 'max', 3.0,
     {'cin': 1e-6, 'rz': 1e7, 'm_cin2': 1.2}),
    ('vds_abs_max', 'JFET VDS below its 30 V rating (not in SPEC.md)', 'safety', 'vds_max', 'max', 30.0, None),
    ('noise', 'Input noise, minimize (20 Hz to 20 kHz, unweighted)', 'objective', 'noise_uv', 'max', None, None),
    ('power', 'Power, minimize', 'objective', 'power_mw', 'max', None, None),
    ('swing', 'Clean input swing, maximize', 'objective', 'swing_v', 'min', None, None),
    ('hum', 'Hum, minimize (1 V 60 Hz via 1 pF to each terminal)', 'objective', 'hum_in_v', 'max', None, None),
    ('clip_onset', 'THD clip onset, report only, 10 mV to 10 V rms, 5/decade', 'report', None, None, None, None),
]
HARD = [r for r in REQS if r[2] in ('hard', 'safety')]


def sim_hash():
    h = hashlib.sha256()
    for f in ('sims/sim.py', 'sims/circuit.py'):
        h.update(open(os.path.join(ROOT, f), 'rb').read())
    for f in ('models/vendor/opa1692_ti_ngspice.lib', 'models/user/jfe2325_param.lib'):
        p = os.path.join(ROOT, f)
        h.update(open(p, 'rb').read() if os.path.exists(p) else b'missing')
    return h.hexdigest()


def passes(metric_val, worst, limit):
    if metric_val is None or not isinstance(metric_val, (int, float)) or not math.isfinite(metric_val):
        return None
    return metric_val <= limit if worst == 'max' else metric_val >= limit


# ---------------------------------------------------------------- separate
def _one(over):
    sys.path.insert(0, os.path.join(ROOT, 'sims'))
    import sim
    r = sim.run(dict(over), 25.0)
    r.pop('swing_sweep', None)
    return {k: (float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v) for k, v in r.items()}


def _selftests():
    sys.path.insert(0, os.path.join(ROOT, 'sims'))
    import sim
    out = {'thd': sim.validate_thd(), 'margins': sim.validate_margins(), 'opbeh': sim.validate_opbeh()}
    lp = sim.validate_loop()
    lp['ok'] = lp['max_rel_err'] < 1e-3 and abs(lp['pm'] - lp['pm_exact']) < 0.5
    out['loop_probe'] = lp
    return json.loads(json.dumps(out, default=float))


def separate():
    cases = {'good': {}}
    for rid, _, kind, *_x, bad in REQS:
        if bad is not None:
            cases[rid] = bad
    res = {}
    with cf.ProcessPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(_one, over): name for name, over in cases.items()}
        fself = ex.submit(_selftests)
        for f in cf.as_completed(futs):
            res[futs[f]] = f.result()
        selft = fself.result()
    rows, ok = [], True
    good = res['good']
    for rid, text, kind, metric, worst, limit, bad in HARD:
        g = passes(good.get(metric), worst, limit)
        if bad is None:
            rows.append({'id': rid, 'good': good.get(metric), 'good_pass': g, 'bad': None, 'bad_pass': None,
                         'separates': None, 'note': 'no failing case: cannot exceed 30 V from +/-18 V rails at idle'})
            ok = ok and bool(g)
            continue
        b = passes(res[rid].get(metric), worst, limit)
        sep = (g is True) and (b is False)
        ok = ok and sep
        rows.append({'id': rid, 'metric': metric, 'limit': limit, 'good': good.get(metric), 'good_pass': g,
                     'bad_design': bad, 'bad': res[rid].get(metric), 'bad_pass': b, 'separates': sep})
    ok = ok and all(v.get('ok') for v in selft.values())
    rec = {'sim_sha256': sim_hash(), 'ok': ok, 'checks': rows, 'selftests': selft,
           'good_design_metrics': good}
    json.dump(rec, open(SEP, 'w'), indent=1, default=float)
    for r in rows:
        print(f"{r['id']:13s} good={r['good']!s:>12.10} bad={r['bad']!s:>12.10} separates={r['separates']}")
    for k, v in selft.items():
        print(f'selftest {k}: {"ok" if v.get("ok") else "FAILED"}')
    print('separation', 'OK' if ok else 'FAILED')
    return 0 if ok else 1


# ---------------------------------------------------------------- study file
def parse_study(text):
    """The parts of a Dakota input text the checks need."""
    text_nc = re.sub(r'#.*', '', text)

    def strings(key):
        m = re.search(key + r'\s*=?\s*((?:\s*\'[^\']*\'|\s*"[^"]*")+)', text_nc)
        return re.findall(r'[\'"]([^\'"]*)[\'"]', m.group(1)) if m else []

    def numbers(key):
        m = re.search(key + r'\s*=?\s*((?:\s*[-+0-9.eE]+)+)', text_nc)
        return [float(x) for x in m.group(1).split()] if m else []

    st = {'text': text_nc}
    st['kind'] = 'sampling' if re.search(r'^\s*sampling\b', text_nc, re.M) else (
        'opt' if re.search(r'\bmoga\b|\bsoga\b|\bcoliny|\bmesh_adaptive|\bnowpac|\bncsu_direct', text_nc) else 'other')
    st['descriptors'] = strings(r'responses\b[\s\S]*?descriptors')
    m = re.search(r'objective_functions\s*=?\s*(\d+)', text_nc)
    st['n_obj'] = int(m.group(1)) if m else 0
    m = re.search(r'nonlinear_inequality_constraints\s*=?\s*(\d+)', text_nc)
    st['n_con'] = int(m.group(1)) if m else 0
    st['lower'] = numbers(r'nonlinear_inequality_constraints\s*=?\s*\d+[\s\S]*?lower_bounds')
    st['upper'] = numbers(r'nonlinear_inequality_constraints\s*=?\s*\d+[\s\S]*?upper_bounds')
    return st


def split_desc(desc):
    """'thd_pct_max' -> ('thd_pct', 'max'); 'neg_swing_v_max' -> ('swing_v', 'min', negated)."""
    neg = desc.startswith('neg_')
    d = desc[4:] if neg else desc
    if d.endswith(('_max', '_min')):
        base, side = d[:-4], d[-3:]
    else:
        base, side = d, None
    if neg and side:
        side = 'min' if side == 'max' else 'max'
    return base, side, neg


def check(text, simname, corners=None, name='study'):
    """Print the checks and return 0 if the study may run, 1 if not.
    text is the Dakota input; corners the list of corners an optimization
    runs every design at."""
    errs, notes = [], []
    sys.path.insert(0, ROOT)
    from spot import jobs
    if simname not in jobs.SIMS:
        errs.append(f'simulator {simname!r} is not registered in spot/jobs.py')
    if not os.path.exists(SEP):
        errs.append('no specs/separation.json: run `specs/preflight.py separate`')
        sep = None
    else:
        sep = json.load(open(SEP))
        if sep.get('sim_sha256') != sim_hash():
            errs.append('specs/separation.json is stale (simulator code changed): rerun `separate`')
        if not sep.get('ok'):
            errs.append('separation.json: a check did not separate good from bad, or a self-test failed')
    st = parse_study(text)
    desc = st['descriptors']
    if not desc:
        errs.append('no response descriptors found in the study')
    if st['kind'] == 'opt':
        cons = desc[st['n_obj']:st['n_obj'] + st['n_con']]
        if len(st['lower']) != len(cons) or len(st['upper']) != len(cons):
            errs.append('constraint bounds do not match the constraint count')
        objs = desc[:st['n_obj']]
        for rid, text, kind, metric, worst, limit, _ in REQS:
            if kind in ('hard', 'safety'):
                hit = None
                for i, c in enumerate(cons):
                    base, side, neg = split_desc(c)
                    if base == metric and side == worst:
                        hit = i
                if hit is None:
                    errs.append(f'{rid}: {metric} (worst {worst}) is not a constraint')
                    continue
                lo = st['lower'][hit] if hit < len(st['lower']) else None
                hi = st['upper'][hit] if hit < len(st['upper']) else None
                want_ok = (worst == 'max' and hi is not None and abs(hi - limit) <= 1e-9 * max(1, abs(limit))) or \
                          (worst == 'min' and lo is not None and abs(lo - limit) <= 1e-9 * max(1, abs(limit)))
                if not want_ok:
                    errs.append(f'{rid}: constraint {cons[hit]} has bounds ({lo}, {hi}), needs '
                                f'{"upper" if worst == "max" else "lower"} = {limit}')
            elif kind == 'objective':
                if not any(split_desc(o)[0] == metric and split_desc(o)[1] == worst for o in objs):
                    errs.append(f'{rid}: objective {metric} (worst {worst}) is not an objective function')
        if not corners:
            errs.append('optimization study runs at no corners')
        else:
            notes.append(f'corners: {len(corners)}')
        if not re.search(r'\bseed\s*=?\s*\d+', st['text']):
            errs.append('no seed in the study')
    elif st['kind'] == 'sampling':
        for rid, text, kind, metric, worst, limit, _ in REQS:
            if kind in ('hard', 'safety', 'objective') and metric not in desc:
                errs.append(f'{rid}: response {metric} missing from the sampling study')
        if not re.search(r'\bseed\s*=?\s*\d+', st['text']):
            errs.append('no seed in the study')
    else:
        errs.append('study is neither an optimization nor a sampling study')
    print(f'preflight check of {name} (sim {simname}, kind {st["kind"]})')
    for rid, text, kind, *_ in REQS:
        print(f'  {kind:9s} {rid:13s} {text}')
    for n in notes:
        print('  ' + n)
    if sep:
        print(f"  separation.json: {'current' if sep.get('sim_sha256') == sim_hash() else 'STALE'}, "
              f"{'all checks separate' if sep.get('ok') else 'NOT OK'}")
    for e in errs:
        print('REFUSED: ' + e)
    print('PASS' if not errs else 'FAIL')
    return 0 if not errs else 1


# ---------------------------------------------------------------- report
def report_text(name, evals):
    """Coverage per requirement over a study's evaluations (as store.evals
    returns them): how many measured it, passed, failed, or never got to it."""
    counts = {r[0]: {'measured': 0, 'pass': 0, 'fail': 0, 'not_run': 0} for r in REQS if r[3]}
    n_failed_eval = 0
    for e in evals:
        res = e.get('result')
        if not res:
            n_failed_eval += 1
            for c in counts.values():
                c['not_run'] += 1
            continue
        per = [c['metrics'] for c in res['corners']]
        for rid, text, kind, metric, worst, limit, _ in REQS:
            if not metric:
                continue
            vals = [m.get(metric) for m in per]
            if any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) for v in vals):
                counts[rid]['not_run'] += 1
                continue
            counts[rid]['measured'] += 1
            if limit is None:
                continue
            w = max(vals) if worst == 'max' else min(vals)
            counts[rid]['pass' if passes(w, worst, limit) else 'fail'] += 1
    lines = [f'coverage of {name}: {len(evals)} evaluations, {n_failed_eval} with no result',
             f'  {"requirement":13s} {"measured":>8s} {"pass":>6s} {"fail":>6s} {"not run":>8s}']
    for rid, c in counts.items():
        lines.append(f'  {rid:13s} {c["measured"]:8d} {c["pass"]:6d} {c["fail"]:6d} {c["not_run"]:8d}')
    lines.append('  clip_onset    produced by scripts/verify.py for the recommended designs')
    return '\n'.join(lines)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'separate':
        sys.exit(separate())
    if a and a[0] == 'check':
        simname = a[a.index('--sim') + 1] if '--sim' in a else os.environ.get('PZ_SIM', '')
        corners = None
        if '--corners' in a:
            corners = json.load(open(a[a.index('--corners') + 1]))['corners']
        sys.exit(check(open(a[1]).read(), simname, corners, os.path.basename(a[1])))
    if a and a[0] == 'report':
        sys.path.insert(0, os.path.join(ROOT, 'dakota'))
        import store
        print(report_text(a[1], store.evals(a[1])))
        sys.exit(0)
    print(__doc__)
    sys.exit(2)
