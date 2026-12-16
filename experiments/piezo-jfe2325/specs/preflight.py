#!/usr/bin/env python3
"""Preflight gate and coverage report for every Dakota run.

    preflight.py check  <study.in> [--sim v4full]   before Dakota starts
    preflight.py report <study.in> <run dir>         after it ends
    preflight.py selftest [--force]                  the check of the checks

check refuses (exit 2) when any spec that applies to this kind of run
  - has no limit (limits come only from the user's own words),
  - is not measured by the run's simulator (PZ_SIM),
  - is missing from the study's Dakota responses, or carries a different
    bound there than specs.json,
  - fails its self-test: the known-bad case must fail, the known-good case
    must pass, and the two must sit at least min_gap apart,
  - or is a design spec the study's own design breaks.
It prints the coverage table either way. report prints the same table with
what the run actually measured: per spec, how many samples passed, failed,
or stopped before reaching it.
"""
import hashlib, json, math, os, re, sys, glob
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'v4', 'sim'))
import specs as SPECS  # noqa: E402
CONDITIONS = SPECS.conditions()

CACHE = os.path.join(HERE, 'selftest_cache')
STAGE_OF = {'pm_min_deg': 'loop', 'gm_db': 'loop', 'cl_lf_peak_db': 'loop', 'kick_decay_max': 'kick',
            'step_overshoot_pct': 'step', 'clip_hf_v': 'clip', 'recover_s': 'recover', 'start_settle_s': 'startup'}
SIM_FILES = ['v4/sim/run_sim4.py', 'v4/sim/run_stab4.py', 'v4/sim/run_full4.py', 'v3/sim/run_stab3.py',
             'v4/circuit/t4b_dc.cir', 'v4/circuit/t4a_blocked.cir', 'specs/specs.py']


# ---------------------------------------------------------------- study file
def parse_study(path):
    txt = re.sub(r'#.*', '', open(path).read())
    kind = 'mc' if re.search(r'^\s*sampling\b', txt, re.M) else 'optimization'
    resp = txt[txt.index('responses'):]
    desc = re.search(r"descriptors\s+((?:'[^']*'\s*)+)", resp)
    names = re.findall(r"'([^']*)'", desc.group(1)) if desc else []
    nobj = int((re.search(r'objective_functions\s*=\s*(\d+)', resp) or [0, 0])[1])
    m = re.search(r'nonlinear_inequality_constraints\s*=\s*(\d+)\s*lower_bounds([-+\d.eE\s]*)upper_bounds([-+\d.eE\s]*)', resp)
    cons = {}
    if m:
        lo = [float(x) for x in m.group(2).split()]
        hi = [float(x) for x in m.group(3).split()]
        for n, a, b in zip(names[nobj:], lo, hi):
            cons[n] = (a, b)
    state = {}
    for block in re.finditer(r"(discrete_state_range|continuous_state)\s*=\s*\d+\s*descriptors((?:\s*'[^']*')+)\s*initial_state([-+\d.eE\s]*)", txt):
        ks = re.findall(r"'([^']*)'", block.group(2))
        state.update(zip(ks, [float(x) for x in block.group(3).split()]))
    ranges = {}
    for block in re.finditer(r"discrete_design_range\s*=\s*\d+\s*descriptors((?:\s*'[^']*')+)\s*lower_bounds([-+\d.eE\s]*)upper_bounds([-+\d.eE\s]*)", txt):
        ks = re.findall(r"'([^']*)'", block.group(1))
        for k, a, b in zip(ks, block.group(2).split(), block.group(3).split()):
            ranges[k] = (int(float(a)), int(float(b)))
    return dict(kind=kind, objectives=names[:nobj], constraints=cons, responses=names, state=state, ranges=ranges)


