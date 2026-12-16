# v3: battery front end, JFE2325 + OPA1692 at ±18 V, Pareto frontier

v1 and v2 are unchanged in the folders above. v3 answers:

1. "this is also a battery powered application so that level of current consumption is
   unacceptable" (v2 drew about 100 mW).
2. "probably worth looking into how they should be biased because 2 mA is way more than is necessary"
3. "1692 or cousins might be more appropriate" (your TINA-TI model), at ±18 V.
4. "I want to look at the pareto frontier, then decide" and "dakota should be used to find those limits."

**No design is picked here.** The frontier, a table of four example points and a map of where
each limit falls are below, for you to choose from.

Start with **`docs/frontier.png`**, then **`docs/limits_map.png`**. The schematic is
**`schematic/t3_lowpower.pdf`** (also `.svg`, `.png`), drawn with point B's values as an example.

## What the frontier says

| point | what it is | JFETs | RB | RD | RS1 / RF | noise, worst corner | power, worst corner | clean input swing, worst corner | THD 50 mV / 300 mV |
|---|---|---|---|---|---|---|---|---|---|
| A | lowest noise: 2 JFET channels, swing over 1 V rms | 2 | 430 | 15k | 51 / 430 | 0.571 µV | 37.9 mW | 1.23 V rms | 0.0002 % / 0.0035 % |
| B | lowest noise with 1 JFET channel, swing over 1 V rms | 1 | 390 | 36k | 51 / 390 | 0.775 µV | 30.4 mW | 1.32 V rms | 0.00012 % / 0.0039 % |
| C | lowest power that stays under 1 µV | 1 | 11k | 39k | 9.1 / 82 | 0.991 µV | 27.7 mW | 0.30 V rms | 0.00083 % / 0.012 % |
| D | lowest power of all (the floor) | 1 | 30k | 39k | 300 / 2.7k | 2.15 µV | 27.1 mW | 1.28 V rms | 0.0015 % / 0.020 % |

All four: RG per `docs/frontier_points.json` (10G, 10G, 3.9G, 680M), gain 19.7 to 20.4 dB,
values rounded to E24 (resistors) and E12 (CC, RDC), then re-simulated at all three corners.
Every one meets every limit after rounding. Noise is unweighted, 20 Hz to 20 kHz, referred to the
piezo EMF, as in v2. Power is from ±18 V.

1. **The op amp sets the floor.** The OPA1692 model draws 0.65 mA per rail, which is 23.4 mW at
   ±18 V before any JFET current. The JFETs add 18 V × their current: 14 mW for A, 6 mW for B,
   4 mW for C, 3 mW for D. So the whole frontier sits between 27 and 38 mW.
2. **Swing is almost free in noise.** Designs with RS1 near 9 Ω (RF about 80 Ω) clip at about
   0.3 V rms in, because the op amp current-limits into the low feedback load, the same as v2.
   With RF + RS1 above about 400 Ω the swing reaches the op amp's voltage limit, about 1.25 V rms
   in at a gain of 10. For two JFETs that costs 0.02 µV (0.3 dB): 0.551 µV at 0.27 V rms
   against 0.571 µV at 1.28 V rms in Dakota's own results.
3. **Below about 30 mW, noise rises fast.** Starving the JFETs from B to D saves 3.3 mW and costs
   8.9 dB of noise.

## The limits Dakota found (`docs/limits_map.png`)

Every limit was a search variable over a wide range, not a hand choice: source bias RB 32 Ω to
100 kΩ, gate resistor RG 100 MΩ to 32 GΩ, drain resistor RD 2k to 150k, feedback scale RS1 5 Ω to
3.2 kΩ (RF follows for 20 dB), CC 5 to 220 pF, RDC 100k to 3M, one or two JFET channels.
Of 899 designs, 556 meet every limit. The rest fail on: JFET out of saturation (169), THD at
50 mV or 300 mV (95), THD near the claimed maximum swing (47), gain or flatness (32).

