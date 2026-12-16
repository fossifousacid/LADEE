"""Margins across the Monte Carlo samples, per frontier point.

    python3 v4/analyze_mc4.py pz-results.csv [more.csv ...]

Reads the CSV that spot/sprites/summarize.py writes (one line per sample;
a later file's line for the same study and eval replaces an earlier one, so
re-run samples can be appended). Prints the worst value of each margin, the
sample it came from, and how many samples miss each limit."""
import csv, sys

LIMITS = {  # name: (worse direction, limit, what it means)
    'pm_main_deg': ('min', 45.0, 'phase margin (Tian) under 45 deg'),
    'pm_tv_main_deg': ('min', 45.0, 'phase margin (voltage loop) under 45 deg'),
    'gm_db': ('min', 6.0, 'gain margin under 6 dB'),
    'cl_lf_peak_db': ('max', 1.0, 'closed-loop peaking below 1 kHz over 1 dB'),
    'step_overshoot_pct': ('max', 10.0, 'step overshoot over 10 %'),
    'kick_decay_max': ('max', 0.3, 'HF kick still above 30 % after the window'),
    'clip_hf_v': ('max', 0.5, 'HF content while clipping over 0.5 V'),
    'clip_stuck_us': ('max', 10.0, 'stuck at a rail over 10 us after clipping'),
    'recover_s': ('max', 1.0, 'recovery from a 2x overload over 1 s'),
    'start_settle_s': ('max', 3.0, 'start-up settling over 3 s'),
}
# the fail-fast order in v4/sim/run_stab4.py (STAB_SPEC); pm_min_deg is not in
# the CSV, pm_main_deg stands in for it
ORDER = ['pm_main_deg', 'gm_db', 'cl_lf_peak_db', 'kick_decay_max', 'step_overshoot_pct']
SHOW = ['temp', 'idss', 'vto', 'cpz', 'par_kgbw']

rows = {}
for path in sys.argv[1:]:
    for r in csv.DictReader(open(path)):
        rows[(r['study'], r['eval'])] = r

out = {}
for study in sorted({s for s, _ in rows}):
    rs = [r for (s, _), r in rows.items() if s == study]
    print(f'\n== point {study}: {len(rs)} samples, '
          f'{sum(1 for r in rs if r["errors"])} with a simulation error '
          f'({",".join(sorted({r["errors"] for r in rs if r["errors"]})) or "none"})')
    fc = {}
    for r in rs:
        if not r.get('fail_check') and not r['errors']:
            # samples from before fail-fast ran every check: find their first miss
            for k in ORDER:
                d, lim, _ = LIMITS[k]
                if r.get(k) and ((float(r[k]) < lim) if d == 'min' else (float(r[k]) > lim)):
                    r['fail_check'] = k
                    break
        if r.get('fail_check'):
            fc[r['fail_check']] = fc.get(r['fail_check'], 0) + 1
    print(f'  stopped early (first failed check): {fc or "none"};  passed all checks: '
          f'{sum(1 for r in rs if not r.get("fail_check"))}')
    res = {'stopped_at': fc}
    for k, (d, lim, what) in LIMITS.items():
        vals = [(float(r[k]), r) for r in rs if r.get(k)]
        if not vals:
            continue
        v, r = (min if d == 'min' else max)(vals, key=lambda x: x[0])
        miss = sum(1 for x, _ in vals if (x < lim if d == 'min' else x > lim))
        res[k] = {'worst': v, 'misses': miss, 'n': len(vals),
                  'at': {s: r[s] for s in SHOW}, 'eval': r['eval']}
        at = ' '.join(f'{s}={r[s]}' for s in SHOW)
        print(f'  {k:20s} worst {v:9.4g}  ({miss}/{len(vals)} {what})   eval {r["eval"]}: {at}')
    out[study] = res
