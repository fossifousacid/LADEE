#!/usr/bin/env python3
"""v3 results: the noise / power / swing frontier that Dakota found, and a map
of where each limit sits. No design is picked here: the user chooses.

    python3 v3/analyze_v3.py frontier   after v3_pareto   (plots, representative points,
                                                         writes the Monte Carlo studies)
    python3 v3/analyze_v3.py report     after the v3_mc_* studies (MC plot, summary.json)
"""
import json, math, os, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'dakota'))
sys.path.insert(0, os.path.join(ROOT, 'v2', 'sim'))
sys.path.insert(0, os.path.join(ROOT, 'v3', 'sim'))
import analyze as v1  # noqa: E402  (read_dat, spot timeline, plot style)
import run_sim3  # noqa: E402

DOCS = os.path.join(ROOT, 'v3', 'docs')
PARETO = os.path.join(ROOT, 'dakota', 'v3_pareto', 'run_spotsim')
CORNERS = json.load(open(os.path.join(ROOT, 'dakota', 'corners_v2.json')))['corners']
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1,
       5.6, 6.2, 6.8, 7.5, 8.2, 9.1]
E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
VOUT_MAX, IOUT_MAX = 17.75, 45e-3      # OPA1692 model at +-18 V (v3/README.md, "op amp checks")

# the reason a design fails, checked in this order (first one wins)
REASONS = [('sim', 'no valid simulation (transient too slow / no convergence)', '#bbbbbb'),
           ('vds', 'JFET out of saturation (VDS margin under 0.5 V)', '#d95f02'),
           ('gain', 'gain, flatness or peaking off', '#7570b3'),
           ('thd', 'THD over limit at 50 mV or 300 mV', '#e7298a'),
           ('swing', 'THD over 0.1 % near the claimed max swing', '#e6ab02'),
           ('ok', 'meets every limit', '#1b9e77')]
RCOL = {k: c for k, _, c in REASONS}
RLAB = {k: l for k, l, _ in REASONS}


def nearest(x, series):
    d = 10 ** math.floor(math.log10(x))
    cands = [s * d for s in series] + [series[0] * d * 10]
    return min(cands, key=lambda c: abs(math.log(c / x)))


def up_e6(x):
    """Next standard capacitor value up (E6); a bigger DC-blocking cap only flattens the low end."""
    d = 10 ** math.floor(math.log10(x) + 1e-9)
    for v in (1.0, 1.5, 2.2, 3.3, 4.7, 6.8, 10.0):
        if v * d >= x * 0.999:
            return v * d


def eng(x, unit=''):
    for s, f in (('G', 1e9), ('M', 1e6), ('k', 1e3), ('', 1), ('m', 1e-3), ('u', 1e-6), ('n', 1e-9),
                 ('p', 1e-12)):
        if abs(x) >= f * 0.999:
            return f'{x / f:.3g}{s}{unit}'
    return f'{x:g}{unit}'


def worst(per):
    """Worst case over corners, the same way dakota/driver.py aggregates."""
    g = lambda k, f: f(m[k] for m in per) if all(k in m for m in per) else None  # noqa: E731
    return {'ok': all(m.get('ok') for m in per),
            'noise': g('noise_in_uVrms', max), 'power': g('power_mW', max),
            'swing': g('swing_in_mVrms', min), 'thd_nom': g('thd_nom_pct', max),
            'thd_max': g('thd_max_pct', max), 'thd_swing': g('thd_swing_pct', max),
            'vds_margin': g('vds_margin', min), 'peak': g('peak_db', max), 'flat': g('flat_db', min),
            'gain_lo': g('gain_db', min), 'gain_hi': g('gain_db', max),
            'swing_limit': [m.get('swing_limit') for m in per]}


def reason(w):
    if w['vds_margin'] is not None and w['vds_margin'] < 0.5:
        return 'vds'
    if w['gain_lo'] is not None and (w['gain_lo'] < 19 or w['gain_hi'] > 21 or
                                     (w['flat'] is not None and w['flat'] < -1) or
                                     (w['peak'] is not None and w['peak'] > 1)):
        return 'gain'
    if w['thd_nom'] is None or w['thd_max'] is None:
        return 'thd' if w['noise'] is not None and w['vds_margin'] is not None else 'sim'
    if w['thd_nom'] > 0.01 or w['thd_max'] > 0.1:
        return 'thd'
    if w['thd_swing'] is None or w['thd_swing'] > 0.1:
        return 'swing'
    return 'ok' if w['ok'] else 'sim'


