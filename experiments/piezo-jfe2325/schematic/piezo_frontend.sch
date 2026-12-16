v {xschem version=3.4.4 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
L 3 60 -360 240 -360 {dash=6}
L 3 240 -360 240 320 {dash=6}
L 3 240 320 60 320 {dash=6}
L 3 60 320 60 -360 {dash=6}
L 3 295 -360 385 -360 {dash=6}
L 3 385 -360 385 320 {dash=6}
L 3 385 320 295 320 {dash=6}
L 3 295 320 295 -360 {dash=6}
L 3 450 -360 565 -360 {dash=6}
L 3 565 -360 565 320 {dash=6}
L 3 565 320 450 320 {dash=6}
L 3 450 320 450 -360 {dash=6}
L 3 630 -360 1250 -360 {dash=6}
L 3 1250 -360 1250 230 {dash=6}
L 3 1250 230 630 230 {dash=6}
L 3 630 230 630 -360 {dash=6}
L 3 980 250 1450 250 {dash=6}
L 3 1450 250 1450 520 {dash=6}
L 3 1450 520 980 520 {dash=6}
L 3 980 520 980 250 {dash=6}
T {1  PIEZO SENSOR} 64 -400 0 0 0.3 0.3 {}
T {model, not a board part} 64 -378 0 0 0.2 0.2 {layer=8}
T {2  JFE2325 PAIR} 302 -400 0 0 0.3 0.3 {}
T {common source} 302 -378 0 0 0.2 0.2 {layer=8}
T {J1 + J2 = one JFE2325} 302 336 0 0 0.2 0.2 {layer=8}
T {3  AC COUPLING} 452 -400 0 0 0.3 0.3 {}
T {re-biased at VREF} 452 -378 0 0 0.2 0.2 {layer=8}
T {4  INSTRUMENTATION AMPLIFIER} 634 -400 0 0 0.3 0.3 {}
T {U1, U2 input stage, gain 1 + 2*RF/RG;  U3 difference stage, gain 1} 634 -378 0 0 0.2 0.2 {layer=8}
T {5  MID-SUPPLY REFERENCE AND DECOUPLING} 984 262 0 0 0.25 0.25 {}
T {PIEZO FRONT END  -  TI JFE2325 differential JFET pair + 3-op-amp instrumentation amplifier} 60 -500 0 0 0.55 0.55 {}
T {Signal flows left to right.   OUT = VREF + G * (V(PZ_P) - V(PZ_N))   with   G = gm*RD * (1 + 2*RF/RG)  =  about 16 (24 dB) at the nominal values} 60 -455 0 0 0.26 0.26 {}
T {NOTES} 60 580 0 0 0.3 0.3 {}
T {1. The piezo floats between the two gates, so only the DIFFERENCE between its terminals is amplified.} 60 606 0 0 0.25 0.25 {}
T {2. Each JFE2325 channel has a built-in gate-bias diode (datasheet sec. 7.1.1), so the gates need no resistors.} 60 632 0 0 0.25 0.25 {}
T {3. U1..U4 are one quad op-amp (generic model), powered from VCC and 0 V; power pins are not drawn.} 60 658 0 0 0.25 0.25 {}
T {4. Each part shows its nominal value; the grey \{name\} under it is the parameter Dakota can change.} 60 684 0 0 0.25 0.25 {}
T {5. Netlist: circuit/piezo_frontend.cir. It uses these exact net names; scripts/check_netlist_match.py proves it.} 60 710 0 0 0.25 0.25 {}
T {DESIGN PARAMETERS} 1100 580 0 0 0.24 0.24 {}
T {nominal} 1390 580 0 0 0.24 0.24 {}
T {Dakota range} 1520 580 0 0 0.24 0.24 {}
T {rd  -  drain resistors} 1100 604 0 0 0.22 0.22 {layer=8}
T {2.2k} 1390 604 0 0 0.22 0.22 {layer=8}
T {1k .. 8.2k} 1520 604 0 0 0.22 0.22 {layer=8}
T {vcc  -  supply} 1100 628 0 0 0.22 0.22 {layer=8}
T {3.3 V} 1390 628 0 0 0.22 0.22 {layer=8}
T {2.7 .. 5 V} 1520 628 0 0 0.22 0.22 {layer=8}
T {rg  -  INA gain resistor} 1100 652 0 0 0.22 0.22 {layer=8}
T {2.2k} 1390 652 0 0 0.22 0.22 {layer=8}
T {0.5k .. 10k} 1520 652 0 0 0.22 0.22 {layer=8}
T {rf, cc, rbias} 1100 676 0 0 0.22 0.22 {layer=8}
T {10k, 1u, 1M} 1390 676 0 0 0.22 0.22 {layer=8}
T {fixed} 1520 676 0 0 0.22 0.22 {layer=8}
T {PROCESS AND SENSOR} 1100 700 0 0 0.24 0.24 {}
T {nominal} 1390 700 0 0 0.24 0.24 {}
T {Monte Carlo / corners} 1520 700 0 0 0.24 0.24 {}
T {idss1, idss2  -  JFET IDSS} 1100 724 0 0 0.22 0.22 {layer=8}
T {385u} 1390 724 0 0 0.22 0.22 {layer=8}
T {175u .. 530u} 1520 724 0 0 0.22 0.22 {layer=8}
T {vto1, vto2  -  pinch-off} 1100 748 0 0 0.22 0.22 {layer=8}
T {-1.1 V} 1390 748 0 0 0.22 0.22 {layer=8}
T {-1.2 .. -0.8 V} 1520 748 0 0 0.22 0.22 {layer=8}
T {cpz  -  piezo capacitance} 1100 772 0 0 0.22 0.22 {layer=8}
T {1n} 1390 772 0 0 0.22 0.22 {layer=8}
T {+/-20 %} 1520 772 0 0 0.22 0.22 {layer=8}
N 120 -200 200 -200 {}
N 200 -200 240 -200 {}
N 240 -200 320 -200 {}
N 120 -200 120 -180 {}
N 120 -120 120 -75 {}
N 120 -75 120 -30 {}
N 120 30 120 230 {}
N 120 230 200 230 {}
N 200 230 240 230 {}
N 240 230 320 230 {}
N 200 -200 200 70 {}
N 200 130 200 230 {}
N 360 -260 360 -250 {}
N 360 -250 360 -230 {}
N 360 -170 360 -150 {}
N 360 170 360 190 {}
N 360 190 360 200 {}
N 360 260 360 280 {}
N 360 -250 380 -250 {}
N 380 -250 460 -250 {}
N 520 -250 550 -250 {}
N 550 -250 635 -250 {}
N 635 -250 660 -250 {}
N 360 190 380 190 {}
N 380 190 460 190 {}
N 520 190 550 190 {}
N 550 190 635 190 {}
N 635 190 660 190 {}
N 660 -210 640 -210 {}
N 640 -210 640 -150 {}
N 780 -230 820 -230 {}
N 820 -230 820 -220 {}
N 820 -160 820 -150 {}
N 820 -150 720 -150 {}
N 720 -150 640 -150 {}
N 640 -150 640 -50 {}
N 640 10 640 110 {}
N 640 110 640 150 {}
N 640 150 660 150 {}
N 640 110 720 110 {}
N 720 110 820 110 {}
N 780 170 820 170 {}
N 820 -230 870 -230 {}
N 870 -230 920 -230 {}
N 920 -230 920 -50 {}
N 980 -50 1000 -50 {}
N 1000 -50 1020 -50 {}
N 1000 -50 1000 -120 {}
N 1000 -120 1030 -120 {}
N 1090 -120 1170 -120 {}
N 1170 -120 1170 -30 {}
N 1140 -30 1170 -30 {}
N 1170 -30 1220 -30 {}
N 820 170 870 170 {}
N 870 170 920 170 {}
N 920 170 920 60 {}
N 980 60 1000 60 {}
N 1000 60 1000 -10 {}
N 1000 -10 1020 -10 {}
N 1000 60 1000 90 {}
N 1100 400 1100 415 {}
N 1100 415 1100 430 {}
N 1020 415 1100 415 {}
N 1020 415 1020 430 {}
N 1100 415 1140 415 {}
N 1140 415 1180 415 {}
N 1300 435 1320 435 {}
N 1320 435 1320 485 {}
N 1320 485 1170 485 {}
N 1170 485 1170 455 {}
N 1170 455 1180 455 {}
N 1320 435 1350 435 {}
C {lab_wire.sym} 240 -200 0 0 {name=w_PZ_P lab=PZ_P}
C {cap_v.sym} 120 -150 0 0 {name=CPZ value=\{cpz\} nom=1n}
C {lab_wire.sym} 120 -75 0 0 {name=w_PZ_INT lab=PZ_INT}
C {vsrc.sym} 120 0 0 0 {name=VPZ value="DC 0 AC 1" nom="piezo EMF"}
C {lab_wire.sym} 240 230 0 0 {name=w_PZ_N lab=PZ_N}
C {res_v.sym} 200 100 0 0 {name=RPZ value=\{rpz\} nom=10G}
C {jfe2325.sym} 340 -200 0 0 {name=J1 idss=\{idss1\} vto=\{vto1\} kf=\{kf\}}
C {res_v.sym} 360 -290 0 0 {name=RD1 value=\{rd\} nom=2.2k}
C {vdd.sym} 360 -320 0 0 {lab=VCC}
C {gnd.sym} 360 -150 0 0 {lab=0}
C {jfe2325.sym} 340 230 0 0 {name=J2 idss=\{idss2\} vto=\{vto2\} kf=\{kf\}}
C {res_v.sym} 360 140 0 0 {name=RD2 value=\{rd\} nom=2.2k}
C {vdd.sym} 360 110 0 0 {lab=VCC}
C {gnd.sym} 360 280 0 0 {lab=0}
C {lab_wire.sym} 380 -250 0 0 {name=w_D1 lab=D1}
C {cap_h.sym} 490 -250 0 0 {name=C1 value=\{cc\} nom=1u}
C {lab_wire.sym} 635 -250 0 0 {name=w_A1 lab=A1}
C {res_v.sym} 550 -280 0 0 {name=RB1 value=\{rbias\} nom=1M}
C {lab_pin.sym} 550 -310 0 0 {name=l1 lab=VREF}
C {lab_wire.sym} 380 190 0 0 {name=w_D2 lab=D2}
C {cap_h.sym} 490 190 0 0 {name=C2 value=\{cc\} nom=1u}
C {lab_wire.sym} 635 190 0 0 {name=w_A2 lab=A2}
C {res_v.sym} 550 220 0 0 {name=RB2 value=\{rbias\} nom=1M}
C {lab_pin.sym} 550 250 0 0 {name=l2 lab=VREF}
C {opamp.sym} 720 -230 0 0 {name=U1 model=OPAMP_GENERIC}
C {res_v.sym} 820 -190 0 0 {name=RF1 value=\{rf\} nom=10k}
C {lab_wire.sym} 720 -150 0 0 {name=w_FB1 lab=FB1}
C {res_v.sym} 640 -20 0 0 {name=RG value=\{rg\} nom=2.2k}
C {opamp_inv.sym} 720 170 0 0 {name=U2 model=OPAMP_GENERIC}
C {lab_wire.sym} 720 110 0 0 {name=w_FB2 lab=FB2}
C {res_v.sym} 820 140 0 0 {name=RF2 value=\{rf\} nom=10k}
C {opamp_inv.sym} 1080 -30 0 0 {name=U3 model=OPAMP_GENERIC}
C {lab_wire.sym} 870 -230 0 0 {name=w_O1 lab=O1}
C {res_h.sym} 950 -50 0 0 {name=R3 value=10k nom=""}
C {lab_wire.sym} 1000 -50 0 0 {name=w_DN lab=DN}
C {res_h.sym} 1060 -120 0 0 {name=R4 value=10k nom=""}
C {lab_pin.sym} 1220 -30 0 1 {name=l3 lab=OUT}
C {lab_wire.sym} 870 170 0 0 {name=w_O2 lab=O2}
C {res_h.sym} 950 60 0 0 {name=R5 value=10k nom=""}
C {lab_wire.sym} 1000 60 0 0 {name=w_DP lab=DP}
C {res_v.sym} 1000 120 0 0 {name=R6 value=10k nom=""}
C {lab_pin.sym} 1000 150 0 0 {name=l4 lab=VREF}
C {vdd.sym} 1100 340 0 0 {lab=VCC}
C {res_v.sym} 1100 370 0 0 {name=RV1 value=100k nom=""}
C {res_v.sym} 1100 460 0 0 {name=RV2 value=100k nom=""}
C {gnd.sym} 1100 490 0 0 {lab=0}
C {cap_v.sym} 1020 460 0 0 {name=CV value=10u}
C {gnd.sym} 1020 490 0 0 {lab=0}
C {opamp.sym} 1240 435 0 0 {name=U4 model=OPAMP_GENERIC}
C {lab_wire.sym} 1140 415 0 0 {name=w_VREF_DIV lab=VREF_DIV}
C {lab_pin.sym} 1350 435 0 1 {name=l5 lab=VREF}
C {vdd.sym} 1420 430 0 0 {lab=VCC}
C {cap_v.sym} 1420 460 0 0 {name=CVCC value=10u}
C {gnd.sym} 1420 490 0 0 {lab=0}
