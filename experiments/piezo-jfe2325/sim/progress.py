#!/usr/bin/env python3
"""Progress of a study:  progress.py runs/se_1

How far candidates get through measure.py's stages (per block of evaluations),
how many meet every constraint, and the best feasible ones per objective.
"""
import collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from measure import CONSTRAINTS, OBJECTIVES


def violations(res):
    bad = []
    for name, lo, hi in CONSTRAINTS:
        x = res[name]
        if (lo is not None and x < lo) or (hi is not None and x > hi):
            bad.append(name)
    return bad


def main():
    run = sys.argv[1]
    rows = [json.loads(l) for l in open(os.path.join(run, 'evals.jsonl'))]
    print(f'{len(rows)} evaluations')
    block = max(200, len(rows) // 8)
    for i in range(0, len(rows), block):
        part = rows[i:i + block]
        st = collections.Counter(r['res'].get('stage', 0) for r in part)
        secs = sum(r['res'].get('seconds', 0) for r in part) / len(part)
        print(f'  evals {i + 1:5d}-{i + len(part):5d}  stages ' +
              ' '.join(f'{k}:{st.get(k, 0):3d}' for k in range(7)) + f'   {secs:4.1f} s mean')
    feas = [r for r in rows if not violations(r['res'])]
    print(f'feasible: {len(feas)}')
    miss = collections.Counter(v for r in rows if r['res'].get('stage', 0) >= 5 for v in violations(r['res']))
    if miss:
        print('constraints missed by candidates that reached THD: ' +
              ', '.join(f'{k} {n}' for k, n in miss.most_common()))
    for obj in OBJECTIVES:
        if feas:
            b = min(feas, key=lambda r: r['res'][obj])
            x = b['res']
            print(f'  best {obj:12s} eval {b["eval"]}: noise {x["noise_uv"]:.3f} uV  power {x["power_mw"]:.1f} mW  '
                  f'swing {-x["neg_swing_v"]:.2f} V  hum {x["hum_uv"]:.3g} uV  parts {x["parts"]}')


if __name__ == '__main__':
    main()
