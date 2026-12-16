#!/usr/bin/env python3
"""Write a Dakota Latin-hypercube study that checks one v4 frontier design
for stability, HF parasitic oscillation, overload recovery and power-up,
with every process, temperature, part-tolerance and board-parasitic value
drawn at random (no golden run).

    python3 v4/make_mc4.py LABEL EVAL_ID [samples] [--full]

--full writes dakota/v4_mcfull_LABEL/ instead: every sample runs the whole
spec list (design rules, gain, flatness, THD, noise, power, ... then the
stability checks) through PZ_SIM=v4full, and the responses are every metric
in specs/specs.json that applies to Monte Carlo, so the preflight gate can
see each spec being measured.

EVAL_ID is the design's eval number in dakota/v4_casc/run_spotsim/evals.jsonl.
Writes dakota/v4_mc_LABEL/v4_mc_LABEL.in; run it with
    PZ_SIM=v4stab dakota/run_study.sh v4_mc_LABEL spotsim
"""
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'v4', 'sim'))
import run_stab4 as s4  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'v4'))
import analyze_v4 as A  # noqa: E402

RUN = os.path.join(ROOT, 'dakota', 'v4_casc', 'run_spotsim')
RESP = ['pm_main_deg', 'pm_min_deg', 'pm_tv_main_deg', 'gm_db', 'cl_lf_peak_db',
        'step_overshoot_pct', 'kick_decay_max', 'clip_hf_v', 'clip_iout_ma',
        'clip_stuck_us', 'recover_s', 'start_settle_s', 'start_hf_v']
# a sample whose deck fails counts against the design
FAIL = [0, 0, 0, -99, 99, 99, 99, 99, 9999, 1e6, 99, 99, 99]


def full_responses():
    sys.path.insert(0, os.path.join(ROOT, 'specs'))
    import specs as S
    resp, fail = [], []
    for sp in S.load():
        if sp['applies'].get('mc') and sp['metric'] not in resp:
            resp.append(sp['metric'])
            fail.append({'max': 1e6, 'min': -1e6}.get(sp['sense'], -1))
    for k, v in zip(RESP, FAIL):
        if k not in resp:
            resp.append(k)
            fail.append(v)
    return resp, fail


