#!/usr/bin/env python3
"""v2 results: pick a design from Dakota's Pareto study, round it to
standard parts, check it at every corner, then plot everything.

    python3 v2/analyze_v2.py pick     after  v2_pareto   (writes v2/docs/chosen_design.json
                                                        and fills dakota/v2_mc_verify/v2_mc_verify.in)
    python3 v2/analyze_v2.py report   after  v2_mc_verify (plots + v2/docs/summary.json)
"""
import json, math, os, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'dakota'))
sys.path.insert(0, os.path.join(ROOT, 'v2', 'sim'))
import analyze as v1  # noqa: E402  (read_dat, spot timeline, plot style)
import run_sim2  # noqa: E402

DOCS = os.path.join(ROOT, 'v2', 'docs')
PARETO = os.path.join(ROOT, 'dakota', 'v2_pareto', 'run_spotsim')
MCRUN = os.path.join(ROOT, 'dakota', 'v2_mc_verify', 'run_spotsim')
CORNERS = json.load(open(os.path.join(ROOT, 'dakota', 'corners_v2.json')))['corners']
LIMITS = {'thd_nom_pct': ('<=', 0.01), 'thd_max_pct': ('<=', 0.1), 'vds_margin': ('>=', 0.5),
          'peak_db': ('<=', 1.0), 'flat_db': ('>=', -1.0)}
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1,
       5.6, 6.2, 6.8, 7.5, 8.2, 9.1]
E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
RAILS = [5, 6, 8, 9, 10, 12, 15]


def nearest(x, series):
    d = 10 ** math.floor(math.log10(x))
    cands = [s * d for s in series] + [series[0] * d * 10]
    return min(cands, key=lambda c: abs(math.log(c / x)))


def eng(x, unit=''):
    for s, f in (('M', 1e6), ('k', 1e3), ('', 1), ('m', 1e-3), ('u', 1e-6), ('n', 1e-9), ('p', 1e-12)):
        if abs(x) >= f * 0.999:
            v = x / f
            return (f'{v:.3g}' + s + unit)
    return f'{x:g}{unit}'


def feasible(r):
    return (r['thd_nom_pct_max'] <= 0.01 and r['thd_max_pct_max'] <= 0.1 and r['vds_margin_min'] >= 0.5
            and r['peak_db_max'] <= 1.0 and r['flat_db_min'] >= -1.0 and r['gain_db_min'] >= 19
            and r['gain_db_max'] <= 21)


def pareto(rows):
    out = []
    for r in rows:
        if not any(o['noise_in_uVrms_max'] <= r['noise_in_uVrms_max'] and o['power_mW_max'] <= r['power_mW_max']
                   and (o['noise_in_uVrms_max'] < r['noise_in_uVrms_max'] or o['power_mW_max'] < r['power_mW_max'])
                   for o in rows):
            out.append(r)
    return sorted(out, key=lambda r: r['power_mW_max'])


def at_corners(design):
    res = {}
    for c in CORNERS:
        p = dict(design); p.update(c['process'])
        res[c['name']] = run_sim2.run(p, temp_c=c['temp'])
    return res


def worst(res):
    w = {'noise_in_uVrms': max(m['noise_in_uVrms'] for m in res.values()),
         'noise_in_A_uVrms': max(m['noise_in_A_uVrms'] for m in res.values()),
         'power_mW': max(m['power_mW'] for m in res.values()),
         'thd_nom_pct': max(m['thd_nom_pct'] for m in res.values()),
         'thd_max_pct': max(m['thd_max_pct'] for m in res.values()),
         'vds_margin': min(m['vds_margin'] for m in res.values()),
         'peak_db': max(m['peak_db'] for m in res.values()),
         'flat_db': min(m['flat_db'] for m in res.values()),
         'gain_db_min': min(m['gain_db'] for m in res.values()),
         'gain_db_max': max(m['gain_db'] for m in res.values())}
    w['ok'] = all(m['ok'] for m in res.values())
    return w


