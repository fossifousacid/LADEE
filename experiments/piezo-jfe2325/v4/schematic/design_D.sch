v {xschem version=3.4.4 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
L 3 15 -400 235 -400 {dash=6}
L 3 235 -400 235 110 {dash=6}
L 3 235 110 15 110 {dash=6}
L 3 15 110 15 -400 {dash=6}
L 3 240 -490 395 -490 {dash=6}
L 3 395 -490 395 20 {dash=6}
L 3 395 20 240 20 {dash=6}
L 3 240 20 240 -490 {dash=6}
L 3 250 30 430 30 {dash=6}
L 3 430 30 430 250 {dash=6}
L 3 430 250 250 250 {dash=6}
L 3 250 250 250 30 {dash=6}
L 3 410 -490 820 -490 {dash=6}
L 3 820 -490 820 -190 {dash=6}
L 3 820 -190 410 -190 {dash=6}
L 3 410 -190 410 -490 {dash=6}
L 3 410 -150 760 -150 {dash=6}
L 3 760 -150 760 90 {dash=6}
L 3 760 90 410 90 {dash=6}
L 3 410 90 410 -150 {dash=6}
L 3 860 -400 1080 -400 {dash=6}
L 3 1080 -400 1080 -230 {dash=6}
L 3 1080 -230 860 -230 {dash=6}
L 3 860 -230 860 -400 {dash=6}
L 3 860 -190 1080 -190 {dash=6}
L 3 1080 -190 1080 60 {dash=6}
L 3 1080 60 860 60 {dash=6}
L 3 860 60 860 -190 {dash=6}
T {1  PIEZO SENSOR (floating)} 64 -440 0 0 0.3 0.3 {}
T {model, not a board part} 64 -418 0 0 0.2 0.2 {layer=8}
T {cold end: strays only} 64 88 0 0 0.2 0.2 {layer=8}
T {2  JFETs + CASCODE} 244 -530 0 0 0.3 0.3 {}
T {no RG: gate self-biases} 244 -508 0 0 0.2 0.2 {layer=8}
T {J2: 2nd channel, in parallel} 256 40 0 0 0.2 0.2 {layer=8}
T {with J1 (same G, S, DJ)} 256 58 0 0 0.2 0.2 {layer=8}
T {3  OP AMP HOLDS D AT AC GROUND} 414 -530 0 0 0.3 0.3 {}
T {drain current -> output voltage} 414 -508 0 0 0.2 0.2 {layer=8}
T {4  FEEDBACK   gain = 1 + RF / RS1} 414 -180 0 0 0.25 0.25 {}
T {5  DECOUPLING   +/-18 V} 864 -440 0 0 0.25 0.25 {}
T {6  CASCODE BASE   VB = vcasc} 864 -220 0 0 0.25 0.25 {}
T {DESIGN D (widest swing)  -  JFE2325 + BC848B cascode + OPA1692, +/-18 V, no gate resistor} 60 -700 0 0 0.55 0.55 {}
T {Signal flows left to right.   OUT = (1 + RF/RS1) * (V(G) - V(PZC) share)  =  10 x (20 dB).   Values shown: Pareto point D = Dakota run 4, eval 754: 1.54 uV noise, 44.5 mW, 959 mV swing.} 60 -655 0 0 0.26 0.26 {}
T {NOTES} 60 300 0 0 0.3 0.3 {}
T {1. No gate resistor (the JFE2325's point): the gate floats and settles where its leakage in equals its} 60 326 0 0 0.25 0.25 {}
T {   source-gate diode current out. The JFETs therefore run near IDSS; RD and the cascode keep them in saturation.} 60 352 0 0 0.25 0.25 {}
T {2. The piezo floats: its cold end PZC touches nothing on the board; CCOLD/RCOLD are the assumed strays to the enclosure.} 60 378 0 0 0.25 0.25 {}
T {3. QC (common base) holds the JFET drain DJ about 0.7 V below VB = vcasc, so the drain-gate voltage stays low at} 60 404 0 0 0.25 0.25 {}
T {   every corner. That keeps the gate leakage (and its shot noise) small at 70 C.} 60 430 0 0 0.25 0.25 {}
T {4. CD carries the drain signal current into U1, whose IN- is a virtual ground: D does not swing. RDC sets U1's DC point.} 60 456 0 0 0.25 0.25 {}
T {5. RF goes straight to the sources (no blocking caps); RS1 carries the JFET current. Largest coupling cap: CD.} 60 482 0 0 0.25 0.25 {}
T {6. U1 power pins go to VP and VN (+18 V / -18 V). Supplies and the piezo EMF are in the testbench.} 60 508 0 0 0.25 0.25 {}
T {7. Black values are one frontier design; grey \{names\} are what Dakota varies. Netlist: built by v4/sim/run_sim4.py,} 60 534 0 0 0.25 0.25 {}
T {   same net names; v4/schematic/check_netlist_match.py proves the drawing and the simulated netlist agree.} 60 560 0 0 0.25 0.25 {}
T {DESIGN PARAMETERS} 1180 300 0 0 0.24 0.24 {}
T {this design} 1560 300 0 0 0.24 0.24 {}
T {Dakota range} 1710 300 0 0 0.24 0.24 {}
T {vs  -  split supply +/-} 1180 324 0 0 0.22 0.22 {layer=8}
T {18 V} 1560 324 0 0 0.22 0.22 {layer=8}
T {fixed (yours)} 1710 324 0 0 0.22 0.22 {layer=8}
T {n_jfet  -  channels in parallel} 1180 348 0 0 0.22 0.22 {layer=8}
T {2} 1560 348 0 0 0.22 0.22 {layer=8}
T {1 or 2} 1710 348 0 0 0.22 0.22 {layer=8}
T {rd  -  drain resistor} 1180 372 0 0 0.22 0.22 {layer=8}
T {10.6k} 1560 372 0 0 0.22 0.22 {layer=8}
T {1k .. 40k} 1710 372 0 0 0.22 0.22 {layer=8}
T {vcasc  -  cascode base voltage} 1180 396 0 0 0.22 0.22 {layer=8}
T {6.43 V} 1560 396 0 0 0.22 0.22 {layer=8}
T {2 .. 8 V} 1710 396 0 0 0.22 0.22 {layer=8}
T {rs1  -  feedback shunt} 1180 420 0 0 0.22 0.22 {layer=8}
T {2.68k} 1560 420 0 0 0.22 0.22 {layer=8}
T {5 .. 3.2k} 1710 420 0 0 0.22 0.22 {layer=8}
T {rf  -  feedback, = 9 x rs1} 1180 444 0 0 0.22 0.22 {layer=8}
T {24.1k} 1560 444 0 0 0.22 0.22 {layer=8}
T {(gain 10)} 1710 444 0 0 0.22 0.22 {layer=8}
T {cc  -  loop compensation} 1180 468 0 0 0.22 0.22 {layer=8}
T {72.6p} 1560 468 0 0 0.22 0.22 {layer=8}
T {5p .. 220p} 1710 468 0 0 0.22 0.22 {layer=8}
T {rdc  -  op-amp DC feedback} 1180 492 0 0 0.22 0.22 {layer=8}
T {1.85M} 1560 492 0 0 0.22 0.22 {layer=8}
T {5k .. 3.2M} 1710 492 0 0 0.22 0.22 {layer=8}
T {cd  -  drain coupling, from f_cd and RD} 1180 516 0 0 0.22 0.22 {layer=8}
T {375n} 1560 516 0 0 0.22 0.22 {layer=8}
T {f_cd 0.1 .. 63 Hz} 1710 516 0 0 0.22 0.22 {layer=8}
T {riso  -  output isolation} 1180 540 0 0 0.22 0.22 {layer=8}
T {49.9} 1560 540 0 0 0.22 0.22 {layer=8}
T {fixed} 1710 540 0 0 0.22 0.22 {layer=8}
T {PROCESS AND SENSOR} 1180 564 0 0 0.24 0.24 {}
T {nominal} 1560 564 0 0 0.24 0.24 {}
T {corners / Monte Carlo} 1710 564 0 0 0.24 0.24 {}
T {beta1/2, vto1/2  -  JFET (your model)} 1180 588 0 0 0.22 0.22 {layer=8}
T {308u, -1.1} 1560 588 0 0 0.22 0.22 {layer=8}
T {IDSS 220u .. 500u} 1710 588 0 0 0.22 0.22 {layer=8}
T {cpz  -  piezo capacitance} 1180 612 0 0 0.22 0.22 {layer=8}
T {1n} 1560 612 0 0 0.22 0.22 {layer=8}
T {+/-20 %} 1710 612 0 0 0.22 0.22 {layer=8}
T {c_cold, r_cold  -  cold-end strays} 1180 636 0 0 0.22 0.22 {layer=8}
T {50p, 1T} 1560 636 0 0 0.22 0.22 {layer=8}
T {10p .. 200p (MC)} 1710 636 0 0 0.22 0.22 {layer=8}
N 100 -90 100 -230 {}
N 100 -230 140 -230 {}
N 140 -230 140 -320 {}
N 200 -230 200 -320 {}
N 200 -230 310 -230 {}
N 100 -30 100 0 {}
N 80 0 100 0 {}
N 100 0 200 0 {}
N 350 -260 350 -300 {}
N 310 -330 280 -330 {}
N 350 -360 350 -400 {}
N 350 -200 350 -100 {}
N 350 -100 350 -70 {}
N 280 150 310 150 {}
N 350 120 350 100 {}
N 350 100 380 100 {}
N 350 180 350 200 {}
N 350 200 380 200 {}
N 350 -380 400 -380 {}
N 400 -380 400 -280 {}
N 400 -280 420 -280 {}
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
N 670 -260 700 -260 {}
N 760 -260 790 -260 {}
N 350 -100 590 -100 {}
N 650 -100 670 -100 {}
N 670 -100 670 -260 {}
N 900 -330 900 -350 {}
N 900 -350 920 -350 {}
N 1000 -330 1000 -350 {}
N 1000 -350 1020 -350 {}
N 900 -80 900 -50 {}
N 900 -50 960 -50 {}
N 960 -50 1000 -50 {}
N 960 -50 960 -40 {}
N 1000 -50 1040 -50 {}
N 1040 -50 1040 -40 {}
C {vsrc.sym} 100 -60 0 0 {name=VPZ value="DC 0 AC 1" nom="piezo EMF"}
C {lab_wire.sym} 100 -150 0 0 {name=w_PZ1 lab=PZ}
C {cap_h.sym} 170 -230 0 0 {name=CPZ value=\{cpz\} nom=1n}
C {res_h.sym} 170 -320 0 0 {name=RPZ value=\{rpz\} nom=1T}
C {lab_wire.sym} 255 -230 0 0 {name=w_G4 lab=G}
C {lab_wire.sym} 150 0 0 0 {name=w_PZC5 lab=PZC}
C {cap_v.sym} 80 30 0 0 {name=CCOLD value=\{c_cold\} nom=50p}
C {gnd.sym} 80 60 0 0 {lab=0}
C {res_v.sym} 200 30 0 0 {name=RCOLD value=\{r_cold\} nom=1T}
C {gnd.sym} 200 60 0 0 {lab=0}
C {jfe2325p.sym} 330 -230 0 0 {name=J1 beta=\{beta1\} vto=\{vto1\}}
C {lab_wire.sym} 350 -280 0 0 {name=w_DJ11 lab=DJ}
C {bc848_x.sym} 330 -330 0 0 {name=QC model=BC848B_Q part="BC848B (Nexperia)"}
C {lab_pin.sym} 280 -330 0 0 {name=p13 lab=VB}
C {lab_wire.sym} 350 -380 0 0 {name=w_D14 lab=D}
C {res_v.sym} 350 -430 0 0 {name=RD value=\{rd\} nom=10.6k}
C {lab_pin.sym} 350 -460 0 0 {name=p16 lab=VP}
C {lab_wire.sym} 350 -150 0 0 {name=w_S17 lab=S}
C {res_v.sym} 350 -40 0 0 {name=RS1 value=\{rs1\} nom=2.68k}
C {gnd.sym} 350 -10 0 0 {lab=0}
C {jfe2325p.sym} 330 150 0 0 {name=J2 beta=\{beta2\} vto=\{vto2\}}
C {lab_pin.sym} 280 150 0 0 {name=p21 lab=G}
C {lab_pin.sym} 380 100 0 1 {name=p22 lab=DJ}
C {lab_pin.sym} 380 200 0 1 {name=p23 lab=S}
C {cap_h.sym} 450 -280 0 0 {name=CD value=\{cd\} nom=375n}
C {lab_wire.sym} 500 -280 0 0 {name=w_INN25 lab=INN}
C {opamp_inv.sym} 580 -260 0 0 {name=U1 model=OPAMP_OPA1692 part="OPA1692 (one half)"}
C {gnd.sym} 500 -215 0 0 {lab=0}
C {res_h.sym} 580 -370 0 0 {name=RDC value=\{rdc\} nom=1.85M}
C {cap_h.sym} 580 -450 0 0 {name=CC value=\{cc\} nom=72.6p}
C {lab_wire.sym} 685 -260 0 0 {name=w_OUT30 lab=OUT}
C {res_h.sym} 730 -260 0 0 {name=RISO value=\{riso\} nom=49.9}
C {lab_pin.sym} 790 -260 0 1 {name=p32 lab=OUTX}
C {lab_wire.sym} 470 -100 0 0 {name=w_S33 lab=S}
C {res_h.sym} 620 -100 0 0 {name=RF value=\{rf\} nom=24.1k}
C {cap_v.sym} 900 -300 0 0 {name=CVP value=10u}
C {lab_pin.sym} 920 -350 0 1 {name=p36 lab=VP}
C {gnd.sym} 900 -270 0 0 {lab=0}
C {cap_v.sym} 1000 -300 0 0 {name=CVN value=10u}
C {lab_pin.sym} 1020 -350 0 1 {name=p39 lab=VN}
C {gnd.sym} 1000 -270 0 0 {lab=0}
C {res_v.sym} 900 -110 0 0 {name=RB1 value=\{1e5*(vs-vcasc)/vcasc\} nom=180k}
C {lab_pin.sym} 900 -140 0 0 {name=p42 lab=VP}
C {lab_wire.sym} 930 -50 0 0 {name=w_VB43 lab=VB}
C {res_v.sym} 960 -10 0 0 {name=RB2 value=100k}
C {gnd.sym} 960 20 0 0 {lab=0}
C {cap_v.sym} 1040 -10 0 0 {name=CB value=10u}
C {gnd.sym} 1040 20 0 0 {lab=0}
