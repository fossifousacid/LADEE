"""Known-good check for a new compute host (used to prove each Fly Sprite).

Runs topology 1 and topology 10 at their default values at 25 C and prints
the scored metrics as JSON. Compare with scripts/known_good_ref.json, which
was made on the original machine (ngspice 42, Ubuntu 42+ds-3build1):
    python3 scripts/known_good.py --compare scripts/known_good_ref.json
Exit status 1 if any metric differs by more than 1e-3 relative.
"""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'sims'))
import circuit, sim

KEYS = ['ok', 'fails', 'vds_sat', 'power_mw', 'gain_db', 'peak_db', 'pm', 'gm',
        'noise_uv', 'overshoot_pct', 'thd_pct', 'swing_v', 'startup_s',
        'recovery_s', 'hum_in_v', 'out_dc']


def run():
    out = {}
    for t in (1, 10):
        r = sim.run(dict(circuit.DEFAULTS[t]), 25)
        out[f't{t}'] = {k: r.get(k) for k in KEYS if k in r}
    return out


def close(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) \
            and not isinstance(a, bool):
        return abs(a - b) <= 1e-3 * max(abs(a), abs(b), 1e-9)
    return a == b


if __name__ == '__main__':
    got = run()
    print(json.dumps(got, indent=1, default=str))
    if len(sys.argv) > 2 and sys.argv[1] == '--compare':
        ref = json.load(open(sys.argv[2]))
        bad = [(t, k, ref[t][k], got[t].get(k)) for t in ref for k in ref[t]
               if not close(ref[t][k], got[t].get(k))]
        for b in bad:
            print('DIFF', *b)
        print('KNOWN-GOOD', 'FAIL' if bad else 'PASS')
        sys.exit(1 if bad else 0)