def passes(w):
    return (w['ok'] and w['thd_nom_pct'] <= 0.01 and w['thd_max_pct'] <= 0.1 and w['vds_margin'] >= 0.5
            and w['peak_db'] <= 1 and w['flat_db'] >= -1 and 19 <= w['gain_db_min'] and w['gain_db_max'] <= 21)


def pick():
    rows = v1.read_dat(os.path.join(PARETO, 'v2_pareto.dat'))
    feas = [r for r in rows if feasible(r)]
    front = pareto(feas)
    best = min(r['noise_in_uVrms_max'] for r in feas)
    # the cheapest design within 2 % (0.17 dB) of the lowest noise found
    cands = sorted([r for r in feas if r['noise_in_uVrms_max'] <= 1.02 * best], key=lambda r: r['power_mW_max'])
    chosen = None
    for r in cands:
        rs1 = nearest(r['rs1'], E24)
        rf = nearest(9 * rs1, E24)
        d = {'topo': 2, 'opamp': 1, 'n_jfet': int(r['n_jfet']),
             'vs': min(x for x in RAILS if x >= r['vs'] - 0.25) if r['vs'] <= 15.25 else 15,
             'rd': nearest(r['rd_k'] * 1e3, E24), 'rs1': rs1, 'gain': 1 + rf / rs1,
             'cc': nearest(r['cc_p'] * 1e-12, E12), 'rdc': nearest(r['rdc_k'] * 1e3, E12)}
        res = at_corners(d)
        w = worst(res)
        print(f"eval {int(r['eval_id'])}: dakota noise {r['noise_in_uVrms_max']:.3f} uV, {r['power_mW_max']:.0f} mW"
              f" -> rounded {d} -> noise {w['noise_in_uVrms']:.3f} uV, {w['power_mW']:.0f} mW, pass={passes(w)}")
        if passes(w):
            chosen = {'dakota_eval': int(r['eval_id']), 'dakota_point': r, 'design': d, 'rf': rf,
                      'corners': res, 'worst': w}
            break
    # hand-picked starting point (from the topology study) at the same corners, for comparison
    start = {'topo': 2, 'opamp': 1, 'n_jfet': 2, 'vs': 12, 'rd': 4.7e3, 'rs1': 20, 'gain': 10,
             'cc': 22e-12, 'rdc': 1e6}
    ws = worst(at_corners(start))
    d = chosen['design']
    chosen['schematic'] = {'vs': f"{d['vs']:g}", 'rd': eng(d['rd']), 'rs1': eng(d['rs1']), 'rf': eng(chosen['rf']),
                           'cc': eng(d['cc']), 'rdc': eng(d['rdc']), 'cd': '100u', 'n': str(d['n_jfet']),
                           'title_note': f"Dakota's pick, rounded to standard parts (eval {chosen['dakota_eval']})"}
    summary = {'evaluations': len(rows), 'feasible': len(feas), 'pareto_front': front,
               'lowest_noise_found': best, 'chosen': chosen, 'start_point': {'design': start, 'worst': ws}}
    os.makedirs(DOCS, exist_ok=True)
    json.dump(chosen, open(os.path.join(DOCS, 'chosen_design.json'), 'w'), indent=1, default=float)
    json.dump(summary, open(os.path.join(DOCS, 'pareto_summary.json'), 'w'), indent=1, default=float)
    # fill the Monte Carlo study with the pick
    p = os.path.join(ROOT, 'dakota', 'v2_mc_verify', 'v2_mc_verify.in')
    s = open(p + '.template').read()
    for k, v in (('N_JFET', d['n_jfet']), ('RDC_K', d['rdc'] / 1e3), ('RD_K', d['rd'] / 1e3),
                 ('RS1', d['rs1']), ('CC_P', d['cc'] / 1e-12), ('GAIN', d['gain']), ('VS', d['vs'])):
        s = s.replace(k, f'{v:.6g}', 1) if k != 'VS' else s.replace(' VS ', f' {v:.6g} ', 1)
    open(p, 'w').write(s)
    print(json.dumps({'chosen': chosen['design'], 'worst': chosen['worst'], 'start_worst': ws}, indent=1,
                     default=float))