def main():
    args = [a for a in sys.argv[1:] if a != '--full']
    full = '--full' in sys.argv
    label, ev_id = args[0], args[1]
    n = int(args[2]) if len(args) > 2 else 24
    resp, fails_rec = full_responses() if full else (RESP, FAIL)
    sim, stem = ('v4full', f'v4_mcfull_{label}') if full else ('v4stab', f'v4_mc_{label}')
    e = next(json.loads(l) for l in open(os.path.join(RUN, 'evals.jsonl'))
             if json.loads(l)['eval'] == ev_id)
    w, fails = A.evaluate(e)
    assert w is not None and not fails, f'eval {ev_id} is not feasible: {fails}'
    d = dict(e['design'])
    swing = round(w['swing_in_mVrms'], 1)          # worst-corner clean swing
    disc = {k: int(round(d.pop(k))) for k in ('n_jfet', 'topo', 'pz_conn', 'casc')}
    disc['bjt'] = 1
    keep = ['rd', 'rs1', 'cc', 'rdc', 'f_cd', 'vcasc']
    if disc['topo'] == 0:
        keep += ['rb', 'rb_ret', 'f_cs', 'f_cg']
    cont = {k: d[k] for k in keep}
    cont['swing'] = swing
    par = {k: v for k, v in s4.PARASITICS.items()
           if not (disc['topo'] == 1 and k == 'par_esr_big')
           and not (disc['pz_conn'] != 2 and k == 'par_kcold')
           and not (disc['casc'] == 0 and k == 'par_lb')}
    tol = {k: v for k, v in s4.TOLERANCES.items()
           if k in ('tol_rd', 'tol_rs1', 'tol_rf', 'tol_rdc', 'tol_cc', 'tol_cd')
           or (k == 'tol_rb1' and disc['casc'])
           or (disc['topo'] == 0 and k in ('tol_rb', 'tol_cs', 'tol_cg'))}
    logs = {k: v for k, v in par.items() if v[3] == 'log'}
    lins = {k: v for k, v in par.items() if v[3] != 'log'}
    q = lambda ks: ' '.join(f"'{k}'" for k in ks)
    f = lambda vs: '  '.join(f'{v:.4g}' for v in vs)
    lines = [
        '# ' + '=' * 69,
        f'#  v4: Monte Carlo of frontier design {label} (run 4, eval {ev_id}):',
        f'#  {n} Latin-hypercube samples. JFET IDSS / pinch-off spread and channel',
        '#  mismatch (datasheet limits taken as +/-3 sigma), temperature 0..70 C,',
        '#  piezo capacitance, part tolerances and every board parasitic in',
        '#  v4/sim/run_stab4.py PARASITICS are drawn at once: no golden run.',
        '#  Each sample runs loop gain (Tian + Tv), closed-loop LF response, a step,',
        '#  1 ns kicks on gate / source / drain / IN- / V+, a 20 kHz clip at 2x the',
        '#  clean swing, overload recovery, and a dead-start power-up.',
        ('#  Each sample first runs the full performance spec list (gain, flatness,\n'
         '#  THD, noise, power, swing, hum, design rules) at its own temperature.\n' if full else '') +
        f'#  Written by v4/make_mc4.py.  run: PZ_SIM={sim} dakota/run_study.sh {stem} spotsim',
        '# ' + '=' * 69,
        'environment', '  tabular_data', f"    tabular_data_file = '{stem}.dat'",
        'method', '  sampling', '    sample_type lhs', f'    samples = {n}', '    seed = 20261218',
        'variables',
        '  normal_uncertain = 4',
        "    descriptors      'idss'    'vto'    'd_idss'  'd_vto'",
        '    means             385e-6   -1.10     0.0       0.0',
        '    std_deviations    45e-6     0.06     0.017     0.010',
        '    lower_bounds      220e-6   -1.25    -0.05     -0.03',
        '    upper_bounds      500e-6   -0.85     0.05      0.03',
        f'  uniform_uncertain = {2 + len(lins) + len(tol)}',
        f"    descriptors   'cpz' 'temp' {q(lins)} {q(tol)}",
        f'    lower_bounds  0.8e-9 0 {f(v[1] for v in lins.values())} {f(1 - t for t in tol.values())}',
        f'    upper_bounds  1.2e-9 70 {f(v[2] for v in lins.values())} {f(1 + t for t in tol.values())}',
        f'  loguniform_uncertain = {len(logs)}',
        f'    descriptors   {q(logs)}',
        f'    lower_bounds  {f(v[1] for v in logs.values())}',
        f'    upper_bounds  {f(v[2] for v in logs.values())}',
        f'  discrete_state_range = {len(disc)}',
        f'    descriptors   {q(disc)}',
        f'    initial_state {"  ".join(str(v) for v in disc.values())}',
        f'  continuous_state = {len(cont)}',
        f'    descriptors   {q(cont)}',
        f'    initial_state {f(cont.values())}',
        'interface', '  fork', "    analysis_drivers = 'python3 ../driver.py'",
        "    parameters_file = 'params.in'", "    results_file    = 'results.out'", '    file_tag',
        '  asynchronous evaluation_concurrency = 6',
        f'  failure_capture recover = {" ".join(f"{v:g}" for v in fails_rec)}',
        'responses', f'  response_functions = {len(resp)}', f'    descriptors {q(resp)}',
        '  no_gradients', '  no_hessians']
    out = os.path.join(ROOT, 'dakota', stem)
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, f'{stem}.in'), 'w').write('\n'.join(lines) + '\n')
    json.dump({'label': label, 'eval': ev_id, 'design': e['design'], 'swing_mv': swing,
               'worst': {k: v for k, v in w.items() if k != 'per'}},
              open(os.path.join(out, 'point.json'), 'w'), indent=1)
    print(os.path.join(out, f'{stem}.in'))


if __name__ == '__main__':
    main()
