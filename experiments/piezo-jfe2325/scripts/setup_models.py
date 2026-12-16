#!/usr/bin/env python3
"""Put the SPICE models this experiment needs in place, checked byte for byte.

The vendor models (TI, ADI) and the user's JFE2325 file carry their owners'
copyright, so they are not kept in this public repository. This script:

  1. downloads the OPA1611 (TI) and AD797 (ADI) models from the public
     KiCad-Spice-Library mirror at a fixed commit, if they are missing;
  2. checks every model file against models/*/SHA256SUMS;
  3. makes the ngspice versions of the TI op-amp models (one substitution,
     see models/vendor/README.md) and the parameterized JFET model
     circuit/jfe2325_param.lib used by v2, v3 and v4, and checks that each
     comes out byte for byte the same as the file the results were made with.

These can't be downloaded by a script; place them yourself first:
  models/vendor/opa1692_ti.lib   TI's OPA1692 PSpice model (ti.com, OPA1692
                                 product page, "PSpice model", Final 1.2)
  models/user/jfe2325_ng.lib     the JFE2325 model adapted for ngspice
  models/vendor/bc84x/*.lib      Nexperia / Diodes BJT model cards, from the
                                 vendor URLs in models/vendor/bc84x/README.md

    python3 scripts/setup_models.py          # exits 1 if anything is missing or differs
"""
import hashlib, os, re, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIRROR = ('https://raw.githubusercontent.com/kicad-spice-library/KiCad-Spice-Library/'
          '3d7c89f/Models/uncategorized/Bordodynovs%20Electronics%20Lib/sub/')
DOWNLOAD = {'models/vendor/opa1611_ti.lib': MIRROR + 'OPA1611.txt',
            'models/vendor/ad797_adi.sub': MIRROR + 'ad797.sub'}
HAND = {'models/vendor/opa1692_ti.lib': "TI's OPA1692 PSpice model",
        'models/user/jfe2325_ng.lib': 'the JFE2325 ngspice model',
        'models/vendor/bc84x/nxp_bc848b_q.lib': "Nexperia's BC848B-Q model card (see models/vendor/bc84x/README.md)",
        'models/vendor/bc84x/nxp_bc847qas.lib': "Nexperia's BC847QAS model card (see models/vendor/bc84x/README.md)",
        'models/vendor/bc84x/dio_bc847c.lib': "Diodes Inc.'s BC847C model card (see models/vendor/bc84x/README.md)"}
DERIVED = {  # output: (input, how, expected sha256)
    'models/vendor/opa1611_ti_ngspice.lib': ('models/vendor/opa1611_ti.lib', 'opamp',
        '55080f4b2d5bf4b31bcfbd3b8bd0b2f63a40f7c6415ea47a3d495846a403fb05'),
    'models/vendor/opa1692_ti_ngspice.lib': ('models/vendor/opa1692_ti.lib', 'opamp_lf',
        'af8c3f7b01cae6abcf37a78dca8c9bae9ba750841df7cc7296d09275b33ba01b'),
}
PARAM_SHA = '2ccda10de6c07ee83b9929881ca77e5463884a9210b33770d71156df14bcb332'
PARAM_OUT = ['v2/circuit/jfe2325_param.lib', 'v3/circuit/jfe2325_param.lib',
             'v4/circuit/jfe2325_param.lib']
HEADER = '''* =====================================================================
*  JFE2325P: the user's JFE2325 model (models/user/jfe2325_ng.lib) with
*  two numbers turned into parameters so corners and Monte Carlo can
*  move them. Everything else is copied unchanged.
*
*    beta  (user file: 308u)   transconductance parameter
*    vto   (user file: -1.1)   pinch-off voltage
*
*  With the defaults this is the same device as the user's file
*  (checked by v2/sim/check_param_model.py). The user's file sets N=1
*  on the JFET, which ngspice's JFET does not accept and ignores (the
*  default is already 1), so it is left out here.
*  Pins: G S D, same order as the user's .SUBCKT JFE2325.
* =====================================================================
'''


def sha(b):
    return hashlib.sha256(b).hexdigest()


