#!/usr/bin/env python3
"""Write v2/schematic/t2_composite.sch (the drawing is the deliverable;
this script only places it). Nominal values come from
v2/docs/chosen_design.json when it exists, so the drawing shows the
design Dakota picked.  Re-render with ./render.sh."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
W, C, T, B = [], [], [], []
NOM = {'vs': '12', 'rd': '4.7k', 'rs1': '20', 'rf': '180', 'cc': '22p', 'rdc': '1M',
       'cd': '100u', 'n': '2', 'title_note': 'hand-picked starting point'}
chosen = os.path.join(HERE, '..', 'docs', 'chosen_design.json')
if os.path.exists(chosen):
    NOM.update(json.load(open(chosen))['schematic'])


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
w(200, -230, 310, -230); lab(255, -230, 'G')

# ---------- 2. input JFETs: J1 wired, J2 = the second channel, same nets
c('jfe2325p.sym', 330, -230, name='J1', beta=par('beta1'), vto=par('vto1'))
c('res_v.sym', 350, -330, name='RD', value=par('rd'), nom=NOM['rd'])
pin(350, -360, 'VP', 0, 0)
w(350, -300, 350, -280); w(350, -280, 350, -260); lab(350, -280, 'D')
w(350, -200, 350, -160); w(350, -160, 350, -100); lab(350, -160, 'S')
# second channel, drawn with net labels so no wires cross
c('jfe2325p.sym', 330, 150, name='J2', beta=par('beta2'), vto=par('vto2'))
w(280, 150, 310, 150); pin(280, 150, 'G', 0, 0)
w(350, 120, 350, 100); w(350, 100, 380, 100); pin(380, 100, 'D', 0, 1)
w(350, 180, 350, 200); w(350, 200, 380, 200); pin(380, 200, 'S', 0, 1)

# ---------- 3. op amp as a transimpedance stage ------------------------
w(350, -280, 420, -280)
c('cap_h.sym', 450, -280, name='CD', value=par('cd'), nom=NOM['cd'])
w(480, -280, 510, -280); w(510, -280, 520, -280); lab(500, -280, 'INN')
c('opamp_inv.sym', 580, -260, name='U1', model='OPAMP_OPA1611', part='OPA1611')
w(520, -240, 500, -240); w(500, -240, 500, -215); c('gnd.sym', 500, -215, lab='0')
w(510, -280, 510, -370); w(510, -370, 550, -370); w(510, -370, 510, -450); w(510, -450, 550, -450)
c('res_h.sym', 580, -370, name='RDC', value=par('rdc'), nom=NOM['rdc'])
c('cap_h.sym', 580, -450, name='CC', value=par('cc'), nom=NOM['cc'])
w(610, -370, 670, -370); w(610, -450, 670, -450); w(670, -450, 670, -370)
w(670, -370, 670, -260); w(640, -260, 670, -260); w(670, -260, 740, -260)
pin(740, -260, 'OUT', 0, 1)

# ---------- 4. overall feedback: gain = 1 + RF/RS1 ----------------------
w(670, -260, 670, -100); w(670, -100, 560, -100)
c('res_h.sym', 530, -100, name='RF', value=par('(gain-1)*rs1'), nom=NOM['rf'])
w(500, -100, 350, -100)
c('res_v.sym', 350, -40, name='RS1', value=par('rs1'), nom=NOM['rs1'])
w(350, -100, 350, -70); c('gnd.sym', 350, -10, lab='0')

# ---------- 5. supply decoupling ---------------------------------------
c('cap_v.sym', 900, -300, name='CVP', value='10u'); w(900, -330, 900, -350); w(900, -350, 920, -350); pin(920, -350, 'VP', 0, 1)
c('gnd.sym', 900, -270, lab='0')
c('cap_v.sym', 1000, -300, name='CVN', value='10u'); w(1000, -330, 1000, -350); w(1000, -350, 1020, -350); pin(1020, -350, 'VN', 0, 1)
c('gnd.sym', 1000, -270, lab='0')

# ---------- frames and words -------------------------------------------
box(60, -400, 235, 20); t('1  PIEZO SENSOR', 64, -440); t('model, not a board part', 64, -418, 0.2, 8)
box(250, -400, 395, 20); t('2  INPUT JFETs', 256, -440); t('JFE2325, both channels', 256, -418, 0.2, 8)
box(250, 30, 430, 250); t('J2: 2nd channel, in parallel', 256, 40, 0.2, 8)
t('with J1 (same G, S, D)', 256, 58, 0.2, 8)
box(410, -490, 760, -190); t('3  OP AMP HOLDS D AT AC GROUND', 414, -530)
t('drain current -> output voltage', 414, -508, 0.2, 8)
box(410, -130, 760, 20); t('4  FEEDBACK   gain = 1 + RF/RS1', 414, -160, 0.25)
box(860, -400, 1080, -230); t('5  DECOUPLING', 864, -440, 0.25)
t('PIEZO FRONT END v2  -  TI JFE2325 (both channels in parallel) + OPA1611, composite feedback',
  60, -660, 0.55)
t(f'Signal flows left to right.   OUT = (1 + RF/RS1) * V(G)  =  10 x (20 dB).   '
  f'Values shown: {NOM["title_note"]}.', 60, -615, 0.26)
notes = ['NOTES',
         '1. The piezo drives the JFET gates; the JFETs only amplify the small difference between G and S,',
         '   because the op amp feeds the output back to S through RF. Their distortion is divided by the loop gain.',
         '2. The JFE2325 gates are biased by built-in diodes to the source, so no gate resistor (and no its noise).',
         '3. CD carries the drain signal current into U1, whose IN- is a virtual ground: D does not swing,',
         '   so the JFET drain voltage stays constant and RD only sets the DC current path.',
         '4. U1 power pins go to VP and VN (+VS / -VS, split supply). Supplies are in the testbench.',
         '5. Black values are this design; grey {names} are what Dakota varies. Netlist: v2/circuit/t2_composite.cir,',
         '   same net names; v2/schematic/check_netlist_match.py proves the drawing and the netlist agree.']
for i, s in enumerate(notes):
    t(s, 60, 300 + i * 26, 0.25 if i else 0.3)
rows = [('DESIGN PARAMETERS', 'this design', 'Dakota range', 1),
        ('vs  -  split supply +/-', NOM['vs'] + ' V', '5 .. 15 V', 0),
        ('rd  -  drain resistor', NOM['rd'], '1k .. 12k', 0),
        ('rs1  -  feedback shunt (RF = 9 x rs1)', NOM['rs1'], '5 .. 200', 0),
        ('cc  -  loop compensation', NOM['cc'], '5p .. 220p', 0),
        ('rdc  -  op-amp DC feedback', NOM['rdc'], '100k .. 3M', 0),
        ('n_jfet  -  channels in parallel', NOM['n'], '1 or 2', 0),
        ('PROCESS AND SENSOR', 'nominal', 'corners / Monte Carlo', 1),
        ('beta1/2, vto1/2  -  JFET (user model)', '308u, -1.1', 'IDSS 220u .. 500u', 0),
        ('cpz  -  piezo capacitance', '1n', '+/-20 %', 0)]
for i, (a1, a2, a3, h) in enumerate(rows):
    y = 300 + i * 24
    for x, txt in ((1060, a1), (1440, a2), (1590, a3)):
        t(txt, x, y, 0.24 if h else 0.22, None if h else 8)
hdr = 'v {xschem version=3.4.4 file_version=1.2}\nG {}\nK {}\nV {}\nS {}\nE {}\n'
open(os.path.join(HERE, 't2_composite.sch'), 'w').write(hdr + '\n'.join(B + T + W + C) + '\n')
