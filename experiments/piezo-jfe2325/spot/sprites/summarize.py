"""Compact text summary of Monte Carlo runs, small enough to pass on as text.

    python3 spot/sprites/summarize.py A B C D > ~/pz-results.csv

One line per sample: study, eval, the sampled JFET and temperature values
(from Dakota's tabular file) and the stability margins (from the driver's
evals.jsonl), the first spec check the sample failed (it stops there, so
later columns stay empty), and any simulation error as a short code."""
import csv, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IN = ['temp', 'idss', 'vto', 'd_idss', 'd_vto', 'cpz', 'par_kgbw']
OUT = ['pm_main_deg', 'pm_tv_main_deg', 'gm_db', 'cl_lf_peak_db', 'step_overshoot_pct',
       'kick_decay_max', 'clip_hf_v', 'clip_iout_ma', 'clip_stuck_us', 'recover_s',
       'start_settle_s', 'start_hf_v']
ERR = {'loop_error': 'L', 'step_error': 'S', 'kick_error': 'K', 'clip_error': 'C',
       'recover_error': 'R', 'startup_error': 'U'}


def fmt(v):
    return f'{v:.4g}' if isinstance(v, (int, float)) and not isinstance(v, bool) else ''


w = csv.writer(sys.stdout, lineterminator='\n')
w.writerow(['study', 'eval'] + IN + OUT + ['fail_check', 'fail_value', 'errors', 'worker'])
for label in sys.argv[1:]:
    run = os.path.join(ROOT, 'dakota', f'v4_mc_{label}', 'run_fly')
    tab = {}
    with open(os.path.join(run, f'v4_mc_{label}.dat')) as f:
        head = f.readline().lstrip('%').split()
        for line in f:
            row = dict(zip(head, line.split()))
            tab[row['eval_id']] = row
    for line in open(os.path.join(run, 'evals.jsonl')):
        d = json.loads(line)
        ev = str(d.get('eval'))
        res = d.get('result') or {}
        m = ((res.get('corners') or [{}])[0]).get('metrics', {})
        x = tab.get(ev, {})
        errs = ''.join(c for k, c in ERR.items() if k in m) or ('X' if not m else '')
        w.writerow([label, ev] + [fmt(float(x[k])) if k in x else '' for k in IN]
                   + [fmt(m.get(k)) for k in OUT]
                   + [m.get('fail_check', ''), fmt(m.get('fail_value')), errs, res.get('worker', '')])
