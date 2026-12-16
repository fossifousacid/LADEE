#!/usr/bin/env python3
"""Test the claim "single-ended with both JFE2325 halves in parallel gets
about 6 dB lower input-referred noise than the differential pair".
Same JFET model, same op amp, same supply (+-12 V), same RD (4.7 k), same
piezo (1 nF), same band (20 Hz..20 kHz). Writes v2/docs/topology_compare.json."""
import json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_sim2 as r
ROOT = os.path.dirname(os.path.dirname(HERE))
CASES = [
    ('T0 differential pair + INA (v1 shape), OPA1611', dict(topo=0, opamp=1)),
    ('T1 single-ended, 2 JFETs in parallel, open loop, OPA1611', dict(topo=1, opamp=1, n_jfet=2)),
    ('T2 single-ended, 1 JFET, feedback, OPA1611', dict(topo=2, opamp=1, n_jfet=1)),
    ('T2 single-ended, 2 JFETs in parallel, feedback, OPA1611', dict(topo=2, opamp=1, n_jfet=2)),
    ('T2 single-ended, 2 JFETs in parallel, feedback, AD797', dict(topo=2, opamp=2, n_jfet=2, thd=0)),
]
KEYS = ['gain_db', 'noise_in_uVrms', 'noise_in_A_uVrms', 'en_100_nV', 'en_1k_nV', 'thd_nom_pct',
        'thd_max_pct', 'power_mW', 'vds_margin', 'noise_share_jfet', 'noise_share_rd',
        'noise_share_opamp', 'noise_share_feedback_r']
out = []
for name, d in CASES:
    d = dict(d, vs=12, rd=4.7e3)
    m = r.run(d)
    out.append({'case': name, 'params': d, **{k: m.get(k) for k in KEYS + ['ok']}})
ref = out[0]['noise_in_uVrms']
for o in out:
    o['vs_T0_dB'] = 20 * math.log10(o['noise_in_uVrms'] / ref)
    fmt = lambda x: 'n/a' if x is None else f'{x:.2e}'
    print(f"{o['case']:58s} noise {o['noise_in_uVrms']:.3f} uV ({o['vs_T0_dB']:+.1f} dB)  "
          f"A-wtd {o['noise_in_A_uVrms']:.3f}  en1k {o['en_1k_nV']:.2f} nV  "
          f"THD {fmt(o['thd_nom_pct'])}/{fmt(o['thd_max_pct'])} %  gain {o['gain_db']:.2f} dB  "
          f"{o['power_mW']:.0f} mW  jfet {o['noise_share_jfet']:.0f}% rd {o['noise_share_rd']:.0f}% "
          f"opamp {o['noise_share_opamp']:.0f}%")
os.makedirs(os.path.join(ROOT, 'v2', 'docs'), exist_ok=True)
json.dump(out, open(os.path.join(ROOT, 'v2', 'docs', 'topology_compare.json'), 'w'), indent=1)
