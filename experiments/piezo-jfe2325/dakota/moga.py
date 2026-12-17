#!/usr/bin/env python3
"""The optimization studies: a MOGA over buildable part values, run through
Dakota's Python API (study.py) and stored in the study store.

    python3 dakota/moga.py                       # moga_opt: the first study (topology 1, fixed parts)
    python3 dakota/moga.py topo=7                # moga_t7: topology 7's superstructure
    python3 dakota/moga.py topo=1 seeds=dakota/seeds_t1_frontier.json
        options: pop=48 maxeval=288 seed=4249 batch=48 mode=local workers=8 name=moga_t7
    (inside the flake's shell, run it with pz-dakota-python)

Defaults are the ones the searches ran with: population 48 and 288
evaluations per topology (seed 4242 + topology), population 40 and 320 for
moga_opt (seed 4242).

Every design variable takes buildable values only (LESSONS.md): E-series
lists below, as Dakota discrete design sets. ASSUMPTIONS: resistors in the
signal path (rs, rf, rd, ri) are 0.1 % thin film and may take E96 values;
the rest E24; capacitors E12 (C0G), E6 (film) or E3 (electrolytic).
Every SPEC.md requirement is a constraint on its worst case over the
corners in corners_opt.json; stability (phase and gain margin at 10 pF and
1 nF loads, both op-amp loops) is among them, inside the optimizer.
"""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
E6 = [1.0, 1.5, 2.2, 3.3, 4.7, 6.8]
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2,
       6.8, 7.5, 8.2, 9.1]
E96 = [round(10 ** (k / 96), 2) for k in range(96)]
# the standard E96 table differs from the formula in a few places
E96 = [1.00, 1.02, 1.05, 1.07, 1.10, 1.13, 1.15, 1.18, 1.21, 1.24, 1.27, 1.30, 1.33, 1.37, 1.40, 1.43, 1.47,
       1.50, 1.54, 1.58, 1.62, 1.65, 1.69, 1.74, 1.78, 1.82, 1.87, 1.91, 1.96, 2.00, 2.05, 2.10, 2.15, 2.21,
       2.26, 2.32, 2.37, 2.43, 2.49, 2.55, 2.61, 2.67, 2.74, 2.80, 2.87, 2.94, 3.01, 3.09, 3.16, 3.24, 3.32,
       3.40, 3.48, 3.57, 3.65, 3.74, 3.83, 3.92, 4.02, 4.12, 4.22, 4.32, 4.42, 4.53, 4.64, 4.75, 4.87, 4.99,
       5.11, 5.23, 5.36, 5.49, 5.62, 5.76, 5.90, 6.04, 6.19, 6.34, 6.49, 6.65, 6.81, 6.98, 7.15, 7.32, 7.50,
       7.68, 7.87, 8.06, 8.25, 8.45, 8.66, 8.87, 9.09, 9.31, 9.53, 9.76]


def series(base, lo, hi):
    out, dec = [], 1e-15
    while dec < hi * 10:
        for b in base:
            v = float(f'{b * dec:.4g}')
            if lo * (1 - 1e-9) <= v <= hi * (1 + 1e-9):
                out.append(v)
        dec *= 10
    return sorted(set(out))


VARS = [  # name, values, what it is
    ('rs', series(E96, 22, 220), 'JFET source resistors (0.1 % thin film)'),
    ('rf_ratio', [round(10 * x, 1) for x in E96 if 1.69 <= x <= 2.22],
     'rf / rs target; rf = nearest E96 value (sets the gain, about rf / 2 rs)'),
    ('rd', series(E96, 1000, 4700), 'drain resistors (0.1 % thin film)'),
    ('rx_ratio', [x / 2 for x in E24 if 1.0 <= x <= 4.3],
     'rx / ry target; rx = nearest E24 value (drain rail about 18 V / (1 + ratio))'),
    ('ry', series(E24, 1000, 10000), 'drain rail divider, bottom'),
    ('rt', series(E12, 220e3, 4.7e6), 'tail resistor to -18 V'),
    ('cin', series(E6, 22e-9, 1e-6), 'drain to op-amp coupling (film)'),
    ('rz', series(E12, 220e3, 10e6), 'op-amp A DC feedback'),
    ('cc', series(E12, 1e-12, 100e-12), 'op-amp A feedback / input caps (C0G)'),
    ('ri', series(E96, 470, 10000), 'inverter resistors (0.1 % thin film)'),
    ('riso', series(E24, 22, 470), 'output isolation resistor'),
    ('cg', [0.0] + series(E12, 10e-12, 220e-12), 'gate capacitors to ground (C0G), 0 = none'),
    ('cx', [10e-6, 22e-6, 47e-6], 'drain rail decoupling (electrolytic)'),
    ('cb', [0.0] + series(E12, 1e-12, 10e-12), 'inverter feedback capacitor (C0G), 0 = none'),
]
# derived parts: name -> (base part, buildable values, what); study.py
# turns <name>_ratio back into a part value
RATIOS = {'rf': ('rs', series(E96, 300, 4700), 'feedback resistors'),
          'rx': ('ry', series(E24, 1000, 10000), 'drain rail divider, top')}