def response_ok(sp, st):
    """Is this spec carried by the study's Dakota responses, with its limit?"""
    met = sp['metric']
    if st['kind'] == 'mc':
        return (met in st['responses'], 'recorded' if met in st['responses'] else 'not in the responses')
    key = met + ('_max' if sp['sense'] == 'max' else '_min')
    if key not in st['constraints']:
        return False, f'no constraint {key}'
    lo, hi = st['constraints'][key]
    bound = hi if sp['sense'] == 'max' else lo
    if sp['limit'] is not None and abs(bound - sp['limit']) > 1e-9 * max(1, abs(sp['limit'])):
        return False, f'bound {bound:g} in the study, limit {sp["limit"]:g} in the specs'
    return True, f'constraint {key}'


# ---------------------------------------------------------------- self-test
def point(label):
    pt = json.load(open(os.path.join(ROOT, 'dakota', f'v4_mc_{label}', 'point.json')))
    d = {k: v for k, v in pt['design'].items() if k not in ('rb', 'f_cs', 'f_cg', 'rb_ret')}
    d.update(casc=1, bjt=1, swing=pt['swing_mv'])
    return d


def case_params(case):
    if isinstance(case, str):
        return point(case), 25.0
    d = point('A')
    over = dict(case)
    temp = over.pop('_temp', 25.0)
    d.update(over)
    return d, temp


def sim_hash():
    h = hashlib.sha256()
    for f in SIM_FILES:
        h.update(open(os.path.join(ROOT, f), 'rb').read())
    return h.hexdigest()[:16]


def _run_case(job):
    import run_full4, run_stab4
    case, kinds, stages = job
    p, temp = case_params(case)
    m = {}
    if 'design' in kinds or 'perf' in kinds:
        m.update(run_full4.design_metrics(p))
    if 'perf' in kinds:
        import run_sim4
        q = run_full4.with_tolerances(p)
        q['startup'] = 0
        q.pop('swing', None)
        m.update({k: v for k, v in run_sim4.run(q, temp_c=temp).items() if isinstance(v, (int, float))})
    if 'stab' in kinds:
        q = dict(p)
        sw = q.pop('swing', None)
        r = run_stab4.run(q, temp_c=temp, swing_mv=sw, fail_fast=False, stages=tuple(stages),
                          do_startup='startup' in stages)
        m.update({k: v for k, v in r.items() if isinstance(v, (int, float)) and k in STAGE_OF})
    return m


def selftest(force=False, quiet=False):
    """{spec id: (ok, why)}. Each case is simulated once per version of the
    sim code and cached in specs/selftest_cache/."""
    specs = SPECS.load()
    os.makedirs(CACHE, exist_ok=True)
    sh = sim_hash()
    need = {}                                   # case key -> (case, kinds, stages)
    for sp in specs:
        for role in ('good', 'bad'):
            c = sp['cases'][role]
            if c is None:
                continue
            k = json.dumps(c, sort_keys=True)
            _, kinds, stages = need.get(k, (c, set(), set()))
            kinds |= set(sp['sims'])
            if sp['metric'] in STAGE_OF:
                stages.add(STAGE_OF[sp['metric']])
            need[k] = (c, kinds, stages)
    results, todo = {}, []
    for k, (c, kinds, stages) in need.items():
        f = os.path.join(CACHE, hashlib.sha256((sh + k + json.dumps(sorted(kinds)) + json.dumps(sorted(stages))).encode()).hexdigest()[:20] + '.json')
        if os.path.exists(f) and not force:
            results[k] = json.load(open(f))
        else:
            todo.append((k, f, (c, sorted(kinds), sorted(stages))))
    if todo:
        if not quiet:
            print(f'self-test: simulating {len(todo)} case(s) (sim code {sh})', flush=True)
        with ProcessPoolExecutor(int(os.environ.get('PZ_SELFTEST_JOBS', '4'))) as ex:
            for (k, f, _), m in zip(todo, ex.map(_run_case, [t[2] for t in todo])):
                json.dump(m, open(f, 'w'))
                results[k] = m
    out = {}
    for sp in specs:
        g, b = sp['cases']['good'], sp['cases']['bad']
        if g is None or b is None:
            out[sp['id']] = (False, 'no known-' + ('bad' if b is None else 'good') + ' case')
            continue
        vg = results[json.dumps(g, sort_keys=True)].get(sp['metric'])
        vb = results[json.dumps(b, sort_keys=True)].get(sp['metric'])
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (vg, vb)):
            out[sp['id']] = (False, f'metric not produced (good {vg}, bad {vb})')
            continue
        worse = {'max': vb - vg, 'min': vg - vb, 'eq': abs(vb - vg)}[sp['sense']]
        if worse < sp['cases']['min_gap']:
            out[sp['id']] = (False, f'bad case only {worse:.3g} worse than good (needs {sp["cases"]["min_gap"]:g}); good {vg:.4g}, bad {vb:.4g}')
            continue
        if sp['limit'] is not None:
            jg, jb = SPECS.judge(sp, vg), SPECS.judge(sp, vb)
            if jg != 'pass' or jb != 'fail':
                out[sp['id']] = (False, f'good {vg:.4g} -> {jg}, bad {vb:.4g} -> {jb}')
                continue
            out[sp['id']] = (True, f'good {vg:.4g} passes, bad {vb:.4g} fails')
        else:
            out[sp['id']] = (True, f'sim detects it: good {vg:.4g}, bad {vb:.4g} (no limit to judge)')
    return out