def load():
    rows, seen = [], set()
    for line in open(os.path.join(PARETO, 'evals.jsonl')):
        r = json.loads(line)
        if r['eval'] in seen or not r.get('result'):
            continue
        seen.add(r['eval'])
        per = [c['metrics'] for c in r['result']['corners']]
        w = worst(per)
        d = r['design']
        typ = per[0]
        n = int(round(d['n_jfet']))
        rsh = d['rs1'] * d['rb'] / (d['rs1'] + d['rb'])
        gain = 10.0
        rf = (gain - 1) * rsh
        rload = 1 / (1 / (rf + rsh) + 1 / d['rdc'])
        rows.append({'eval': int(r['eval']), 'design': d, 'n': n, 'w': w, 'why': reason(w), 'typ': typ,
                     'per': per, 'id_ch_uA': (typ.get('id_jfet_uA') or float('nan')) / n,
                     'idiode_pA': typ.get('idiode_pA', float('nan')), 'ileak_pA': typ.get('ileak_pA', float('nan')),
                     'rload': rload, 'rsh': rsh})
    return rows


def front3(rows):
    """Non-dominated set in (noise, power, -swing)."""
    key = lambda r: (r['w']['noise'], r['w']['power'], -r['w']['swing'])  # noqa: E731
    out = []
    for r in rows:
        a = key(r)
        if not any(all(b <= x for b, x in zip(key(o), a)) and any(b < x for b, x in zip(key(o), a))
                   for o in rows if o is not r):
            out.append(r)
    return sorted(out, key=lambda r: r['w']['power'])


def front2(rows):
    out = []
    for r in rows:
        if not any(o['w']['noise'] <= r['w']['noise'] and o['w']['power'] <= r['w']['power'] and
                   (o['w']['noise'] < r['w']['noise'] or o['w']['power'] < r['w']['power']) for o in rows):
            out.append(r)
    return sorted(out, key=lambda r: r['w']['power'])


def rounded(d):
    """Round a Dakota design to E24 / E12 parts; RF is rounded too and the gain follows."""
    rb, rs1 = nearest(d['rb'], E24), nearest(d['rs1'], E24)
    rsh = rs1 * rb / (rs1 + rb)
    rf = nearest(9 * rsh, E24)
    return {'n_jfet': int(round(d['n_jfet'])), 'rb': rb, 'rg': nearest(d['rg'], E12),
            'rd': nearest(d['rd'], E24), 'rs1': rs1, 'gain': 1 + rf / rsh,
            'cc': nearest(d['cc'], E12), 'rdc': nearest(d['rdc'], E12)}, rf


def at_corners(design):
    res = {}
    for c in CORNERS:
        p = dict(design); p.update(c['process'])
        res[c['name']] = run_sim3.run(p, temp_c=c['temp'])
    return res


def candidates(feas):
    """A few points that span the frontier, each as a ranked candidate list (the first one that still
    meets every limit after rounding to standard parts is used). Examples to compare, not a pick."""
    wide = lambda rs: [r for r in rs if r['w']['swing'] >= 1000] or rs  # noqa: E731
    by_noise = lambda rs: sorted(rs, key=lambda r: (r['w']['noise'], r['w']['power']))  # noqa: E731
    by_power = lambda rs: sorted(rs, key=lambda r: (r['w']['power'], r['w']['noise']))  # noqa: E731
    two = [r for r in feas if r['n'] == 2]
    one = [r for r in feas if r['n'] == 1]
    return [('A', 'lowest noise: 2 JFET channels, swing over 1 V rms', by_noise(wide(two))),
            ('B', 'lowest noise with 1 JFET channel, swing over 1 V rms', by_noise(wide(one))),
            ('C', 'lowest power that stays under 1 uV', by_power([r for r in feas if r['w']['noise'] < 1.0])),
            ('D', 'lowest power of all (the floor)', by_power(feas))]


def representatives(feas):
    points = {}
    for k, lab, cands in candidates(feas):
        for r in cands[:8]:
            d, rf = rounded(r['design'])
            res = at_corners(d)
            w = worst(list(res.values()))
            w['why'] = reason(w)
            print(k, lab, r['eval'], d, f"noise {w['noise']} power {w['power']} swing {w['swing']}"
                  f" thd {w['thd_nom']} {w['thd_max']} {w['thd_swing']} -> {w['why']}")
            if w['why'] == 'ok':
                typ = res['typ']
                points[k] = {'label': lab, 'dakota_eval': r['eval'], 'dakota_design': r['design'],
                             'dakota_worst': {x: r['w'][x] for x in ('noise', 'power', 'swing')},
                             'design': d, 'rf': rf, 'cs': typ.get('cs'), 'cg': typ.get('cg'), 'worst': w,
                             'id_jfet_uA_typ': typ.get('id_jfet_uA'), 'isup_p_mA_typ': typ.get('isup_p_mA'),
                             'isup_n_mA_typ': typ.get('isup_n_mA'), 'corners': res}
                break
    return points


