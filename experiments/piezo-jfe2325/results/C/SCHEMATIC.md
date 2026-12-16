# Schematic: design C

Checked against the simulated netlist by scripts/schematic.py: every part below is in
sims/circuit.netlist() for this design between the nodes shown, with this value, and the
netlist has no design part that is not shown. Resistor values in ohms.

```
                 +18 V (VCC)
                    |
                   RX 3.3k
                    |
  VX ---+-----------+------------------+
        |           |                  |
       RY 2.2k     RD1 2.21k           RD2 2.21k
        |           |                  |
       GND          D1 --CIN1 100nF--> AP (op amp A +)     AP --RZ1 680k-- GND,  AP --CC1 47pF-- GND
  VX --CX 10uF-- GND |                 D2 --CIN2 100nF--> AM (op amp A -)
                    |                  |                  AM --RZ2 680k-- AO,   AM --CC2 47pF-- AO
  piezo (~1 nF) +--G1   J1         J2   G2--+ piezo -      op amp A: OPA1692, AP/AM in, AO out
  floating,     |   (JFE2325 pair)          |
  between G1/G2 CG1 120pF   S1     S2      CG2 120pF         AO --RI1 523-- BM --RI2 523-- BO
                |    |      |               |                  (CB none across RI2)
               GND  RS1 23.7 RS2 23.7       GND           op amp B: OPA1692, BP (+, RBP 262 to GND),
                     |      |                                BM (-), BO out: unity inverter of AO
                     +--T---+
                        |                                 BO --RF1 442--> S1    AO --RF2 442--> S2
                       RT 1M
                        |                                 AO --RISO 150--> OUT (to the load)
                     -18 V (VEE)
  Supplies: +-18 V, each rail decoupled by 10 uF electrolytic + 100 nF ceramic at the op amps.
  No gate resistor: each gate's DC level is set by the JFET's own drain-gate leakage.
```

| Part | Value | Between | What it does |
|---|---|---|---|
| RX | 3.3kohm | VCC - VX | drain rail divider, top |
| RY | 2.2kohm | VX - 0 | drain rail divider, bottom |
| CX | 10uF | VX - 0 | drain rail decoupling (electrolytic) |
| RD1 | 2.21kohm | VX - D1 | drain load, J1 |
| RD2 | 2.21kohm | VX - D2 | drain load, J2 |
| RS1 | 23.7ohm | S1 - T | source resistor, J1 |
| RS2 | 23.7ohm | S2 - T | source resistor, J2 |
| RT | 1Mohm | T - VEE | tail to -18 V |
| CIN1 | 100nF | D1 - AP | drain J1 to op amp A (+), film |
| CIN2 | 100nF | D2 - AM | drain J2 to op amp A (-), film |
| RZ1 | 680kohm | AP - 0 | op amp A (+) to ground |
| CC1 | 47pF | AP - 0 | op amp A (+) to ground, C0G |
| RZ2 | 680kohm | AM - AO | op amp A feedback |
| CC2 | 47pF | AM - AO | op amp A feedback, C0G |
| RI1 | 523ohm | AO - BM | inverter input |
| RI2 | 523ohm | BM - BO | inverter feedback |
| RBP | 262ohm | BP - 0 | inverter (+) bias |
| RF1 | 442ohm | BO - S1 | feedback, inverted output to source J1 |
| RF2 | 442ohm | AO - S2 | feedback, output to source J2 |
| RISO | 150ohm | AO - OUT | output isolation |
| CG1 | 120pF | G1 - 0 | gate J1 to ground, C0G |
| CG2 | 120pF | G2 - 0 | gate J2 to ground, C0G |
| XJ1, XJ2 | JFE2325 (one dual) | G, S, D as drawn | input pair, no gate resistor |
| XUA, XUB | OPA1692 (one dual) | as drawn | A: differential transimpedance; B: unity inverter |

Tolerance classes (assumptions): rs 0.1 %, rf 0.1 %, rd 0.1 %, ri 0.1 %, rz 1 %, rt 5 %, riso 5 %, rx 5 %, ry 5 %, cin 10 %, cc 5 %, cg 5 %, cb 5 %, cx 20 %.