# ---------------------------------------------------------------- the gate
def design_check(st):
    """Design specs on the study's own design: its fixed state (MC) or every
    discrete choice it can make (optimization)."""
    import run_full4, run_sim4
    import itertools
    if st['kind'] == 'mc':
        variants = [st['state']]
    else:
        keys = [k for k in ('pz_conn', 'topo', 'n_jfet') if k in st['ranges']]
        variants = [dict(zip(keys, combo)) for combo in
                    itertools.product(*[range(st['ranges'][k][0], st['ranges'][k][1] + 1) for k in keys])]
    worst = {}
    for v in variants:
        p = dict(run_sim4.DEFAULTS)
        p.update({k: x for k, x in v.items() if k != 'swing'})
        dm = run_full4.design_metrics(p)
        for k, x in dm.items():
            worst.setdefault(k, []).append(x)
    return worst


def table(rows, title):
    w = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    print(f'\n== {title} ==')
    for n, r in enumerate(rows):
        print('  ' + '  '.join(str(c).ljust(w[i]) for i, c in enumerate(r)).rstrip())
        if n == 0:
            print('  ' + '  '.join('-' * x for x in w))


def fmt_lim(sp):
    if sp['limit'] is None:
        return 'NONE' + (f' (suggest {sp["proposed"]:g})' if sp['proposed'] is not None else '')
    op = {'min': '>=', 'max': '<=', 'eq': '='}[sp['sense']]
    return f'{op} {sp["limit"]:g} {sp["unit"]}'.strip()