def frontier():
    os.makedirs(DOCS, exist_ok=True)
    rows = load()
    feas = [r for r in rows if r['why'] == 'ok']
    f3 = front3(feas)
    print(f'{len(rows)} designs, {len(feas)} meet every limit, {len(f3)} on the 3-objective frontier')
    counts = {k: sum(1 for r in rows if r['why'] == k) for k, _, _ in REASONS}
    print(counts)

    points = representatives(feas)
    json.dump(points, open(os.path.join(DOCS, 'frontier_points.json'), 'w'), indent=1, default=float)

    # the schematic shows point C (the knee) as an example, labelled as such
    k = 'B' if 'B' in points else sorted(points)[0]
    p = points[k]; d = p['design']
    sch = {'rb': eng(d['rb']), 'rg': eng(d['rg']), 'rd': eng(d['rd']), 'rs1': eng(d['rs1']),
           'rf': eng(p['rf']), 'cc': eng(d['cc']), 'rdc': eng(d['rdc']), 'cs': eng(up_e6(p['cs'])), 'cg': eng(up_e6(p['cg'])),
           'cd': '100u', 'n': str(d['n_jfet']), 'vs': '18',
           'title_note': f"frontier point {k} ({p['label']}), an example from the frontier, not a final pick"}
    json.dump({'point': k, 'schematic': sch}, open(os.path.join(DOCS, 'schematic_point.json'), 'w'), indent=1)

    write_mc(points)
    plots(rows, feas, f3, points)
    table(points)
    json.dump({'evaluations': len(rows), 'feasible': len(feas), 'frontier_size': len(f3), 'fail_counts': counts,
               'frontier': [{'eval': r['eval'], 'n_jfet': r['n'], 'noise': r['w']['noise'], 'power': r['w']['power'],
                             'swing': r['w']['swing'], 'id_ch_uA': r['id_ch_uA'], 'design': r['design']} for r in f3]},
              open(os.path.join(DOCS, 'pareto_summary.json'), 'w'), indent=1, default=float)