def sums():
    out = {}
    for d in ('models/vendor', 'models/user', 'models/vendor/bc84x'):
        p = os.path.join(ROOT, d, 'SHA256SUMS')
        for line in open(p):
            h, name = line.split()
            name = name if name.startswith('models/') else f'{d}/{name}'
            out[name] = h
    return out


def opamp(text, lf):
    if lf:
        text = text.replace('\r', '')
    return text.replace('( TCE=0', '(TCE=0').replace('T_ABS=-273.15', 'noisy=0')


def jfet_param(user):
    u = user.replace('\r', '')
    m = re.search(r'\.model\s+NJFE2325\s+NJF\s*\((.*?)\)', u, re.I | re.S).group(1).split()
    kv = dict(x.split('=', 1) for x in m)
    assert kv.pop('N', '1') == '1'     # ngspice's JFET has no N; default is 1
    first = ['BETA={beta}'] + [f'{k}={kv[k]}' for k in ('BETATCE',)] + \
            ['VTO={vto}'] + [f'{k}={kv[k]}' for k in ('VTOTC', 'LAMBDA', 'RD', 'RS')]
    rest = [f'{k}={v}' for k, v in kv.items() if k not in ('BETA', 'BETATCE', 'VTO', 'VTOTC', 'LAMBDA', 'RD', 'RS')]
    d = re.search(r'\.model\s+SGJFE2325\s+D\s+(.*)', u).group(1).strip()
    sw = re.search(r'\.MODEL\s+JFE_S1\s+aswitch\((.*?)\)', u).group(1)
    beta, vto = kv['BETA'], kv['VTO']
    return (HEADER +
            f'.SUBCKT JFE2325P G S D beta={beta} vto={vto}\n'
            f'.model NJFE2325P NJF ({" ".join(first)}\n+ {" ".join(rest)})\n'
            f'.model SGJFE2325P D {d}\n'
            'J_J1   D G S   NJFE2325P\nD_D3   S G     SGJFE2325P\n'
            'X_S1   D S D G JFE2325P_GDLEAK\n.ENDS JFE2325P\n\n'
            '.SUBCKT JFE2325P_GDLEAK 1 2 3 4\nA_S1   %vd(1 2) %gd(3 4) JFEP_S1\n'
            f'RS_S1  1 2 1G\n.MODEL JFEP_S1 aswitch({sw})\n.ENDS JFE2325P_GDLEAK\n')


def main():
    ok = True
    want = sums()
    for rel, url in DOWNLOAD.items():
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            print(f'downloading {rel}')
            data = urllib.request.urlopen(url, timeout=60).read()
            open(p, 'wb').write(data)
    for rel, what in HAND.items():
        if not os.path.exists(os.path.join(ROOT, rel)):
            print(f'MISSING  {rel}: place {what} here (see this script\'s header)')
            ok = False
    for rel, h in want.items():
        p = os.path.join(ROOT, rel)
        if os.path.exists(p) and rel not in DERIVED:
            got = sha(open(p, 'rb').read())
            print(('ok       ' if got == h else 'DIFFERS  ') + rel)
            ok &= got == h
    for out, (src, how, h) in DERIVED.items():
        sp = os.path.join(ROOT, src)
        if not os.path.exists(sp):
            continue
        text = opamp(open(sp, newline='').read(), how == 'opamp_lf')
        open(os.path.join(ROOT, out), 'w', newline='').write(text)
        got = sha(text.encode())
        print(('made     ' if got == h else 'DIFFERS  ') + out)
        ok &= got == h
    up = os.path.join(ROOT, 'models/user/jfe2325_ng.lib')
    if os.path.exists(up):
        text = jfet_param(open(up, newline='').read())
        for out in PARAM_OUT:
            os.makedirs(os.path.dirname(os.path.join(ROOT, out)), exist_ok=True)
            open(os.path.join(ROOT, out), 'w').write(text)
        got = sha(text.encode())
        print(('made     ' if got == PARAM_SHA else 'DIFFERS  ') + ', '.join(PARAM_OUT))
        ok &= got == PARAM_SHA
    print('all models in place and identical to the ones the results used' if ok else
          'NOT READY: fix the lines above before running any study')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
