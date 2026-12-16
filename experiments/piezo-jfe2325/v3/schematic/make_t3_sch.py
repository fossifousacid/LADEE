#!/usr/bin/env python3
"""Write v3/schematic/t3_lowpower.sch (the drawing is the deliverable;
this script only places it). The black values are one frontier design
from v3/docs/schematic_point.json when it exists (an example, not a pick:
the user chooses from the frontier). Re-render with ./render.sh."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
W, C, T, B = [], [], [], []
NOM = {'rd': '22k', 'rb': '300', 'rg': '10G', 'rs1': '100', 'rf': '675', 'cs': '1.3m', 'cg': '1m',
       'cc': '39p', 'rdc': '680k', 'cd': '100u', 'n': '2', 'title_note': 'hand-picked test point'}
point = os.path.join(HERE, '..', 'docs', 'schematic_point.json')
if os.path.exists(point):
    NOM.update(json.load(open(point))['schematic'])


def w(x1, y1, x2, y2):
    W.append(f'N {x1} {y1} {x2} {y2} {{}}')


def c(sym, x, y, rot=0, flip=0, **a):
    attrs = ' '.join(f'{k}={v}' for k, v in a.items())
    C.append(f'C {{{sym}}} {x} {y} {rot} {flip} {{{attrs}}}')


def t(txt, x, y, s=0.3, layer=None):
    txt = txt.replace('{', '\\{').replace('}', '\\}')
    T.append(f'T {{{txt}}} {x} {y} 0 0 {s} {s} {{{"layer=" + str(layer) if layer else ""}}}')


def box(x1, y1, x2, y2):
    for a, b, cc, d in [(x1, y1, x2, y1), (x2, y1, x2, y2), (x2, y2, x1, y2), (x1, y2, x1, y1)]:
        B.append(f'L 3 {a} {b} {cc} {d} {{dash=6}}')


def lab(x, y, n, flip=0):            # net name written on a wire
    c('lab_wire.sym', x, y, 0, flip, name='w_' + n + str(len(C)), lab=n)


def pin(x, y, n, rot=0, flip=0):     # net label at a wire end
    c('lab_pin.sym', x, y, rot, flip, name='p' + str(len(C)), lab=n)


par = lambda n: '\\{' + n + '\\}'

# ---------- 1. piezo sensor model --------------------------------------
c('vsrc.sym', 100, -60, name='VPZ', value='"DC 0 AC 1"', nom='"piezo EMF"')
c('gnd.sym', 100, -30, lab='0')
w(100, -90, 100, -230); w(100, -230, 140, -230); lab(100, -150, 'PZ')
c('cap_h.sym', 170, -230, name='CPZ', value=par('cpz'), nom='1n')
c('res_h.sym', 170, -320, name='RPZ', value=par('rpz'), nom='10G')
w(140, -230, 140, -320); w(200, -230, 200, -320)
w(200, -230, 270, -230); w(270, -230, 310, -230); lab(235, -230, 'G')

# ---------- 2. input JFETs and their bias ------------------------------
c('res_v.sym', 270, -170, name='RG', value=par('rg'), nom=NOM['rg'])
w(270, -230, 270, -200); c('gnd.sym', 270, -140, lab='0')
c('jfe2325p.sym', 330, -230, name='J1', beta=par('beta1'), vto=par('vto1'))
c('res_v.sym', 350, -330, name='RD', value=par('rd'), nom=NOM['rd'])
pin(350, -360, 'VP', 0, 0)
w(350, -300, 350, -280); w(350, -280, 350, -260); lab(350, -280, 'D')
w(350, -200, 350, -100); lab(350, -150, 'S')
c('res_v.sym', 350, -40, name='RB', value=par('rb'), nom=NOM['rb'])
w(350, -100, 350, -70); c('gnd.sym', 350, -10, lab='0')
# second channel, drawn with net labels so no wires cross
c('jfe2325p.sym', 330, 150, name='J2', beta=par('beta2'), vto=par('vto2'))
w(280, 150, 310, 150); pin(280, 150, 'G', 0, 0)
w(350, 120, 350, 100); w(350, 100, 380, 100); pin(380, 100, 'D', 0, 1)
w(350, 180, 350, 200); w(350, 200, 380, 200); pin(380, 200, 'S', 0, 1)

# ---------- 3. op amp as a transimpedance stage ------------------------
w(350, -280, 420, -280)
c('cap_h.sym', 450, -280, name='CD', value=par('cd'), nom=NOM['cd'])
w(480, -280, 510, -280); w(510, -280, 520, -280); lab(500, -280, 'INN')
c('opamp_inv.sym', 580, -260, name='U1', model='OPAMP_OPA1692', part='"OPA1692 (one half)"')
w(520, -240, 500, -240); w(500, -240, 500, -215); c('gnd.sym', 500, -215, lab='0')
w(510, -280, 510, -370); w(510, -370, 550, -370); w(510, -370, 510, -450); w(510, -450, 550, -450)
c('res_h.sym', 580, -370, name='RDC', value=par('rdc'), nom=NOM['rdc'])
c('cap_h.sym', 580, -450, name='CC', value=par('cc'), nom=NOM['cc'])
w(610, -370, 670, -370); w(610, -450, 670, -450); w(670, -450, 670, -370)
w(670, -370, 670, -260); w(640, -260, 670, -260); w(670, -260, 740, -260)
pin(740, -260, 'OUT', 0, 1)

# ---------- 4. overall feedback, DC-blocked into the sources -------------
w(350, -100, 420, -100)
c('cap_h.sym', 450, -100, name='CS', value=par('cs'), nom=NOM['cs'])
w(480, -100, 540, -100); w(540, -100, 590, -100); lab(510, -100, 'FB')
c('res_v.sym', 540, -40, name='RS1', value=par('rs1'), nom=NOM['rs1'])
w(540, -100, 540, -70); w(540, -10, 540, 10); lab(540, 0, 'FG')
c('cap_v.sym', 540, 40, name='CG', value=par('cg'), nom=NOM['cg']); c('gnd.sym', 540, 70, lab='0')
c('res_h.sym', 620, -100, name='RF', value=par('(gain-1)*rs1*rb/(rs1+rb)'), nom=NOM['rf'])
w(650, -100, 670, -100); w(670, -100, 670, -260)

# ---------- 5. supply decoupling ---------------------------------------
c('cap_v.sym', 900, -300, name='CVP', value='10u'); w(900, -330, 900, -350); w(900, -350, 920, -350); pin(920, -350, 'VP', 0, 1)
c('gnd.sym', 900, -270, lab='0')
c('cap_v.sym', 1000, -300, name='CVN', value='10u'); w(1000, -330, 1000, -350); w(1000, -350, 1020, -350); pin(1020, -350, 'VN', 0, 1)
c('gnd.sym', 1000, -270, lab='0')

# ---------- frames and words -------------------------------------------
box(60, -400, 225, 20); t('1  PIEZO SENSOR', 64, -440); t('model, not a board part', 64, -418, 0.2, 8)
box(240, -400, 395, 20); t('2  INPUT JFETs + BIAS', 244, -440); t('JFE2325, RG and RB set the current', 244, -418, 0.2, 8)
box(250, 30, 430, 250); t('J2: 2nd channel, in parallel', 256, 40, 0.2, 8)
t('with J1 (same G, S, D)', 256, 58, 0.2, 8)
if NOM['n'] == '1':
    t('NOT FITTED in this design (n_jfet = 1)', 256, 225, 0.2)
box(410, -490, 760, -190); t('3  OP AMP HOLDS D AT AC GROUND', 414, -530)
t('drain current -> output voltage', 414, -508, 0.2, 8)
box(410, -150, 760, 90); t('4  FEEDBACK   gain = 1 + RF / (RS1 || RB)', 414, -180, 0.25)
box(860, -400, 1080, -230); t('5  DECOUPLING   +/-18 V', 864, -440, 0.25)
t('PIEZO FRONT END v3  -  battery: TI JFE2325 + OPA1692, +/-18 V, composite feedback',
  60, -660, 0.55)
t(f'Signal flows left to right.   OUT = (1 + RF/(RS1||RB)) * V(G)  =  10 x (20 dB).   '
  f'Values shown: {NOM["title_note"]}.', 60, -615, 0.26)
notes = ['NOTES',
         '1. The piezo drives the JFET gates; the JFETs only amplify the small difference between G and S,',
         '   because the op amp feeds the output back to S (through RF and CS). Their distortion is divided by the loop gain.',
         '2. Bias: RG holds the gates at 0 V; RB is the sources\' only DC path, so V(S) = I x RB and VGS = -I x RB.',
         '   CS and CG keep RF and RS1 out of the DC path (no bias shift, and no battery drain from the op amp\'s offset).',
         '   The JFE2325 has a built-in source-to-gate diode, so the gate can\'t sit far below the source:',
         '   that limits how low the current can usefully go (Dakota maps it).',
         '3. CD carries the drain signal current into U1, whose IN- is a virtual ground: D does not swing.',
         '4. U1 power pins go to VP and VN (+18 V / -18 V). Supplies are in the testbench.',
         '5. Black values are one frontier design; grey {names} are what Dakota varies. Netlist: v3/circuit/t3_lowpower.cir,',
         '   same net names; v3/schematic/check_netlist_match.py proves the drawing and the netlist agree.']
for i, s in enumerate(notes):
    t(s, 60, 300 + i * 26, 0.25 if i else 0.3)
rows = [('DESIGN PARAMETERS', 'this design', 'Dakota range', 1),
        ('vs  -  split supply +/-', '18 V', 'fixed (yours)', 0),
        ('n_jfet  -  channels in parallel', NOM['n'], '1 or 2', 0),
        ('rb  -  source bias resistor', NOM['rb'], '32 .. 100k', 0),
        ('rg  -  gate resistor', NOM['rg'], '100M .. 32G', 0),
        ('rd  -  drain resistor', NOM['rd'], '2k .. 150k', 0),
        ('rs1  -  feedback shunt', NOM['rs1'], '5 .. 3.2k', 0),
        ('cc  -  loop compensation', NOM['cc'], '5p .. 220p', 0),
        ('rdc  -  op-amp DC feedback', NOM['rdc'], '100k .. 3M', 0),
        ('cs  -  DC block, sized from RS1 || RB', NOM['cs'], 'up to 2.2m', 0),
        ('cg  -  DC block, sized from RS1', NOM['cg'], 'up to 2.2m', 0),
        ('PROCESS AND SENSOR', 'nominal', 'corners / Monte Carlo', 1),
        ('beta1/2, vto1/2  -  JFET (user model)', '308u, -1.1', 'IDSS 220u .. 500u', 0),
        ('cpz  -  piezo capacitance', '1n', '+/-20 %', 0)]
for i, (a1, a2, a3, h) in enumerate(rows):
    y = 300 + i * 24
    for x, txt in ((1180, a1), (1560, a2), (1710, a3)):
        t(txt, x, y, 0.24 if h else 0.22, None if h else 8)
hdr = 'v {xschem version=3.4.4 file_version=1.2}\nG {}\nK {}\nV {}\nS {}\nE {}\n'
open(os.path.join(HERE, 't3_lowpower.sch'), 'w').write(hdr + '\n'.join(B + T + W + C) + '\n')