SEEDS = [  # hand-checked starting designs
    dict(rs=47, rf=887, rd=2210, rx=3300, ry=2200, rt=1e6, cin=100e-9, rz=1e6, cc=47e-12, ri=2210, riso=100,
         cg=47e-12, cx=47e-6, cb=0.0),
    dict(rs=100, rf=1870, rd=2210, rx=3300, ry=2200, rt=1e6, cin=100e-9, rz=1e6, cc=22e-12, ri=1000, riso=100,
         cg=47e-12, cx=47e-6, cb=0.0),
    dict(rs=68.1, rf=1270, rd=2210, rx=3300, ry=2200, rt=1e6, cin=100e-9, rz=1e6, cc=33e-12, ri=1500, riso=100,
         cg=47e-12, cx=47e-6, cb=0.0),
    dict(rs=47, rf=887, rd=2210, rx=3300, ry=2200, rt=1e6, cin=100e-9, rz=1e6, cc=47e-12, ri=1000, riso=100,
         cg=0.0, cx=47e-6, cb=0.0),
]

# ---- superstructure studies, one per topology (sims/circuit.py) -----------
# Every part of a topology is a variable over buildable values. An optional
# branch's list starts with 0 (absent), so the search can drop the branch;
# its other values run over a few decades on a log (E-series) scale.
import sys as _sys
_sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'sims'))
import circuit as _c  # noqa: E402

# key -> (series, lo, hi); ranges are ASSUMPTIONS (a decade or so around a
# sane value, inside the 47 uF largest-capacitor limit)
RANGE = {
    'rs': (E96, 10, 470), 'rd': (E96, 470, 22e3), 'ry': (E24, 1000, 10000), 'rt': (E12, 100, 4.7e6),
    'cin': (E6, 22e-9, 4.7e-6), 'rz': (E12, 100e3, 10e6), 'cc': (E12, 1e-12, 220e-12),
    'ri': (E96, 470, 10000), 'riso': (E24, 22, 470), 'cx': ([1.0, 2.2, 4.7], 10e-6, 47e-6),
    'rg1': (E96, 220, 10e3), 'rg2': (E96, 220, 22e3), 'rsg': (E96, 220, 22e3), 'rk': (E96, 220, 47e3),
    'rn': (E96, 220, 47e3), 'rin': (E96, 100, 10e3), 'rfb': (E96, 470, 47e3),
    'rca': (E24, 1000, 100e3), 'rcb': (E24, 1000, 100e3), 'ccg': (E6, 100e-9, 4.7e-6),
    'rba': (E24, 1000, 100e3), 'rbb': (E24, 1000, 100e3), 'cbg': (E6, 100e-9, 4.7e-6),
    'rna': (E24, 470, 22e3), 'rnb': (E24, 100, 10e3), 'cn': ([1.0, 2.2, 4.7], 10e-6, 47e-6),
    'rfa': (E96, 1000, 47e3), 'rbx': (E24, 10, 1000), 'cbx': ([1.0, 2.2, 4.7], 1e-6, 47e-6),
    'cgf': (E12, 10e-12, 470e-12),
    # optional branches (0 = absent is added below)
    'cg': (E12, 10e-12, 220e-12), 'cb': (E12, 1e-12, 22e-12), 'cff': (E12, 1e-12, 100e-12),
    'cds': (E12, 1e-12, 47e-12), 'cdd': (E12, 1e-12, 47e-12), 'cgx': (E12, 1e-12, 47e-12),
    'czob': (E6, 10e-9, 1e-6), 'rzob': (E24, 4.7, 100), 'ctl': ([1.0, 2.2, 4.7], 1e-6, 47e-6),
    'rtl': (E24, 10, 1000), 'cgb': ([1.0, 2.2, 4.7], 10e-6, 47e-6), 'cbf': (E12, 1e-12, 47e-12),
    'cgn': (E12, 1e-12, 100e-12), 'rgn': (E24, 1000, 100e3), 'cbs': (E6, 10e-9, 1e-6),
    'css': (E12, 1e-12, 47e-12), 'cbt': (E6, 10e-9, 1e-6), 'rfg': (E24, 1000, 100e3),
    'cfg': (E12, 1e-12, 100e-12), 'rfo': (E24, 100e3, 10e6), 'rse': (E24, 10e3, 100e3),
    'rte': (E24, 10e3, 100e3), 'rng': (E24, 100, 10e3), 'cng': (E12, 10e-12, 1e-9),
}
OPTIONAL = set(_c.OPT_C) | set(_c.OPT_R) | {'cx'}
FIXED = {'rng', 'cng'}   # the inverter noise-gain network stays out (as in the first study)