def check(study, sim, run_selftest=True):
    specs = SPECS.load()
    st = parse_study(study)
    kinds = SPECS.SIM_KINDS.get(sim, set())
    st_res = selftest() if run_selftest else {}
    dsg = design_check(st)
    rows = [('spec', 'metric', 'limit', 'measured by ' + sim, 'in Dakota', 'self-test', 'status')]
    blocked = []
    for sp in specs:
        if not sp['applies'].get(st['kind'], False):
            rows.append((sp['id'], sp['metric'], fmt_lim(sp), '-', '-', '-', f'SKIPPED: not applied to {st["kind"]} runs'))
            continue
        why = []
        met = sp['metric']
        objective = st['kind'] == 'optimization' and any(
            o in (met + '_max', met + '_min', 'neg_' + met + '_max', 'neg_' + met + '_min', met) for o in st['objectives'])
        if sp['limit'] is None and not objective and not sp.get('record_only'):
            why.append('no limit from you')
        cond = CONDITIONS.get(sp.get('condition'), {})
        if cond.get('pending'):
            why.append(f"test condition {sp['condition']} not settled ({len(cond['pending'])} question(s) open)")
        measured = bool(set(sp['sims']) & kinds)
        if not measured:
            why.append(f'{sim} does not measure it')
        if 'design' in sp['sims']:
            inres, rtxt = True, 'checked here'
            vals = dsg.get(sp['metric'], [])
            if sp['limit'] is not None and any(SPECS.judge(sp, v) != 'pass' for v in vals):
                why.append(f'the study design breaks it ({vals})')
        elif objective and sp['limit'] is None:
            inres, rtxt = True, 'objective (Dakota maps the trade-off)'
        else:
            inres, rtxt = response_ok(sp, st)
            if not inres:
                why.append(rtxt)
        ok, stxt = st_res.get(sp['id'], (None, 'not run'))
        if run_selftest and not ok:
            why.append('self-test: ' + stxt)
        status = ('BLOCKED: ' + '; '.join(why) if why else
                  'RECORDED: no limit, by your choice' if sp.get('record_only') else
                  'EXPLORED: objective, no limit yet' if objective and sp['limit'] is None else 'CHECKED')
        if why:
            blocked.append(sp['id'])
        rows.append((sp['id'], sp['metric'], fmt_lim(sp), 'yes' if measured else 'NO', rtxt if inres else 'NO',
                     ('ok' if ok else 'FAIL') if run_selftest else 'skipped', status))
    table(rows, f'PREFLIGHT  {os.path.basename(study)}  ({st["kind"]}, sim {sim})')
    if blocked:
        print(f'\nREFUSED: {len(blocked)} spec(s) block this run: {", ".join(blocked)}')
    else:
        print('\nCLEARED: every spec that applies is limited, measured, wired into Dakota and self-tested.')
    return not blocked


def report(study, rundir):
    specs = SPECS.load()
    st = parse_study(study)
    recs = []
    for line in open(os.path.join(rundir, 'evals.jsonl')):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        for c in (r.get('result') or {}).get('corners', []):
            recs.append(c['metrics'])
    rows = [('spec', 'limit', 'checked', 'pass', 'fail', 'no limit', 'not reached', 'status')]
    for sp in specs:
        if not sp['applies'].get(st['kind'], False):
            rows.append((sp['id'], fmt_lim(sp), 0, 0, 0, 0, 0, 'SKIPPED: not applied'))
            continue
        c = {'pass': 0, 'fail': 0, 'no_limit': 0, 'missing': 0, 'not_run': 0}
        for m in recs:
            c[SPECS.judge(sp, m[sp['metric']]) if sp['metric'] in m else 'not_run'] += 1
        n = c['pass'] + c['fail'] + c['no_limit']
        status = ('FAILED' if c['fail'] else 'CHECKED') if n else 'NOT CHECKED'
        rows.append((sp['id'], fmt_lim(sp), n, c['pass'], c['fail'], c['no_limit'], c['not_run'] + c['missing'], status))
    table(rows, f'COVERAGE  {os.path.basename(rundir)}  ({len(recs)} evaluations)')


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == 'check':
        sim = a[a.index('--sim') + 1] if '--sim' in a else os.environ.get('PZ_SIM', 'v1')
        sys.exit(0 if check(a[1], sim, run_selftest='--no-selftest' not in a) else 2)
    if a[0] == 'report':
        report(a[1], a[2])
    elif a[0] == 'selftest':
        res = selftest(force='--force' in a)
        rows = [('spec', 'self-test', 'detail')] + [(k, 'ok' if v[0] else 'FAIL', v[1]) for k, v in res.items()]
        table(rows, 'SELF-TEST (known-good must pass, known-bad must fail)')
        sys.exit(0 if all(v[0] for v in res.values()) else 1)