def report():
    os.makedirs(DOCS, exist_ok=True)
    v1.OUT = DOCS
    B, O, G = v1.BLUE, v1.ORANGE, v1.GREY
    out = {}
    # ---- 1. topology comparison bar chart
    tc = json.load(open(os.path.join(DOCS, 'topology_compare.json')))
    fig, ax = plt.subplots(figsize=(8.5, 3.2))
    names = ['T0 differential pair\n+ INA (v1 shape)', 'T1 single-ended,\n2 JFETs, no feedback',
             'T2 single-ended,\n1 JFET, feedback', 'T2 single-ended,\n2 JFETs, feedback',
             'T2, 2 JFETs,\nAD797 (noise only)']
    vals = [c['noise_in_uVrms'] for c in tc]
    cols = [G, O, G, B, G]
    ax.bar(range(len(vals)), vals, color=cols, width=0.6)
    for i, c in enumerate(tc):
        thd = c['thd_nom_pct']
        lab = f"{c['noise_in_uVrms']:.2f} uV\n{c['vs_T0_dB']:+.1f} dB"
        lab += '' if thd is None else f"\nTHD {thd:.2g} %"
        ax.text(i, vals[i] + 0.02, lab, ha='center', va='bottom', fontsize=8, color=v1.INK)
    ax.set_xticks(range(len(vals))); ax.set_xticklabels(names, fontsize=8)
    ax.set_ylabel('input noise, uV rms\n20 Hz..20 kHz'); ax.set_ylim(0, max(vals) * 1.45)
    ax.set_title('Same JFET model, op amp, supply (+-12 V) and RD: single-ended with both channels in parallel '
                 'is 6.3 dB quieter', loc='left', fontsize=10)
    fig.tight_layout(); fig.savefig(os.path.join(DOCS, 'topology_noise.png')); plt.close(fig)
    # ---- 2. Pareto front
    rows = v1.read_dat(os.path.join(PARETO, 'v2_pareto.dat'))
    ps = json.load(open(os.path.join(DOCS, 'pareto_summary.json')))
    ch = ps['chosen']
    fig, ax = plt.subplots(figsize=(8, 4.2))
    inf = [r for r in rows if not feasible(r) and r['noise_in_uVrms_max'] < 50]
    fe = [r for r in rows if feasible(r)]
    ax.scatter([r['power_mW_max'] for r in inf], [r['noise_in_uVrms_max'] for r in inf], s=9, color='#dddddd',
               label='fails a limit (THD, headroom, peaking...)')
    for n, col in ((1, O), (2, B)):
        sub = [r for r in fe if int(r['n_jfet']) == n]
        ax.scatter([r['power_mW_max'] for r in sub], [r['noise_in_uVrms_max'] for r in sub], s=14, color=col,
                   label=f'meets every limit, {n} JFET channel{"s" if n == 2 else ""}', alpha=0.8)
    fr = ps['pareto_front']
    ax.plot([r['power_mW_max'] for r in fr], [r['noise_in_uVrms_max'] for r in fr], color=v1.INK, lw=1,
            label='best trade-off (Pareto front)')
    w = ch['worst']
    ax.plot(w['power_mW'], w['noise_in_uVrms'], marker='*', ms=15, color=v1.INK, ls='none',
            label='picked, rounded to standard parts')
    ax.set_xlabel('power, worst corner [mW]'); ax.set_ylabel('input noise, worst corner\n[uV rms, 20 Hz..20 kHz]')
    lo = min(r['noise_in_uVrms_max'] for r in fe)
    ax.set_ylim(lo * 0.9, lo * 2.2)
    ax.legend(frameon=False, fontsize=8, loc='upper right')
    ax.set_title(f"Dakota MOGA on the spot fleet: {len(rows)} designs x 3 corners, {len(fe)} meet every limit",
                 loc='left', fontsize=10.5)
    fig.tight_layout(); fig.savefig(os.path.join(DOCS, 'pareto.png')); plt.close(fig)
    out['pareto'] = {'evaluations': len(rows), 'feasible': len(fe)}
    # ---- 3. noise spectrum, chosen vs v1-shape
    def spectrum(d):
        import tempfile, shutil
        wdir = tempfile.mkdtemp()
        run_sim2.run(dict(d, thd=0), keep_dir=wdir)
        a = np.loadtxt(os.path.join(wdir, 'noise.txt'), skiprows=1)
        shutil.rmtree(wdir)
        return a[:, 0], a[:, 1]
    fig, ax = plt.subplots(figsize=(8, 3.6))
    f0, e0 = spectrum({'topo': 0, 'opamp': 1, 'vs': 12, 'rd': 4.7e3})
    f2, e2 = spectrum(ch['design'])
    ax.loglog(f0, e0 * 1e9, color=G, label='T0 differential pair + INA (v1 shape), OPA1611')
    ax.loglog(f2, e2 * 1e9, color=B, label='picked T2 design')
    ax.set_xlabel('frequency [Hz]'); ax.set_ylabel('input noise [nV/rtHz]')
    ax.set_title('Input-referred noise density, typical corner (JFET 1/f noise dominates below ~2 kHz)',
                 loc='left', fontsize=10)
    ax.legend(frameon=False, fontsize=8); ax.grid(True, which='both', color='#efefef')
    fig.tight_layout(); fig.savefig(os.path.join(DOCS, 'noise_spectrum.png')); plt.close(fig)
    # ---- 4. Monte Carlo
    mc = v1.read_dat(os.path.join(MCRUN, 'v2_mc_verify.dat'))
    keys = [('noise_in_uVrms', 'input noise [uV rms]', None), ('thd_nom_pct', 'THD at 50 mV rms [%]', 0.01),
            ('thd_max_pct', 'THD at 300 mV rms [%]', 0.1), ('vds_margin', 'JFET VDS - VDSsat [V]', 0.5),
            ('power_mW', 'power [mW]', None), ('gain_db', 'gain at 1 kHz [dB]', None)]
    fig, axs = plt.subplots(2, 3, figsize=(10, 5))
    stats = {}
    for ax, (k, lab, lim) in zip(axs.flat, keys):
        xs = [r[k] for r in mc]
        ax.hist(xs, bins=25, color=B)
        if lim is not None:
            ax.axvline(lim, color=O, lw=1.5)
        ax.set_xlabel(lab, fontsize=9)
        stats[k] = {'min': min(xs), 'median': v1.pct(xs, 0.5), 'p99': v1.pct(xs, 0.99), 'max': max(xs)}
    fail = sum(1 for r in mc if not (r['thd_nom_pct'] <= 0.01 and r['thd_max_pct'] <= 0.1 and r['vds_margin'] >= 0.5
                                     and r['peak_db'] <= 1 and r['flat_db'] >= -1 and 19 <= r['gain_db'] <= 21))
    fig.suptitle(f'Monte Carlo of the picked design: {len(mc)} samples of JFET spread, mismatch, piezo C '
                 f'and 0..70 C; {fail} fail a limit (orange lines)', x=0.01, ha='left', fontsize=10.5)
    fig.tight_layout(); fig.savefig(os.path.join(DOCS, 'mc_histograms.png')); plt.close(fig)
    out['mc'] = {'samples': len(mc), 'fail': fail, 'stats': stats}
    # ---- 5. spot timelines
    out['spot_pareto_part2'] = v1.spot(PARETO, 'v2 Pareto study (resumed run)', 'spot_timeline_pareto.png')
    out['spot_mc'] = v1.spot(MCRUN, 'v2 Monte Carlo', 'spot_timeline_mc.png')
    for tag, run in (('pareto', PARETO), ('mc', MCRUN)):
        wt = os.path.join(run, 'wall.txt')
        if os.path.exists(wt):
            out[f'wall_s_{tag}'] = float(open(wt).read().split()[1])
    json.dump(out, open(os.path.join(DOCS, 'summary.json'), 'w'), indent=1, default=float)
    print(json.dumps(out, indent=1, default=float))


if __name__ == '__main__':
    {'pick': pick, 'report': report}[sys.argv[1]]()
