#!/usr/bin/env python3
"""Run every topology at its default parameters and print one table."""
import glob, os, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
import bench

names = sorted(os.path.basename(p).split('_')[0] for p in glob.glob(os.path.join(bench.TOPO, 't*_*.cir')))
cols = [('gain_1k_db', 'G1k dB', '.2f'), ('rel_60_db', '60Hz', '.2f'), ('rel_20k_db', '20kHz', '.2f'),
        ('peaking_db', 'peak', '.2f'), ('noise_in_uv', 'noise uV', '.3f'), ('hum_in_uv', 'hum uV', '.3g'),
        ('power_mw', 'P mW', '.1f'), ('out_dc_v', 'Vout DC', '.3f')]


def one(n):
    try:
        return n, bench.run(n)
    except Exception as e:
        return n, str(e)


with ThreadPoolExecutor(6) as ex:
    res = dict(ex.map(one, names))
print('topo ' + ' '.join(f'{h:>9s}' for _, h, _ in cols) + '   JFET VGS/VDS/VDG')
for n in names:
    r = res[n]
    if isinstance(r, str):
        print(n, 'FAILED', r[:300]); continue
    j = '  '.join(f"{r[f'j{i}_vgs']:.2f}/{r[f'j{i}_vds']:.1f}/{r[f'j{i}_vdg']:.1f}" for i in (1, 2))
    print(f'{n:4s} ' + ' '.join(f'{r[k]:9{f}}' for k, _, f in cols) + '   ' + j)