def topo_vars(t):
    """(name, values, what) for topology t; rf and rx through ratios."""
    out = []
    keys = [k for k in _c.DEFAULTS[t] if k != 'topo' and k not in FIXED]
    for k in keys:
        if k == 'rf':
            out.append(('rf_ratio', [round(x, 2) for x in series(E24, 3, 40)], 'rf / rs target'))
            continue
        if k == 'rx':
            out.append(('rx_ratio', [x / 2 for x in E24 if 1.0 <= x <= 4.3], 'rx / ry target'))
            continue
        base, lo, hi = RANGE[k]
        vals = series(base, lo, hi)
        if k in OPTIONAL and not (k == 'cx' and t != 8):
            vals = [0.0] + vals
        out.append((k, vals, k))
    return out


def topo_ratios(t):
    keys = _c.DEFAULTS[t]
    r = {}
    if 'rf' in keys:
        r['rf'] = ('rs', series(E96, 30, 10000), 'feedback resistors')
    if 'rx' in keys:
        r['rx'] = ('ry', series(E24, 1000, 10000), 'drain rail divider, top')
    return r


def topo_seeds(t, extra=()):
    """The topology's hand-set default, the same with every optional branch
    absent, and any designs given (e.g. the first study's frontier)."""
    d0 = {k: v for k, v in _c.DEFAULTS[t].items() if k != 'topo'}
    bare = {k: (0.0 if k in OPTIONAL and k != 'cx' else v) for k, v in d0.items()}
    out = [d0, bare]
    for e in extra:
        x = dict(d0); x.update({k: v for k, v in e.items() if k in d0}); out.append(x)
    return out

# objectives, then constraints: (descriptor, lower, upper); limits from SPEC.md
OBJ = ['noise_uv_max', 'power_mw_max', 'neg_swing_v_max', 'hum_in_v_max']
CON = [('thd_pct_max', None, 0.01), ('low_db_min', -3.0, None), ('gain_db_lo_min', 19.0, None),
       ('gain_db_hi_max', None, 21.0), ('high_db_min', -3.0, None), ('peak_db_max', None, 1.0),
       ('cap_max_max', None, 47e-6), ('vds_sat_min', 0.5, None), ('pm_min', 45.0, None), ('gm_min', 6.0, None),
       ('overshoot_pct_max', None, 10.0), ('recovery_s_max', None, 1.0), ('startup_s_max', None, 3.0),
       ('vds_max_max', None, 30.0)]
FAILV = [100.0, 1000.0, 0.0, 1.0] + [(-1e6 if lo is not None else 1e6) for _, lo, _ in CON]


def snap(name, v, vars_=None):
    """The buildable value of variable `name` nearest to v."""
    vals = dict((n, x) for n, x, _ in (vars_ or VARS))[name]
    return min(vals, key=lambda x: abs(x - v))


def as_vars(design, ratios=None):
    """A part-value design in the study's variables (ratios for RATIOS parts)."""
    d = dict(design)
    for name, (base, _vals, _doc) in (RATIOS if ratios is None else ratios).items():
        d[name + '_ratio'] = d.pop(name) / d[base]
    return d