- **How low the JFET current goes.** No design that meets every limit runs below 173 µA per
  channel (typical part; IDSS is 385 µA). The JFE2325 has a built-in diode from source to gate.
  Pulling the current down with RB makes VGS more negative, the gate ends up below the source, and
  that diode starts to conduct: about 100 pA at 0.6 × IDSS, 10 nA at 0.45 × IDSS (middle panel).
  Its shot noise lands on the gate's 1 nF source impedance, which is why noise climbs from C to D.
  Below that, the JFET also runs out of drain headroom with the RD values that keep THD in limits.
- **How far RF and RS1 can drop.** Right panel: clean swing follows min(17.75 V, 45 mA × load) / 10,
  with the corner at about 400 Ω of load on the op amp output.
- **THD.** The OPA1692 model has no distortion of its own (THD about 1e-11 % alone), so every THD
  number here comes from the JFETs and the circuit. All four points are at least 5× under the
  0.1 % limit at 300 mV and at least 6× under 0.01 % at 50 mV.

## Monte Carlo of the four points (`docs/mc_frontier.png`)

60 Latin-hypercube samples each, on the simulated spot fleet: JFE2325 IDSS and pinch-off spread,
channel mismatch, piezo capacitance ±20 %, 0 to 70 °C. **None of the 240 samples fails a limit.**

| point | noise, median / max | power, median / max | swing, min | THD at 300 mV, max | VDS margin, min |
|---|---|---|---|---|---|
| A | 0.572 / 0.699 µV | 37.6 / 38.1 mW | 1.22 V rms | 0.0047 % | 4.5 V |
| B | 0.776 / 0.950 µV | 29.7 / 30.4 mW | 1.31 V rms | 0.0053 % | 2.9 V |
| C | 1.00 / 1.18 µV | 27.4 / 28.5 mW | 0.29 V rms | 0.016 % | 3.0 V |
| D | 2.05 / 2.77 µV | 26.7 / 27.7 mW | 0.24 V rms | 0.024 % | 0.64 V |

**The Monte Carlo maximum noise is about 23 % above the corner worst case** (A: 0.70 against
0.57 µV). The three corners (carried over from v2) pair low IDSS with a small pinch-off voltage,
which keeps the transconductance up. The noisiest samples combine low IDSS with a large pinch-off
voltage, which the corners don't cover. The order of the points doesn't change (each sample is the
same part for all four), but take the Monte Carlo maximum as the worst case. D is also fragile:
one low-IDSS sample loses most of its swing (0.24 V rms) because the drain runs out of headroom.

## The circuit (T3)

Same signal path as v2: JFET gates on the piezo, drains through `CD` into the OPA1692's inverting
input (a virtual ground), output fed back through `RF` and `CS` to the sources. Gain is
1 + RF / (RS1 ‖ RB) = 10 (20 dB). New in v3:

- `RG` gate to ground, so the gate has a defined DC path (v2 relied on the piezo's leakage).
- `RB` source to ground: the only DC path out of the sources (self-bias), V(S) = I × RB.
- `CS` (FB to S) and `CG` (in series with RS1) keep the feedback network out of the DC path.
  Without `CG`, the op amp's output offset (its bias current × RDC, 0.15 to 0.3 V in the model)
  drove up to 1 mA of DC through a low RF + RS1, 18 mW from the battery. I found this partway
  through the first Dakota run, added `CG`, and ran the whole study again.

`schematic/check_netlist_match.py` checks that the drawing and `circuit/t3_lowpower.cir` agree
(18 of 18 parts, same nodes).

## Things to know before choosing

- **±18 V and the OPA1692 rating.** 36 V total is the top of the OPA1692's operating range and
  40 V is its absolute maximum, so ±18 V runs at the operating limit with 4 V below the absolute
  maximum.
- **Gate bias depends on the JFET model's leakage.** Your JFE2325 model has a switch from drain to
  gate that leaks into the gate (17 to 94 pA for A and B, up to 5 nA for D at 70 °C). With RG at
  10 GΩ that lifts A and B's gates 0.02 to 0.45 V, close to their source voltage, so the JFETs run
  near IDSS and RB mostly sets the AC shunt. In C and D the gate sits 2 to 6 V up and the
  source-gate diode conducts. The model's header says gate input resistance
  isn't modelled, so check a real part's gate current at your drain voltage before trusting A and
  B's bias. A smaller RG (100 MΩ to 1 GΩ, still in the search range) pins the gate harder at a
  small noise cost; the frontier data has such points.
- **Shot noise of that leakage.** The model's leak element is noiseless in ngspice, so I add its
  shot noise (2qI through the gate impedance) in `sim/run_sim3.py`. The source-gate diode's shot
  noise is simulated by ngspice directly.
- **Large DC-blocking capacitors.** CS and CG are sized for a 1.6 Hz corner and capped at 2.2 mF.
  With RS1 at 51 Ω that is about 2 mF each (drawn as 2.2 mF, the next standard value up; bigger
  only flattens the low end). Electrolytic distortion and leakage aren't modelled.
- **The OPA1692 is a dual.** The model is one amplifier. If the second half is powered and unused,
  it draws its own quiescent current on top of these numbers.
- **Two JFETs for A.** Point A uses both channels of the JFE2325; B, C and D use one.

## How the swing is measured

Each design's maximum clean input swing is estimated from its operating point:
min(op amp limit, JFET drain headroom) / √2, with the op amp limit min(17.75 V, 45 mA × load) /
gain, from my checks of the OPA1692 model at ±18 V (output to ±17.8 V at light load, current
limit about 48 mA). Then the estimate is checked: a transient at 90 % of it, 10 kHz, has to come
out under 0.1 % THD, at every corner. That check is one of Dakota's constraints, so a design whose
swing estimate is optimistic fails it. 47 designs did.

## Dakota on the spot fleet

`dakota/v3_pareto/v3_pareto.in`: MOGA, 3 objectives (worst-corner noise, worst-corner power,
worst-corner swing, maximized), 8 constraints, 899 designs × 3 corners. Wall time 35 minutes on
the simulated spot fleet (`spot/local_fleet.py`, 4 cores here): 36 instances launched, 14
reclaimed with notice and 19 killed without; 34 jobs were picked up again by another instance
after a reclaim, and none were lost (`docs/spot_timeline_pareto.png`). No real cloud instances
were used. The Monte Carlo studies are `dakota/v3_mc_A` to `v3_mc_D`.

Run it again:

```
PZ_SIM=v3 dakota/run_study.sh v3_pareto spotsim
python3 v3/analyze_v3.py frontier          # plots, the four points, writes the v3_mc_* studies
for k in A B C D; do PZ_SIM=v3 dakota/run_study.sh v3_mc_$k spotsim; done
python3 v3/analyze_v3.py report            # Monte Carlo plot and docs/summary.json
cd v3/schematic && python3 make_t3_sch.py && ./render.sh && python3 check_netlist_match.py
```

Dakota is `/opt/dakota/bin/dakota` here; matplotlib needs the `/opt/pzenv` Python.

## Files

| Path | What |
|---|---|
| `circuit/t3_lowpower.cir` | the circuit, with comments on the bias |
| `circuit/opamps.lib`, `jfe2325_param.lib` | OPA1692 wrapper; your JFE2325 model with process spread exposed |
| `../models/vendor/opa1692_ti*.lib` | your TINA-TI model, and the ngspice copy (`T_ABS=-273.15` becomes `noisy=0`) |
| `sim/run_sim3.py`, `tb3.sp`, `tbthd3.sp` | simulator wrapper and testbenches |
| `schematic/` | drawing, generator, render script, netlist check |
| `analyze_v3.py` | frontier, limits map, example points, Monte Carlo report |
| `docs/frontier_points.json` | the four points with every corner's results |
| `docs/pareto_summary.json` | the 161 frontier designs |
