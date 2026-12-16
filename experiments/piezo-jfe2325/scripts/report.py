#!/usr/bin/env python3
"""Write results/RESULTS.md from the verified designs' summary.json files.

    python3 scripts/report.py <name> [<name> ...]

One table per design: every SPEC.md requirement and objective, its limit, the
value at typical, the worst of the 33 corners and the worst Monte Carlo
sample, and whether it holds. Values come only from results/<name>/summary.json.
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'specs'))
import preflight  # noqa: E402

UNIT = {'thd': ('%', 1, 5), 'low_end': ('dB', 1, 3), 'gain_lo': ('dB', 1, 2), 'gain_hi': ('dB', 1, 2),
        'top_end': ('dB', 1, 3), 'peaking': ('dB', 1, 3), 'cap_max': ('µF', 1e6, 3), 'vds_sat': ('V', 1, 3),
        'phase_margin': ('°', 1, 1), 'gain_margin': ('dB', 1, 1), 'overshoot': ('%', 1, 2),
        'recovery': ('s', 1, 3), 'startup': ('s', 1, 3), 'vds_abs_max': ('V', 1, 2),
        'noise': ('µV rms', 1, 3), 'power': ('mW', 1, 1), 'swing': ('V rms', 1, 3), 'hum': ('µV', 1e6, 3)}


def fmt(rid, v):
    if v is None:
        return 'not measured'
    u, k, n = UNIT.get(rid, ('', 1, 4))
    x = v * k
    return f'{x:.{n}g} {u}'.strip() if abs(x) < 1e4 else f'{x:.3e} {u}'


def mark(p):
    return {True: 'pass', False: '**FAIL**', None: ''}[p]


def table(s):
    lines = ['| Requirement | Limit | Typical | Worst corner (33) | Worst Monte Carlo | Holds |',
             '|---|---|---|---|---|---|']
    for rid, text, kind, metric, worst, limit, _ in preflight.REQS:
        if not metric:
            continue
        lim = 'minimize' if kind == 'objective' and worst == 'max' else 'maximize' if kind == 'objective' \
            else ('≤ ' if worst == 'max' else '≥ ') + fmt(rid, limit)
        cells = []
        ok = True if kind != 'objective' else None
        for part in ('typical', 'corners', 'mc'):
            v = s.get(part, {}).get(rid)
            if v is None:
                cells.append('not run')
                ok = None if kind == 'objective' else False
                continue
            cells.append(fmt(rid, v[0]) + ('' if v[1] is not False else ' (fails)'))
            if v[1] is False:
                ok = False
        name = text if len(text) < 60 else text[:57] + '...'
        lines.append(f'| {name} | {lim} | ' + ' | '.join(cells) + f' | {mark(ok)} |')
    return '\n'.join(lines)


def main():
    names = sys.argv[1:]
    out = ['# Results against every SPEC.md requirement', '',
           'Each design is checked at typical, at all 33 corners (dakota/corners_full.json) and in',
           'Monte Carlo (Dakota LHS, seed and count below). "Worst" is the worst value over that set.',
           'SPEC.md calls a design verified only if every requirement holds in all three.', '']
    for n in names:
        s = json.load(open(os.path.join(ROOT, 'results', n, 'summary.json')))
        v = s.get('verified')
        out += [f'## Design {n}: ' + ('verified' if v else 'NOT verified' if v is False else 'incomplete'), '',
                f'Schematic: [results/{n}/SCHEMATIC.md]({n}/SCHEMATIC.md). '
                f'Monte Carlo: {s.get("mc_n")} samples, seed {s.get("mc_seed")}.', '', table(s), '']
        if s.get('corner_fails'):
            out.append('Corners that failed: ' + '; '.join(f'{k}: {", ".join(f or ["run"])}'
                                                           for k, f in s['corner_fails'].items()) + '.')
            out.append('')
        if s.get('mc_failed_samples'):
            out.append(f'Monte Carlo samples that failed: {len(s["mc_failed_samples"])} (listed in summary.json).')
            out.append('')
        co = s.get('clip_onset')
        if co:
            out.append('THD clip onset at typical (report only), input V rms: THD %')
            out.append('')
            out.append(', '.join(f'{r["vrms_in"]:.3g}: {r["thd_pct"]:.3g}' for r in co
                                 if r.get('thd_pct') is not None))
            out.append('')
    open(os.path.join(ROOT, 'results', 'RESULTS.md'), 'w').write('\n'.join(out) + '\n')
    print('results/RESULTS.md written for', ', '.join(names))


if __name__ == '__main__':
    main()