def table(points):
    lines = ['| point | what it is | JFETs | RB | RD | RS1 / RF | noise (worst) | power (worst) | clean swing (worst) |'
             ' THD 50 mV / 300 mV |',
             '|---|---|---|---|---|---|---|---|---|---|']
    for k, p in points.items():
        d, w = p['design'], p['worst']
        lines.append(f"| {k} | {p['label']} | {d['n_jfet']} | {eng(d['rb'])} | {eng(d['rd'])} | "
                     f"{eng(d['rs1'])} / {eng(p['rf'])} | {w['noise']:.3f} uV | {w['power']:.1f} mW | "
                     f"{w['swing'] / 1e3:.2f} V rms | {w['thd_nom']:.2g} % / {w['thd_max']:.2g} % |")
    open(os.path.join(DOCS, 'frontier_table.md'), 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


def plots(rows, feas, f3, points):
    INK = v1.INK
    # ---- 1. frontier: noise vs power, colour = swing
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    bad = [r for r in rows if r['why'] != 'ok' and r['w']['noise'] and r['w']['power'] and r['w']['noise'] < 5]
    ax.scatter([r['w']['power'] for r in bad], [r['w']['noise'] for r in bad], s=8, color='#e4e4e4',
               label='fails a limit')
    sw = np.array([r['w']['swing'] / 1e3 for r in feas])
    sc = ax.scatter([r['w']['power'] for r in feas], [r['w']['noise'] for r in feas], c=sw, cmap='viridis',
                    s=[22 if r['n'] == 2 else 22 for r in feas], marker='o', edgecolors='none', alpha=0.9)
    on = [r for r in f3]
    ax.scatter([r['w']['power'] for r in on], [r['w']['noise'] for r in on], s=40, facecolors='none',
               edgecolors=INK, linewidths=0.7, label='on the frontier (noise, power, swing)')
    f2 = front2(feas)
    ax.plot([r['w']['power'] for r in f2], [r['w']['noise'] for r in f2], color=INK, lw=0.8)
    for k, p in points.items():
        w = p['worst']
        ax.plot(w['power'], w['noise'], marker='*', ms=13, color='#d95f02', ls='none')
        ax.annotate(k, (w['power'], w['noise']), xytext=(6, 4), textcoords='offset points', fontsize=10,
                    fontweight='bold', color='#d95f02')
    cb = fig.colorbar(sc, ax=ax, pad=0.01)
    cb.set_label('clean input swing, worst corner [V rms]')
    lo = min(r['w']['noise'] for r in feas)
    hi = max(r['w']['noise'] for r in f3)
    ax.set_ylim(lo * 0.93, max(hi * 1.15, lo * 1.5))
    pl = [r['w']['power'] for r in feas]
    ax.set_xlim(min(pl) - 1, max(r['w']['power'] for r in f3) + 3)
    ax.set_xlabel('power from +-18 V, worst corner [mW]')
    ax.set_ylabel('input noise, worst corner\n[uV rms, 20 Hz..20 kHz]')
    ax.legend(frameon=False, fontsize=8, loc='upper right')
    ax.set_title(f'Dakota MOGA on the spot fleet: {len(rows)} designs x 3 corners, {len(feas)} meet every limit.'
                 f'\nStars: rounded to standard parts and re-checked (table in README)', loc='left', fontsize=10)
    fig.tight_layout(); fig.savefig(os.path.join(DOCS, 'frontier.png'), dpi=130); plt.close(fig)

    # ---- 2. limits map
    fig, axs = plt.subplots(1, 3, figsize=(15.5, 5.6))
    ax = axs[0]
    for k, lab, col in REASONS:
        sub = [r for r in rows if r['why'] == k and r['w']['noise'] and r['w']['noise'] < 3 and
               math.isfinite(r['id_ch_uA']) and r['id_ch_uA'] > 0]
        if sub:
            ax.scatter([r['id_ch_uA'] for r in sub], [r['w']['noise'] for r in sub], s=10, color=col,
                       label=lab, alpha=0.8, edgecolors='none')
    ax.set_xscale('log'); ax.set_xlabel('JFET current per channel, typical [uA]')
    ax.set_ylabel('input noise, worst corner [uV rms]')
    ax.set_title('Noise vs JFET current, coloured by the limit that fails', loc='left', fontsize=9.5)
    ax.legend(frameon=False, fontsize=7.5, loc='upper center', bbox_to_anchor=(0.5, -0.16), ncol=2)
    ax = axs[1]
    ok = [r for r in rows if math.isfinite(r['id_ch_uA']) and r['id_ch_uA'] > 0 and r['idiode_pA'] > 0]
    for n, mk in ((1, 'o'), (2, '^')):
        sub = [r for r in ok if r['n'] == n]
        ax.scatter([r['id_ch_uA'] for r in sub], [r['idiode_pA'] for r in sub], s=10, marker=mk,
                   c=[RCOL[r['why']] for r in sub], edgecolors='none', alpha=0.8)
        ax.scatter([], [], s=14, marker=mk, color='#777777', label=f'{n} JFET channel{"s" if n == 2 else ""}')
    ax.set_xscale('log'); ax.set_yscale('log')
    ax.axvline(0.6 * 385, color=INK, lw=0.8, ls='--')
    ax.text(0.6 * 385 * 1.03, 3e4, '0.6 x IDSS\n(typical part)', fontsize=7.5, color=INK, va='top')
    ax.set_xlabel('JFET current per channel, typical [uA]')
    ax.set_ylabel("current in the JFET's source-gate diode [pA]")
    ax.set_title('Pulling the current down forward-biases the gate diode', loc='left', fontsize=9.5)
    ax.legend(frameon=False, fontsize=7.5, loc='upper center', bbox_to_anchor=(0.5, -0.16), ncol=2)
    ax = axs[2]
    sub = [r for r in rows if r['w']['swing'] and r['w']['swing'] > 0 and r['why'] in ('ok', 'swing', 'thd')]
    ax.scatter([r['rload'] for r in sub], [r['w']['swing'] / 1e3 for r in sub], s=10,
               c=[RCOL[r['why']] for r in sub], edgecolors='none', alpha=0.8)
    rl = np.logspace(1, 5, 200)
    ax.plot(rl, np.minimum(VOUT_MAX, IOUT_MAX * rl) / 10 / math.sqrt(2), color=INK, lw=1,
            label='op amp limit, gain 10: min(17.75 V, 45 mA x R) / 10')
    ax.set_xscale('log'); ax.set_xlim(10, 1e5)
    ax.set_xlabel('load on the op amp output [ohm]\n(RF + RS1||RB, in parallel with RDC)')
    ax.set_ylabel('clean input swing, worst corner [V rms]')
    ax.set_title('Feedback resistor scale sets the swing ceiling', loc='left', fontsize=9.5)
    ax.legend(frameon=False, fontsize=7.5, loc='upper center', bbox_to_anchor=(0.5, -0.22))
    fig.suptitle('Where the limits fall, from all 899 Dakota designs (colour = the limit a design fails; green = meets '
                 'every limit)', x=0.01, ha='left', fontsize=11)
    fig.tight_layout(); fig.savefig(os.path.join(DOCS, 'limits_map.png'), dpi=130); plt.close(fig)


# ------------------------------------------------------------------ Monte Carlo
MC_TEMPLATE = os.path.join(ROOT, 'dakota', 'v3_mc', 'v3_mc.in.template')


def write_mc(points):
    s = open(MC_TEMPLATE).read()
    for k, p in points.items():
        d = p['design']
        name = f'v3_mc_{k}'
        folder = os.path.join(ROOT, 'dakota', name)
        os.makedirs(folder, exist_ok=True)
        t = s.replace('POINT', k)
        for key, val in (('N_JFET', d['n_jfet']), ('RB_V', d['rb']), ('RG_V', d['rg']), ('RD_V', d['rd']),
                         ('RS1_V', d['rs1']), ('CC_V', d['cc']), ('RDC_V', d['rdc']), ('GAIN_V', d['gain'])):
            t = t.replace(key, f'{val:.6g}')
        t = t.replace("tabular_data_file = 'v3_mc.dat'", f"tabular_data_file = '{name}.dat'")
        open(os.path.join(folder, name + '.in'), 'w').write(t)


def mc_ok(r):
    return (r['thd_nom_pct'] <= 0.01 and r['thd_max_pct'] <= 0.1 and r['vds_margin'] >= 0.5 and r['peak_db'] <= 1
            and r['flat_db'] >= -1 and 19 <= r['gain_db'] <= 21 and r['thd_swing_pct'] <= 0.1)


def report():
    points = json.load(open(os.path.join(DOCS, 'frontier_points.json')))
    out = {}
    keys = [('noise_in_uVrms', 'input noise [uV rms]'), ('power_mW', 'power [mW]'),
            ('swing_in_mVrms', 'clean input swing [mV rms]'), ('thd_max_pct', 'THD at 300 mV [%]'),
            ('vds_margin', 'JFET VDS - VDSsat [V]'), ('gain_db', 'gain at 1 kHz [dB]')]
    fig, axs = plt.subplots(len(points), len(keys), figsize=(13, 1.9 * len(points) + 0.6), squeeze=False)
    for i, k in enumerate(sorted(points)):
        path = os.path.join(ROOT, 'dakota', f'v3_mc_{k}', 'run_spotsim', f'v3_mc_{k}.dat')
        if not os.path.exists(path):
            continue
        mc = [r for r in v1.read_dat(path) if r['noise_in_uVrms'] < 90]
        bad = len(v1.read_dat(path)) - len(mc)
        fail = sum(1 for r in mc if not mc_ok(r)) + bad
        out[k] = {'samples': len(mc) + bad, 'fail': fail, 'sim_failed': bad, 'stats': {}}
        for j, (key, lab) in enumerate(keys):
            ax = axs[i][j]
            xs = [r[key] for r in mc]
            ax.hist(xs, bins=20, color=v1.BLUE)
            lim = {'thd_max_pct': 0.1, 'vds_margin': 0.5}.get(key)
            if lim is not None:
                ax.axvline(lim, color=v1.ORANGE, lw=1.4)
            if i == len(points) - 1:
                ax.set_xlabel(lab, fontsize=8.5)
            if j == 0:
                ax.set_ylabel(f"{k}: {fail}/{len(mc) + bad} fail", fontsize=9)
            ax.tick_params(labelsize=7.5)
            out[k]['stats'][key] = {'min': min(xs), 'median': v1.pct(xs, 0.5), 'max': max(xs)}
    fig.suptitle('Monte Carlo of the frontier points: JFET IDSS / pinch-off spread, channel mismatch, piezo C, '
                 '0..70 C (orange lines: limits)', x=0.01, ha='left', fontsize=10.5)
    fig.tight_layout(); fig.savefig(os.path.join(DOCS, 'mc_frontier.png'), dpi=120); plt.close(fig)
    v1.OUT = DOCS
    out['spot_pareto'] = v1.spot(PARETO, 'v3 Pareto study', 'spot_timeline_pareto.png')
    json.dump(out, open(os.path.join(DOCS, 'summary.json'), 'w'), indent=1, default=float)
    print(json.dumps(out, indent=1, default=float))


if __name__ == '__main__':
    {'frontier': frontier, 'report': report}[sys.argv[1]]()
