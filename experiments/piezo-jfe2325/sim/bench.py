#!/usr/bin/env python3
"""Nominal check of one topology: bias, frequency response, noise, hum.

    python3 sim/bench.py t3                 # defaults from the .subckt line
    python3 sim/bench.py t3 rd=20k rs=1k    # override parameters

The piezo is floating: its EMF (VPZ, the input every number is referred
to) in series with CP sits between the PZP and PZN pins. Hum is 1 V at
60 Hz through 1 pF into each piezo terminal (SPEC.md).
"""
import glob, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
MODELS = os.path.join(EXP, 'models')
TOPO = os.path.join(EXP, 'topologies')


def topology(name):
    path, = glob.glob(os.path.join(TOPO, name + '_*.cir'))
    text = open(path).read()
    jfets = re.search(r'^\* jfets: (.*)$', text, re.M).group(1).split()
    opamps = int(re.search(r'^\* opamps: (\d+)', text, re.M).group(1))
    return path, [j.split(':') for j in jfets], opamps


def netlist(name, params, cp='1n', load_c='100p'):
    path, jfets, _ = topology(name)
    over = ' '.join(f'{k}={v}' for k, v in params.items())
    probes = sorted({n for j in jfets for n in j})
    vprint = ' '.join(f'v(x1.{n})' if n not in ('PZP', 'PZN') else f'v({n})' for n in probes)
    return f'''* bench {name}
.include {MODELS}/jfe2325_ng.lib
.include {MODELS}/opa1692_ti_ngspice.lib
.include {path}
VP   VP  0  18
VN   VN  0  -18
VPZ  PZI PZN DC 0 AC 1
CP   PZI PZP {cp}
VHUM HUM 0  DC 0 AC 0
CH1  HUM PZP 1p
CH2  HUM PZN 1p
X1   PZP PZN OUT VP VN {name} {over}
RL   OUT 0  10k
CL   OUT 0  {load_c}
.control
set noaskquit
op
echo "OP_IVP=$&i(VP)"
echo "OP_IVN=$&i(VN)"
echo "OP_OUT=$&v(OUT)"
print {vprint} > {{OPFILE}}
ac dec 40 1 10meg
meas ac g60 find vdb(OUT) at=60
meas ac g1k find vdb(OUT) at=1k
meas ac g20k find vdb(OUT) at=20k
meas ac gmax max vdb(OUT) from=10 to=10meg
meas ac ph1k find vp(OUT) at=1k
echo "AC_G60=$&g60"
echo "AC_G1K=$&g1k"
echo "AC_G20K=$&g20k"
echo "AC_GMAX=$&gmax"
echo "AC_PH1K=$&ph1k"
noise v(OUT) VPZ dec 20 20 20k 1
setplot noise2
echo "NOISE_IN=$&inoise_total"
setplot ac1
alter VPZ ac=0
alter VHUM ac=1
ac lin 3 59 61
meas ac hum find vm(OUT) at=60
echo "HUM_OUT=$&hum"
quit
.endc
.end
'''


def run(name, params=None, **kw):
    params = params or {}
    _, jfets, opamps = topology(name)
    with tempfile.TemporaryDirectory() as d:
        opfile = os.path.join(d, 'op.txt')
        open(os.path.join(d, '.spiceinit'), 'w').write('set ngbehavior=ps\n')
        cir = os.path.join(d, 'bench.cir')
        open(cir, 'w').write(netlist(name, params, **kw).replace('{OPFILE}', opfile))
        p = subprocess.run(['ngspice', '-b', cir], cwd=d, capture_output=True, text=True, timeout=600)
        out = p.stdout + p.stderr
        vals = {k: float(v) for k, v in re.findall(r'^(\w+)=([-+0-9.eE]+)\s*$', out, re.M)}
        node = {}
        if os.path.exists(opfile):
            for k, v in re.findall(r'^(\S+)\s*=\s*([-+0-9.eE]+)', open(opfile).read(), re.M):
                node[re.sub(r'^v\((?:x1\.)?(.*)\)$', r'\1', k).upper()] = float(v)
    if os.environ.get("BENCH_DEBUG"): print(out)
    if "AC_G1K" not in vals:
        raise RuntimeError(f'{name}: ngspice failed\n' + out[-3000:])
    r = {'gain_1k_db': vals['AC_G1K'],
         'rel_60_db': vals['AC_G60'] - vals['AC_G1K'],
         'rel_20k_db': vals['AC_G20K'] - vals['AC_G1K'],
         'peaking_db': vals['AC_GMAX'] - vals['AC_G1K'],
         'phase_1k_deg': vals['AC_PH1K'] * 180 / 3.141592653589793,
         'noise_in_uv': vals['NOISE_IN'] * 1e6,
         'hum_in_uv': vals['HUM_OUT'] / 10 ** (vals['AC_G1K'] / 20) * 1e6,
         'power_mw': 18 * (abs(vals['OP_IVP']) + abs(vals['OP_IVN'])) * 1e3,
         'out_dc_v': vals['OP_OUT'], 'opamps': opamps}
    for i, (g, s, d) in enumerate(jfets, 1):
        vg, vs, vd = (node.get(n.upper(), 0.0) for n in (g, s, d))
        r[f'j{i}_vgs'], r[f'j{i}_vds'], r[f'j{i}_vdg'] = vg - vs, vd - vs, vd - vg
    return r


if __name__ == '__main__':
    name = sys.argv[1]
    params = dict(a.split('=', 1) for a in sys.argv[2:])
    for k, v in run(name, params).items():
        print(f'{k:14s} {v:10.4g}' if isinstance(v, float) else f'{k:14s} {v}')
