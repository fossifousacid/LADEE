v {xschem version=3.4.4 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
L 3 60 -400 235 -400 {dash=6}
L 3 235 -400 235 20 {dash=6}
L 3 235 20 60 20 {dash=6}
L 3 60 20 60 -400 {dash=6}
L 3 250 -400 395 -400 {dash=6}
L 3 395 -400 395 20 {dash=6}
L 3 395 20 250 20 {dash=6}
L 3 250 20 250 -400 {dash=6}
L 3 250 30 430 30 {dash=6}
L 3 430 30 430 250 {dash=6}
L 3 430 250 250 250 {dash=6}
L 3 250 250 250 30 {dash=6}
L 3 410 -490 760 -490 {dash=6}
L 3 760 -490 760 -190 {dash=6}
L 3 760 -190 410 -190 {dash=6}
L 3 410 -190 410 -490 {dash=6}
L 3 410 -130 760 -130 {dash=6}
L 3 760 -130 760 20 {dash=6}
L 3 760 20 410 20 {dash=6}
L 3 410 20 410 -130 {dash=6}
L 3 860 -400 1080 -400 {dash=6}
L 3 1080 -400 1080 -230 {dash=6}
L 3 1080 -230 860 -230 {dash=6}
L 3 860 -230 860 -400 {dash=6}
T {1  PIEZO SENSOR} 64 -440 0 0 0.3 0.3 {}
T {model, not a board part} 64 -418 0 0 0.2 0.2 {layer=8}
T {2  INPUT JFETs} 256 -440 0 0 0.3 0.3 {}
T {JFE2325, both channels} 256 -418 0 0 0.2 0.2 {layer=8}
T {J2: 2nd channel, in parallel} 256 40 0 0 0.2 0.2 {layer=8}
T {with J1 (same G, S, D)} 256 58 0 0 0.2 0.2 {layer=8}
T {3  OP AMP HOLDS D AT AC GROUND} 414 -530 0 0 0.3 0.3 {}
T {drain current -> output voltage} 414 -508 0 0 0.2 0.2 {layer=8}
T {4  FEEDBACK   gain = 1 + RF/RS1} 414 -160 0 0 0.25 0.25 {}
T {5  DECOUPLING} 864 -440 0 0 0.25 0.25 {}
T {PIEZO FRONT END v2  -  TI JFE2325 (both channels in parallel) + OPA1611, composite feedback} 60 -660 0 0 0.55 0.55 {}
T {Signal flows left to right.   OUT = (1 + RF/RS1) * V(G)  =  10 x (20 dB).   Values shown: Dakota's pick, rounded to standard parts (eval 328).} 60 -615 0 0 0.26 0.26 {}
T {NOTES} 60 300 0 0 0.3 0.3 {}
T {1. The piezo drives the JFET gates; the JFETs only amplify the small difference between G and S,} 60 326 0 0 0.25 0.25 {}
T {   because the op amp feeds the output back to S through RF. Their distortion is divided by the loop gain.} 60 352 0 0 0.25 0.25 {}
T {2. The JFE2325 gates are biased by built-in diodes to the source, so no gate resistor (and no its noise).} 60 378 0 0 0.25 0.25 {}
T {3. CD carries the drain signal current into U1, whose IN- is a virtual ground: D does not swing,} 60 404 0 0 0.25 0.25 {}
T {   so the JFET drain voltage stays constant and RD only sets the DC current path.} 60 430 0 0 0.25 0.25 {}
T {4. U1 power pins go to VP and VN (+VS / -VS, split supply). Supplies are in the testbench.} 60 456 0 0 0.25 0.25 {}
T {5. Black values are this design; grey \{names\} are what Dakota varies. Netlist: v2/circuit/t2_composite.cir,} 60 482 0 0 0.25 0.25 {}
T {   same net names; v2/schematic/check_netlist_match.py proves the drawing and the netlist agree.} 60 508 0 0 0.25 0.25 {}
T {DESIGN PARAMETERS} 1060 300 0 0 0.24 0.24 {}
T {this design} 1440 300 0 0 0.24 0.24 {}
T {Dakota range} 1590 300 0 0 0.24 0.24 {}
T {vs  -  split supply +/-} 1060 324 0 0 0.22 0.22 {layer=8}
T {12 V} 1440 324 0 0 0.22 0.22 {layer=8}
T {5 .. 15 V} 1590 324 0 0 0.22 0.22 {layer=8}
T {rd  -  drain resistor} 1060 348 0 0 0.22 0.22 {layer=8}
T {7.5k} 1440 348 0 0 0.22 0.22 {layer=8}
T {1k .. 12k} 1590 348 0 0 0.22 0.22 {layer=8}
T {rs1  -  feedback shunt (RF = 9 x rs1)} 1060 372 0 0 0.22 0.22 {layer=8}
T {9.1} 1440 372 0 0 0.22 0.22 {layer=8}
T {5 .. 200} 1590 372 0 0 0.22 0.22 {layer=8}
T {cc  -  loop compensation} 1060 396 0 0 0.22 0.22 {layer=8}
T {39p} 1440 396 0 0 0.22 0.22 {layer=8}
T {5p .. 220p} 1590 396 0 0 0.22 0.22 {layer=8}
T {rdc  -  op-amp DC feedback} 1060 420 0 0 0.22 0.22 {layer=8}
T {680k} 1440 420 0 0 0.22 0.22 {layer=8}
T {100k .. 3M} 1590 420 0 0 0.22 0.22 {layer=8}
T {n_jfet  -  channels in parallel} 1060 444 0 0 0.22 0.22 {layer=8}
T {2} 1440 444 0 0 0.22 0.22 {layer=8}
T {1 or 2} 1590 444 0 0 0.22 0.22 {layer=8}
T {PROCESS AND SENSOR} 1060 468 0 0 0.24 0.24 {}
T {nominal} 1440 468 0 0 0.24 0.24 {}
T {corners / Monte Carlo} 1590 468 0 0 0.24 0.24 {}
T {beta1/2, vto1/2  -  JFET (user model)} 1060 492 0 0 0.22 0.22 {layer=8}
T {308u, -1.1} 1440 492 0 0 0.22 0.22 {layer=8}
T {IDSS 220u .. 500u} 1590 492 0 0 0.22 0.22 {layer=8}
T {cpz  -  piezo capacitance} 1060 516 0 0 0.22 0.22 {layer=8}
T {1n} 1440 516 0 0 0.22 0.22 {layer=8}
T {+/-20 %} 1590 516 0 0 0.22 0.22 {layer=8}
N 100 -90 100 -230 {}
N 100 -230 140 -230 {}
N 140 -230 140 -320 {}
N 200 -230 200 -320 {}
N 200 -230 310 -230 {}
N 350 -300 350 -280 {}
N 350 -280 350 -260 {}
N 350 -200 350 -160 {}
N 350 -160 350 -100 {}
N 280 150 310 150 {}
N 350 120 350 100 {}
N 350 100 380 100 {}
N 350 180 350 200 {}
N 350 200 380 200 {}
N 350 -280 420 -280 {}
N 480 -280 510 -280 {}
N 510 -280 520 -280 {}
N 520 -240 500 -240 {}
N 500 -240 500 -215 {}
N 510 -280 510 -370 {}
N 510 -370 550 -370 {}
N 510 -370 510 -450 {}
N 510 -450 550 -450 {}
N 610 -370 670 -370 {}
N 610 -450 670 -450 {}
N 670 -450 670 -370 {}
N 670 -370 670 -260 {}
N 640 -260 670 -260 {}
N 670 -260 740 -260 {}
N 670 -260 670 -100 {}
N 670 -100 560 -100 {}
N 500 -100 350 -100 {}
N 350 -100 350 -70 {}
N 900 -330 900 -350 {}
N 900 -350 920 -350 {}
N 1000 -330 1000 -350 {}
N 1000 -350 1020 -350 {}
C {vsrc.sym} 100 -60 0 0 {name=VPZ value="DC 0 AC 1" nom="piezo EMF"}
C {gnd.sym} 100 -30 0 0 {lab=0}
C {lab_wire.sym} 100 -150 0 0 {name=w_PZ2 lab=PZ}
C {cap_h.sym} 170 -230 0 0 {name=CPZ value=\{cpz\} nom=1n}
C {res_h.sym} 170 -320 0 0 {name=RPZ value=\{rpz\} nom=10G}
C {lab_wire.sym} 255 -230 0 0 {name=w_G5 lab=G}
C {jfe2325p.sym} 330 -230 0 0 {name=J1 beta=\{beta1\} vto=\{vto1\}}
C {res_v.sym} 350 -330 0 0 {name=RD value=\{rd\} nom=7.5k}
C {lab_pin.sym} 350 -360 0 0 {name=p8 lab=VP}
C {lab_wire.sym} 350 -280 0 0 {name=w_D9 lab=D}
C {lab_wire.sym} 350 -160 0 0 {name=w_S10 lab=S}
C {jfe2325p.sym} 330 150 0 0 {name=J2 beta=\{beta2\} vto=\{vto2\}}
C {lab_pin.sym} 280 150 0 0 {name=p12 lab=G}
C {lab_pin.sym} 380 100 0 1 {name=p13 lab=D}
C {lab_pin.sym} 380 200 0 1 {name=p14 lab=S}
C {cap_h.sym} 450 -280 0 0 {name=CD value=\{cd\} nom=100u}
C {lab_wire.sym} 500 -280 0 0 {name=w_INN16 lab=INN}
C {opamp_inv.sym} 580 -260 0 0 {name=U1 model=OPAMP_OPA1611 part=OPA1611}
C {gnd.sym} 500 -215 0 0 {lab=0}
C {res_h.sym} 580 -370 0 0 {name=RDC value=\{rdc\} nom=680k}
C {cap_h.sym} 580 -450 0 0 {name=CC value=\{cc\} nom=39p}
C {lab_pin.sym} 740 -260 0 1 {name=p21 lab=OUT}
C {res_h.sym} 530 -100 0 0 {name=RF value=\{(gain-1)*rs1\} nom=82}
C {res_v.sym} 350 -40 0 0 {name=RS1 value=\{rs1\} nom=9.1}
C {gnd.sym} 350 -10 0 0 {lab=0}
C {cap_v.sym} 900 -300 0 0 {name=CVP value=10u}
C {lab_pin.sym} 920 -350 0 1 {name=p26 lab=VP}
C {gnd.sym} 900 -270 0 0 {lab=0}
C {cap_v.sym} 1000 -300 0 0 {name=CVN value=10u}
C {lab_pin.sym} 1020 -350 0 1 {name=p29 lab=VN}
C {gnd.sym} 1000 -270 0 0 {lab=0}
