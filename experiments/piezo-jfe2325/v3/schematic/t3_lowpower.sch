v {xschem version=3.4.4 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
L 3 60 -400 225 -400 {dash=6}
L 3 225 -400 225 20 {dash=6}
L 3 225 20 60 20 {dash=6}
L 3 60 20 60 -400 {dash=6}
L 3 240 -400 395 -400 {dash=6}
L 3 395 -400 395 20 {dash=6}
L 3 395 20 240 20 {dash=6}
L 3 240 20 240 -400 {dash=6}
L 3 250 30 430 30 {dash=6}
L 3 430 30 430 250 {dash=6}
L 3 430 250 250 250 {dash=6}
L 3 250 250 250 30 {dash=6}
L 3 410 -490 760 -490 {dash=6}
L 3 760 -490 760 -190 {dash=6}
L 3 760 -190 410 -190 {dash=6}
L 3 410 -190 410 -490 {dash=6}
L 3 410 -150 760 -150 {dash=6}
L 3 760 -150 760 90 {dash=6}
L 3 760 90 410 90 {dash=6}
L 3 410 90 410 -150 {dash=6}
L 3 860 -400 1080 -400 {dash=6}
L 3 1080 -400 1080 -230 {dash=6}
L 3 1080 -230 860 -230 {dash=6}
L 3 860 -230 860 -400 {dash=6}
T {1  PIEZO SENSOR} 64 -440 0 0 0.3 0.3 {}
T {model, not a board part} 64 -418 0 0 0.2 0.2 {layer=8}
T {2  INPUT JFETs + BIAS} 244 -440 0 0 0.3 0.3 {}
T {JFE2325, RG and RB set the current} 244 -418 0 0 0.2 0.2 {layer=8}
T {J2: 2nd channel, in parallel} 256 40 0 0 0.2 0.2 {layer=8}
T {with J1 (same G, S, D)} 256 58 0 0 0.2 0.2 {layer=8}
T {NOT FITTED in this design (n_jfet = 1)} 256 225 0 0 0.2 0.2 {}
T {3  OP AMP HOLDS D AT AC GROUND} 414 -530 0 0 0.3 0.3 {}
T {drain current -> output voltage} 414 -508 0 0 0.2 0.2 {layer=8}
T {4  FEEDBACK   gain = 1 + RF / (RS1 || RB)} 414 -180 0 0 0.25 0.25 {}
T {5  DECOUPLING   +/-18 V} 864 -440 0 0 0.25 0.25 {}
T {PIEZO FRONT END v3  -  battery: TI JFE2325 + OPA1692, +/-18 V, composite feedback} 60 -660 0 0 0.55 0.55 {}
T {Signal flows left to right.   OUT = (1 + RF/(RS1||RB)) * V(G)  =  10 x (20 dB).   Values shown: frontier point B (lowest noise with 1 JFET, swing over 1 V rms), an example from the frontier, not a final pick.} 60 -615 0 0 0.26 0.26 {}
T {NOTES} 60 300 0 0 0.3 0.3 {}
T {1. The piezo drives the JFET gates; the JFETs only amplify the small difference between G and S,} 60 326 0 0 0.25 0.25 {}
T {   because the op amp feeds the output back to S (through RF and CS). Their distortion is divided by the loop gain.} 60 352 0 0 0.25 0.25 {}
T {2. Bias: RG holds the gates at 0 V; RB is the sources' only DC path, so V(S) = I x RB and VGS = -I x RB.} 60 378 0 0 0.25 0.25 {}
T {   CS and CG keep RF and RS1 out of the DC path (no bias shift, and no battery drain from the op amp's offset).} 60 404 0 0 0.25 0.25 {}
T {   The JFE2325 has a built-in source-to-gate diode, so the gate can't sit far below the source:} 60 430 0 0 0.25 0.25 {}
T {   that limits how low the current can usefully go (Dakota maps it).} 60 456 0 0 0.25 0.25 {}
T {3. CD carries the drain signal current into U1, whose IN- is a virtual ground: D does not swing.} 60 482 0 0 0.25 0.25 {}
T {4. U1 power pins go to VP and VN (+18 V / -18 V). Supplies are in the testbench.} 60 508 0 0 0.25 0.25 {}
T {5. Black values are one frontier design; grey \{names\} are what Dakota varies. Netlist: v3/circuit/t3_lowpower.cir,} 60 534 0 0 0.25 0.25 {}
T {   same net names; v3/schematic/check_netlist_match.py proves the drawing and the netlist agree.} 60 560 0 0 0.25 0.25 {}
T {DESIGN PARAMETERS} 1180 300 0 0 0.24 0.24 {}
T {this design} 1560 300 0 0 0.24 0.24 {}
T {Dakota range} 1710 300 0 0 0.24 0.24 {}
T {vs  -  split supply +/-} 1180 324 0 0 0.22 0.22 {layer=8}
T {18 V} 1560 324 0 0 0.22 0.22 {layer=8}
T {fixed (yours)} 1710 324 0 0 0.22 0.22 {layer=8}
T {n_jfet  -  channels in parallel} 1180 348 0 0 0.22 0.22 {layer=8}
T {1} 1560 348 0 0 0.22 0.22 {layer=8}
T {1 or 2} 1710 348 0 0 0.22 0.22 {layer=8}
T {rb  -  source bias resistor} 1180 372 0 0 0.22 0.22 {layer=8}
T {390} 1560 372 0 0 0.22 0.22 {layer=8}
T {32 .. 100k} 1710 372 0 0 0.22 0.22 {layer=8}
T {rg  -  gate resistor} 1180 396 0 0 0.22 0.22 {layer=8}
T {10G} 1560 396 0 0 0.22 0.22 {layer=8}
T {100M .. 32G} 1710 396 0 0 0.22 0.22 {layer=8}
T {rd  -  drain resistor} 1180 420 0 0 0.22 0.22 {layer=8}
T {36k} 1560 420 0 0 0.22 0.22 {layer=8}
T {2k .. 150k} 1710 420 0 0 0.22 0.22 {layer=8}
T {rs1  -  feedback shunt} 1180 444 0 0 0.22 0.22 {layer=8}
T {51} 1560 444 0 0 0.22 0.22 {layer=8}
T {5 .. 3.2k} 1710 444 0 0 0.22 0.22 {layer=8}
T {cc  -  loop compensation} 1180 468 0 0 0.22 0.22 {layer=8}
T {18p} 1560 468 0 0 0.22 0.22 {layer=8}
T {5p .. 220p} 1710 468 0 0 0.22 0.22 {layer=8}
T {rdc  -  op-amp DC feedback} 1180 492 0 0 0.22 0.22 {layer=8}
T {1.5M} 1560 492 0 0 0.22 0.22 {layer=8}
T {100k .. 3M} 1710 492 0 0 0.22 0.22 {layer=8}
T {cs  -  DC block, sized from RS1 || RB} 1180 516 0 0 0.22 0.22 {layer=8}
T {2.2m} 1560 516 0 0 0.22 0.22 {layer=8}
T {up to 2.2m} 1710 516 0 0 0.22 0.22 {layer=8}
T {cg  -  DC block, sized from RS1} 1180 540 0 0 0.22 0.22 {layer=8}
T {2.2m} 1560 540 0 0 0.22 0.22 {layer=8}
T {up to 2.2m} 1710 540 0 0 0.22 0.22 {layer=8}
T {PROCESS AND SENSOR} 1180 564 0 0 0.24 0.24 {}
T {nominal} 1560 564 0 0 0.24 0.24 {}
T {corners / Monte Carlo} 1710 564 0 0 0.24 0.24 {}
T {beta1/2, vto1/2  -  JFET (user model)} 1180 588 0 0 0.22 0.22 {layer=8}
T {308u, -1.1} 1560 588 0 0 0.22 0.22 {layer=8}
T {IDSS 220u .. 500u} 1710 588 0 0 0.22 0.22 {layer=8}
T {cpz  -  piezo capacitance} 1180 612 0 0 0.22 0.22 {layer=8}
T {1n} 1560 612 0 0 0.22 0.22 {layer=8}
T {+/-20 %} 1710 612 0 0 0.22 0.22 {layer=8}
N 100 -90 100 -230 {}
N 100 -230 140 -230 {}
N 140 -230 140 -320 {}
N 200 -230 200 -320 {}
N 200 -230 270 -230 {}
N 270 -230 310 -230 {}
N 270 -230 270 -200 {}
N 350 -300 350 -280 {}
N 350 -280 350 -260 {}
N 350 -200 350 -100 {}
N 350 -100 350 -70 {}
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
N 350 -100 420 -100 {}
N 480 -100 540 -100 {}
N 540 -100 590 -100 {}
N 540 -100 540 -70 {}
N 540 -10 540 10 {}
N 650 -100 670 -100 {}
N 670 -100 670 -260 {}
N 900 -330 900 -350 {}
N 900 -350 920 -350 {}
N 1000 -330 1000 -350 {}
N 1000 -350 1020 -350 {}
C {vsrc.sym} 100 -60 0 0 {name=VPZ value="DC 0 AC 1" nom="piezo EMF"}
C {gnd.sym} 100 -30 0 0 {lab=0}
C {lab_wire.sym} 100 -150 0 0 {name=w_PZ2 lab=PZ}
C {cap_h.sym} 170 -230 0 0 {name=CPZ value=\{cpz\} nom=1n}
C {res_h.sym} 170 -320 0 0 {name=RPZ value=\{rpz\} nom=10G}
C {lab_wire.sym} 235 -230 0 0 {name=w_G5 lab=G}
C {res_v.sym} 270 -170 0 0 {name=RG value=\{rg\} nom=10G}
C {gnd.sym} 270 -140 0 0 {lab=0}
C {jfe2325p.sym} 330 -230 0 0 {name=J1 beta=\{beta1\} vto=\{vto1\}}
C {res_v.sym} 350 -330 0 0 {name=RD value=\{rd\} nom=36k}
C {lab_pin.sym} 350 -360 0 0 {name=p10 lab=VP}
C {lab_wire.sym} 350 -280 0 0 {name=w_D11 lab=D}
C {lab_wire.sym} 350 -150 0 0 {name=w_S12 lab=S}
C {res_v.sym} 350 -40 0 0 {name=RB value=\{rb\} nom=390}
C {gnd.sym} 350 -10 0 0 {lab=0}
C {jfe2325p.sym} 330 150 0 0 {name=J2 beta=\{beta2\} vto=\{vto2\}}
C {lab_pin.sym} 280 150 0 0 {name=p16 lab=G}
C {lab_pin.sym} 380 100 0 1 {name=p17 lab=D}
C {lab_pin.sym} 380 200 0 1 {name=p18 lab=S}
C {cap_h.sym} 450 -280 0 0 {name=CD value=\{cd\} nom=100u}
C {lab_wire.sym} 500 -280 0 0 {name=w_INN20 lab=INN}
C {opamp_inv.sym} 580 -260 0 0 {name=U1 model=OPAMP_OPA1692 part="OPA1692 (one half)"}
C {gnd.sym} 500 -215 0 0 {lab=0}
C {res_h.sym} 580 -370 0 0 {name=RDC value=\{rdc\} nom=1.5M}
C {cap_h.sym} 580 -450 0 0 {name=CC value=\{cc\} nom=18p}
C {lab_pin.sym} 740 -260 0 1 {name=p25 lab=OUT}
C {cap_h.sym} 450 -100 0 0 {name=CS value=\{cs\} nom=2.2m}
C {lab_wire.sym} 510 -100 0 0 {name=w_FB27 lab=FB}
C {res_v.sym} 540 -40 0 0 {name=RS1 value=\{rs1\} nom=51}
C {lab_wire.sym} 540 0 0 0 {name=w_FG29 lab=FG}
C {cap_v.sym} 540 40 0 0 {name=CG value=\{cg\} nom=2.2m}
C {gnd.sym} 540 70 0 0 {lab=0}
C {res_h.sym} 620 -100 0 0 {name=RF value=\{(gain-1)*rs1*rb/(rs1+rb)\} nom=390}
C {cap_v.sym} 900 -300 0 0 {name=CVP value=10u}
C {lab_pin.sym} 920 -350 0 1 {name=p34 lab=VP}
C {gnd.sym} 900 -270 0 0 {lab=0}
C {cap_v.sym} 1000 -300 0 0 {name=CVN value=10u}
C {lab_pin.sym} 1020 -350 0 1 {name=p37 lab=VN}
C {gnd.sym} 1000 -270 0 0 {lab=0}