def study_vars(topo=None, extra_seeds=()):
    """(variables, seed designs, ratios) of moga_opt (topo None) or of a topology."""
    if topo is None:
        return VARS, SEEDS, RATIOS
    return topo_vars(topo), topo_seeds(topo, extra_seeds), topo_ratios(topo)


def seeds_text(vars_, seeds, ratios):
    """The starting population, one design per line, in the variables' order."""
    lines = []
    for s in seeds:
        sv = as_vars(s, ratios)
        lines.append(' '.join(f'{snap(n, sv[n], vars_):.6g}' for n, _, _ in vars_))
    return '\n'.join(lines) + '\n'


def dakota_input(vars_, seeds, ratios, pop, maxeval, seed, batch, topo=None):
    """The MOGA's Dakota input."""
    import study
    fmt = lambda xs: ' '.join(f'{x:.6g}' for x in xs)
    lines = ['# written by dakota/moga.py: MOGA over buildable values, every',
             '# requirement a worst-case constraint over corners_opt.json'
             + (f', topology {topo}' if topo else '')]
    lines += study.environment_block()
    lines += [
        'method',
        '  moga',
        f'    seed = {seed}',
        f'    population_size = {pop}',
        f'    max_function_evaluations = {maxeval}',
        "    initialization_type flat_file = 'seeds.dat'",
        '    fitness_type domination_count',
        '    replacement_type below_limit = 6 shrinkage_fraction = 0.9',
        '    convergence_type metric_tracker percent_change = 0.02 num_generations = 6',
        '    final_solutions = 40',
        'variables',
        '  discrete_design_set',
        f'    real = {len(vars_)}',
        f'      elements_per_variable = {" ".join(str(len(v)) for _, v, _ in vars_)}',
        '      elements = ' + '\n        '.join(fmt(v) for _, v, _ in vars_),
        "      descriptors = " + ' '.join(f"'{n}'" for n, _, _ in vars_),
        '      initial_point = ' + fmt(snap(n, as_vars(seeds[0], ratios)[n], vars_) for n, _, _ in vars_)]
    lines += study.interface_block(batch)
    lines += [
        'responses',
        f'  objective_functions = {len(OBJ)}',
        f'  nonlinear_inequality_constraints = {len(CON)}',
        '    lower_bounds = ' + fmt(lo if lo is not None else -1e30 for _, lo, _ in CON),
        '    upper_bounds = ' + fmt(hi if hi is not None else 1e30 for _, _, hi in CON),
        '  descriptors = ' + ' '.join(f"'{x}'" for x in OBJ + [c for c, _, _ in CON]),
        '  no_gradients',
        '  no_hessians']
    return '\n'.join(lines) + '\n'


def corners():
    import json
    return json.load(open(os.path.join(HERE, 'corners_opt.json')))['corners']


def run(topo=None, extra_seeds=(), pop=None, maxeval=None, seed=None, batch=None, name=None,
        mode='local', workers=None, db=None):
    """Run one MOGA and store it as `name` (moga_opt, or moga_t<topo>)."""
    import study
    pop = pop or (48 if topo else 40)
    maxeval = maxeval or (288 if topo else 320)
    seed = seed or 4242 + (topo or 0)
    name = name or (f'moga_t{topo}' if topo else 'moga_opt')
    vars_, seeds, ratios = study_vars(topo, extra_seeds)
    text = dakota_input(vars_, seeds, ratios, pop, maxeval, seed, batch or pop, topo)
    return study.run(name, text, 'piezo', fail_values=FAILV, corners=corners(),
                     fixed={'topo': topo} if topo else None, ratios=ratios,
                     files={'seeds.dat': seeds_text(vars_, seeds, ratios)},
                     mode=mode, workers=workers, db=db, seed=seed)


if __name__ == '__main__':
    import json, sys
    a = dict(x.split('=', 1) for x in sys.argv[1:])
    t = int(a['topo']) if 'topo' in a else None
    extra = json.load(open(a['seeds'])) if 'seeds' in a else ()   # part-value designs
    num = lambda k: int(a[k]) if k in a else None
    if t:
        print(f'topology {t}: {len(topo_vars(t))} variables, '
              f'{sum(1 for n, v, _ in topo_vars(t) if v and v[0] == 0.0)} of them optional branches')
    run(topo=t, extra_seeds=extra, pop=num('pop'), maxeval=num('maxeval'), seed=num('seed'),
        batch=num('batch'), name=a.get('name'), mode=a.get('mode', 'local'), workers=num('workers'))
