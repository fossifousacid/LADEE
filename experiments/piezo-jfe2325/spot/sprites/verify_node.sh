#!/usr/bin/env bash
# One known design, simulated on this Sprite, against the numbers it gave on
# the development machine (ngspice 42). Prints VERIFY OK or VERIFY MISMATCH.
set -euo pipefail
export PATH=/usr/bin:/bin:$PATH   # the system python3 (with numpy) ahead of any other
cd "$HOME/pz"; W=$(mktemp -d)
cp spot/sprites/verify/p.in "$W/"
( cd "$W" && PZ_SIM=v4 PZ_DISPATCH=local python3 "$HOME/pz/dakota/driver.py" p.in r.out )
python3 - "$W/r.out" spot/sprites/verify/expected.out <<'PY'
import sys
got = {l.split()[1]: float(l.split()[0]) for l in open(sys.argv[1]) if l.strip()}
exp = {l.split()[1]: float(l.split()[0]) for l in open(sys.argv[2]) if l.strip()}
bad = []
for k, e in exp.items():
    g = got.get(k)
    tol = max(abs(e) * 0.02, 1e-3)          # 2 % (THD: 2 % of its value, floor 0.001)
    print(f'{k:24s} expected {e:12.6g}  got {g if g is None else f"{g:12.6g}"}')
    if g is None or abs(g - e) > tol:
        bad.append(k)
print('VERIFY OK' if not bad else 'VERIFY MISMATCH: ' + ' '.join(bad))
PY
