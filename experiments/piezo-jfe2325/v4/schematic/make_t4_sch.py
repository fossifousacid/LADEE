#!/usr/bin/env python3
"""Write v4/schematic/t4c_cascode.sch: the v4 front end with no gate
resistor, a floating piezo, DC-coupled feedback (T4b) and the BC848B
cascode. The drawing is the deliverable; this script only places it.
Black values come from v4/docs/schematic_point.json (one frontier design,
an example, not a pick). Re-render with ./render.sh; prove the drawing
matches the simulated netlist with ./check_netlist_match.py."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
W, C, T, B = [], [], [], []
NOM = {'rd': '12k', 'rs1': '100', 'rf': '900', 'cc': '39p', 'rdc': '350k', 'cd': '0.22u',
       'vcasc': '4.0', 'rb1': '1.4M', 'n': '2', 'riso': '49.9', 'title_note': 'hand-picked test point'}
point = os.environ.get('PZ_SCH_POINT', os.path.join(HERE, '..', 'docs', 'schematic_point.json'))
STEM = os.environ.get('PZ_SCH_STEM', 't4c_cascode')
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

# ---------- 1. piezo sensor, floating ------------------------------------
c('vsrc.sym', 100, -60, name='VPZ', value='"DC 0 AC 1"', nom='"piezo EMF"')
w(100, -90, 100, -230); w(100, -230, 140, -230); lab(100, -150, 'PZ')
c('cap_h.sym', 170, -230, name='CPZ', value=par('cpz'), nom='1n')
c('res_h.sym', 170, -320, name='RPZ', value=par('rpz'), nom='1T')
w(140, -230, 140, -320); w(200, -230, 200, -320)
w(200, -230, 310, -230); lab(255, -230, 'G')
# cold terminal: not grounded, only its strays to the enclosure
w(100, -30, 100, 0); w(80, 0, 100, 0); w(100, 0, 200, 0); lab(150, 0, 'PZC')
c('cap_v.sym', 80, 30, name='CCOLD', value=par('c_cold'), nom='50p')
c('gnd.sym', 80, 60, lab='0')
c('res_v.sym', 200, 30, name='RCOLD', value=par('r_cold'), nom='1T')
c('gnd.sym', 200, 60, lab='0')

# ---------- 2. input JFETs + cascode -------------------------------------
c('jfe2325p.sym', 330, -230, name='J1', beta=par('beta1'), vto=par('vto1'))
w(350, -260, 350, -300); lab(350, -280, 'DJ')
c('bc848_x.sym', 330, -330, name='QC', model='BC848B_Q', part='"BC848B (Nexperia)"')
w(310, -330, 280, -330); pin(280, -330, 'VB', 0, 0)
w(350, -360, 350, -400); lab(350, -380, 'D')
c('res_v.sym', 350, -430, name='RD', value=par('rd'), nom=NOM['rd'])
pin(350, -460, 'VP', 0, 0)
w(350, -200, 350, -100); lab(350, -150, 'S')
c('res_v.sym', 350, -40, name='RS1', value=par('rs1'), nom=NOM['rs1'])
w(350, -100, 350, -70); c('gnd.sym', 350, -10, lab='0')
# second channel, drawn with net labels so no wires cross
if NOM['n'] != '1':
    c('jfe2325p.sym', 330, 150, name='J2', beta=par('beta2'), vto=par('vto2'))
    w(280, 150, 310, 150); pin(280, 150, 'G', 0, 0)
    w(350, 120, 350, 100); w(350, 100, 380, 100); pin(380, 100, 'DJ', 0, 1)
    w(350, 180, 350, 200); w(350, 200, 380, 200); pin(380, 200, 'S', 0, 1)

# ---------- 3. op amp as a transimpedance stage ------------------------
w(350, -380, 400, -380); w(400, -380, 400, -280); w(400, -280, 420, -280)
c('cap_h.sym', 450, -280, name='CD', value=par('cd'), nom=NOM['cd'])
w(480, -280, 510, -280); w(510, -280, 520, -280); lab(500, -280, 'INN')
c('opamp_inv.sym', 580, -260, name='U1', model='OPAMP_OPA1692', part='"OPA1692 (one half)"')
w(520, -240, 500, -240); w(500, -240, 500, -215); c('gnd.sym', 500, -215, lab='0')
w(510, -280, 510, -370); w(510, -370, 550, -370); w(510, -370, 510, -450); w(510, -450, 550, -450)
c('res_h.sym', 580, -370, name='RDC', value=par('rdc'), nom=NOM['rdc'])
c('cap_h.sym', 580, -450, name='CC', value=par('cc'), nom=NOM['cc'])
w(610, -370, 670, -370); w(610, -450, 670, -450); w(670, -450, 670, -370)
w(670, -370, 670, -260); w(640, -260, 670, -260); w(670, -260, 700, -260); lab(685, -260, 'OUT')
c('res_h.sym', 730, -260, name='RISO', value=par('riso'), nom=NOM['riso'])
w(760, -260, 790, -260); pin(790, -260, 'OUTX', 0, 1)

# ---------- 4. overall feedback, DC coupled into the sources -------------
w(350, -100, 590, -100); lab(470, -100, 'S')
c('res_h.sym', 620, -100, name='RF', value=par('rf'), nom=NOM['rf'])
w(650, -100, 670, -100); w(670, -100, 670, -260)

# ---------- 5. supply decoupling ---------------------------------------
c('cap_v.sym', 900, -300, name='CVP', value='10u'); w(900, -330, 900, -350); w(900, -350, 920, -350); pin(920, -350, 'VP', 0, 1)
c('gnd.sym', 900, -270, lab='0')
c('cap_v.sym', 1000, -300, name='CVN', value='10u'); w(1000, -330, 1000, -350); w(1000, -350, 1020, -350); pin(1020, -350, 'VN', 0, 1)
c('gnd.sym', 1000, -270, lab='0')

# ---------- 6. cascode base bias ---------------------------------------
c('res_v.sym', 900, -110, name='RB1', value=par('1e5*(vs-vcasc)/vcasc'), nom=NOM['rb1'])
pin(900, -140, 'VP', 0, 0)
w(900, -80, 900, -50); w(900, -50, 960, -50); w(960, -50, 1000, -50); lab(930, -50, 'VB')
c('res_v.sym', 960, -10, name='RB2', value='100k'); w(960, -50, 960, -40); c('gnd.sym', 960, 20, lab='0')
c('cap_v.sym', 1040, -10, name='CB', value='10u'); w(1000, -50, 1040, -50); w(1040, -50, 1040, -40)
c('gnd.sym', 1040, 20, lab='0')

# ---------- frames and words -------------------------------------------
box(15, -400, 235, 110); t('1  PIEZO SENSOR (floating)', 64, -440); t('model, not a board part', 64, -418, 0.2, 8)
t('cold end: strays only', 64, 88, 0.2, 8)
box(240, -490, 395, 20); t('2  JFETs + CASCODE', 244, -530); t('no RG: gate self-biases', 244, -508, 0.2, 8)
box(250, 30, 430, 250); t('J2: 2nd channel, in parallel', 256, 40, 0.2, 8)
t('with J1 (same G, S, DJ)', 256, 58, 0.2, 8)
if NOM['n'] == '1':
    t('NOT FITTED in this design', 256, 130, 0.3)
    t('(n_jfet = 1: one channel only)', 256, 160, 0.22)
box(410, -490, 820, -190); t('3  OP AMP HOLDS D AT AC GROUND', 414, -530)
t('drain current -> output voltage', 414, -508, 0.2, 8)
box(410, -150, 760, 90); t('4  FEEDBACK   gain = 1 + RF / RS1', 414, -180, 0.25)
box(860, -400, 1080, -230); t('5  DECOUPLING   +/-18 V', 864, -440, 0.25)
box(860, -190, 1080, 60); t('6  CASCODE BASE   VB = vcasc', 864, -220, 0.25)
t(NOM.get('title', 'PIEZO FRONT END v4') + '  -  JFE2325 + BC848B cascode + OPA1692, +/-18 V, no gate resistor',
  60, -700, 0.55)
t(f'Signal flows left to right.   OUT = (1 + RF/RS1) * (V(G) - V(PZC) share)  =  10 x (20 dB).   '
  f'Values shown: {NOM["title_note"]}.', 60, -655, 0.26)
notes = ['NOTES',
         '1. No gate resistor (the JFE2325\'s point): the gate floats and settles where its leakage in equals its',
         '   source-gate diode current out. The JFETs therefore run near IDSS; RD and the cascode keep them in saturation.',
         '2. The piezo floats: its cold end PZC touches nothing on the board; CCOLD/RCOLD are the assumed strays to the enclosure.',
         '3. QC (common base) holds the JFET drain DJ about 0.7 V below VB = vcasc, so the drain-gate voltage stays low at',
         '   every corner. That keeps the gate leakage (and its shot noise) small at 70 C.',
         '4. CD carries the drain signal current into U1, whose IN- is a virtual ground: D does not swing. RDC sets U1\'s DC point.',
         '5. RF goes straight to the sources (no blocking caps); RS1 carries the JFET current. Largest coupling cap: CD.',
         '6. U1 power pins go to VP and VN (+18 V / -18 V). Supplies and the piezo EMF are in the testbench.',
         '7. Black values are one frontier design; grey {names} are what Dakota varies. Netlist: built by v4/sim/run_sim4.py,',
         '   same net names; v4/schematic/check_netlist_match.py proves the drawing and the simulated netlist agree.']
for i, s in enumerate(notes):
    t(s, 60, 300 + i * 26, 0.25 if i else 0.3)
rows = [('DESIGN PARAMETERS', 'this design', 'Dakota range', 1),
        ('vs  -  split supply +/-', '18 V', 'fixed (yours)', 0),
        ('n_jfet  -  channels in parallel', NOM['n'], '1 or 2', 0),
        ('rd  -  drain resistor', NOM['rd'], '1k .. 40k', 0),
        ('vcasc  -  cascode base voltage', NOM['vcasc'] + ' V', '2 .. 8 V', 0),
        ('rs1  -  feedback shunt', NOM['rs1'], '5 .. 3.2k', 0),
        ('rf  -  feedback, = 9 x rs1', NOM['rf'], '(gain 10)', 0),
        ('cc  -  loop compensation', NOM['cc'], '5p .. 220p', 0),
        ('rdc  -  op-amp DC feedback', NOM['rdc'], '5k .. 3.2M', 0),
        ('cd  -  drain coupling, from f_cd and RD', NOM['cd'], 'f_cd 0.1 .. 63 Hz', 0),
        ('riso  -  output isolation', NOM['riso'], 'fixed', 0),
        ('PROCESS AND SENSOR', 'nominal', 'corners / Monte Carlo', 1),
        ('beta1/2, vto1/2  -  JFET (your model)', '308u, -1.1', 'IDSS 220u .. 500u', 0),
        ('cpz  -  piezo capacitance', '1n', '+/-20 %', 0),
        ('c_cold, r_cold  -  cold-end strays', '50p, 1T', '10p .. 200p (MC)', 0)]
for i, (a1, a2, a3, h) in enumerate(rows):
    y = 300 + i * 24
    for x, txt in ((1180, a1), (1560, a2), (1710, a3)):
        t(txt, x, y, 0.24 if h else 0.22, None if h else 8)
hdr = 'v {xschem version=3.4.4 file_version=1.2}\nG {}\nK {}\nV {}\nS {}\nE {}\n'
open(os.path.join(HERE, STEM + '.sch'), 'w').write(hdr + '\n'.join(B + T + W + C) + '\n')
