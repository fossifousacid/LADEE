#!/usr/bin/env python3
"""Write the corner sets from SPEC.md's test conditions.

corners_full.json : typical (25 C, IDSS 360 uA, pinch-off 1.0 V, no mismatch)
                    plus every combination of temperature -40/70 C, IDSS
                    220/500 uA, pinch-off 0.8/1.2 V and the sign of each
                    mismatch (IDSS 5 %, pinch-off 30 mV): 33 corners. Used to
                    verify the recommended designs.
corners_opt.json  : the subset the optimizer runs on every evaluation, to keep
                    a search affordable on 4 cores: typical plus the four
                    corners that pair the temperature and current extremes
                    with opposite mismatch signs (ASSUMPTION: that these
                    contain the worst cases; scripts/verify.py checks every
                    recommended design on all 33 and in Monte Carlo).
Typical IDSS and pinch-off are the midpoints of SPEC.md's ranges (ASSUMPTION).
"""
import itertools, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
TYP = {'name': 'typ', 'temp': 25.0, 'process': {'idss': 360e-6, 'vp': 1.0, 'd_idss': 0.0, 'd_vp': 0.0}}


def corner(t, i, v, si, sv):
    return {'name': f't{t:+g}_i{i * 1e6:g}u_vp{v:g}_m{"+" if si > 0 else "-"}{"+" if sv > 0 else "-"}',
            'temp': float(t), 'process': {'idss': i, 'vp': v, 'd_idss': 0.05 * si, 'd_vp': 0.03 * sv}}


full = [TYP] + [corner(*c) for c in itertools.product((-40, 70), (220e-6, 500e-6), (0.8, 1.2), (1, -1), (1, -1))]
opt = [TYP, corner(-40, 220e-6, 0.8, 1, 1), corner(-40, 500e-6, 1.2, -1, -1),
       corner(70, 220e-6, 0.8, -1, 1), corner(70, 500e-6, 1.2, 1, -1)]
json.dump({'corners': full}, open(os.path.join(HERE, 'corners_full.json'), 'w'), indent=1)
json.dump({'corners': opt}, open(os.path.join(HERE, 'corners_opt.json'), 'w'), indent=1)
print(len(full), len(opt))
