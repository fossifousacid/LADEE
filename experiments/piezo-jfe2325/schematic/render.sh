#!/usr/bin/env bash
# Re-netlist and re-render the schematic (needs xschem, xvfb, rsvg-convert).
set -euo pipefail
cd "$(dirname "$0")"
xvfb-run -a xschem -q -x -n -s --rcfile xschemrc -o netlist piezo_frontend.sch >/dev/null
xvfb-run -a xschem -q --rcfile xschemrc --svg --plotfile "$PWD/piezo_frontend.raw.svg" piezo_frontend.sch >/dev/null
# print-friendly colours: black parts, dark-blue wires, grey parameter names, no pin boxes
python3 - <<'PY'
import re
s=open('piezo_frontend.raw.svg').read()
s=re.sub(r'\.l1\{\s*fill: #[0-9a-f]+;\s*stroke: #[0-9a-f]+;', '.l1{ fill: #1a3d8f; stroke: #1a3d8f;', s)
s=re.sub(r'\.l3\{\s*fill: #[0-9a-f]+; fill-opacity: 0.5;\s*stroke: #[0-9a-f]+;', '.l3{ fill: none; stroke: #9a9a9a;', s)
s=re.sub(r'\.l4\{\s*fill: #[0-9a-f]+;\s*stroke: #[0-9a-f]+;', '.l4{ fill: #111111; stroke: #111111;', s)
s=re.sub(r'\.l5\{', '.l5{ display: none;', s, count=1)
s=re.sub(r'\.l8\{\s*fill: #[0-9a-f]+; fill-opacity: 0.5;\s*stroke: #[0-9a-f]+;', '.l8{ fill: #6b6b6b; stroke: #6b6b6b;', s)
s=s.replace('fill="#888800"','fill="#6b6b6b"').replace('fill="#0044ee"','fill="#1a3d8f"')
open('piezo_frontend.svg','w').write(s)
PY
rm -f piezo_frontend.raw.svg
rsvg-convert -w 3000 -b white piezo_frontend.svg -o piezo_frontend.png
rsvg-convert -f pdf -b white piezo_frontend.svg -o piezo_frontend.pdf
