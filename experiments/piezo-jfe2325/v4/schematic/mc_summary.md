# Monte Carlo stability check, designs A to D

24 Latin hypercube samples per design (seed 20261218), the same 24 samples for every design: JFET IDSS/VTO and channel mismatch, piezo capacitance, temperature, op-amp GBW (±30 %), part tolerances and board parasitics (gate, source and drain strays and lead inductance, load on OUT, decoupling ESR/ESL, battery lead). Run by Dakota on one Fly Sprite (8 workers). Each sample stops at its first failed check (fail-fast).

Limits (my choice, not from a datasheet): phase margin ≥ 45°, gain margin ≥ 6 dB, closed-loop LF peak ≤ 1 dB, HF kick ring decay ≤ 0.3, step overshoot ≤ 10 %. Then clipping, overload recovery and start-up.

All four designs: floating piezo, T4b (DC-coupled feedback), BC848B-Q cascode, OPA1692, ±18 V, no gate resistor, RISO 49.9 Ω.

| Design | Pareto point (run 4) | Noise / power / swing | Passed all checks | Why samples failed |
|---|---|---|---|---|
| A balanced | eval 556 | 0.91 µV, 47.5 mW, 747 mV | 15 / 24 | phase margin, only with > 200 pF on OUT |
| B lowest noise | eval 757 | 0.84 µV, 52.4 mW, 393 mV | 0 / 24 | phase margin 35–44° even at 10 pF load |
| C lowest power | eval 137 | 1.19 µV, 31.1 mW, 491 mV | 1 / 24 | 270–580 MHz gate oscillation (15), load C (8) |
| D widest swing | eval 754 | 1.54 µV, 44.5 mW, 959 mV | 0 / 24 | 270–580 MHz gate oscillation (16), load C (8) |

## What drives each failure

1. **Phase margin: the capacitance on OUT.** Phase margin correlates with the load capacitance (par_cl, 10 pF to 1 nF, my assumed range) at r = −0.95 in all four designs; nothing else is above 0.5. A passes every sample with ≤ 155 pF and fails every one with ≥ 200 pF (worst 16° at 863 pF, 44 °C, GBW +25 %).
   - Raising RISO helps. A at RISO 470 Ω: 42.8–48.5° on the nine samples that failed (four still 1–2° under 45°), gain margin ≥ 19 dB.
   - Or keep the next stage close: under about 150 pF, A passes at RISO 49.9 Ω.
2. **B is marginal by design.** Its 15 Ω / 139 Ω feedback network sets the outer-loop crossover near 2.5–3 MHz. More CC (41 → 150 pF) only lifts PM from 37° to 43°, and RISO only helps the heavy-load cases. Gain margin stays ≥ 10 dB and there was no closed-loop peaking, so B rings but does not oscillate; it needs a feedback-network change to meet 45°.
3. **C and D: a real UHF oscillation at the gate.** Both have a large RS1 (1.34 k and 2.68 k), so the JFET source is not held at RF ground. With the gate lead inductance (10–200 nH, my assumed range) and the JFET's own capacitance this is a Colpitts-style oscillator. A and B (RS1 15–92 Ω) never show it.
   - Not a solver artifact: D eval 9 gives the same result with a 4× finer timestep, and over 600 ns the ring grows and settles into a steady 0.67 V rms limit cycle at 500 MHz on the gate.
   - Not the cascode: a 100 Ω base stopper on QC changes nothing.
   - A 22–47 Ω series gate stopper (no DC path, so not a gate resistor) kills it in all six worst C and D samples (decay 0.005–0.10). 47 Ω adds about 0.9 nV/√Hz, small next to C and D's own noise. A 220 pF cap from S to ground also kills it but changes the feedback above ~270 kHz.
4. **B's two loop errors were the simulator, not the circuit.** ngspice could not find the DC operating point (eval 10 and 13). With more DC iterations (itl1 1000, gmin/source stepping 200) both solve: PM 38° and 26°, so both still fail. The fix is now in the testbench; it doesn't change any result that already solved (A eval 8 and 2 are identical).

## Among A's 15 passing samples

Overshoot ≤ 0.11 %, kick decay ≤ 0.15, overload recovery ≤ 0.32 s, start-up settles in ≤ 1.16 s. While clipping, the HF burst on OUT reaches 0.59 V in the worst sample (2 of 15 above 0.5 V); that isn't one of the limits, but worth a look if the next stage is sensitive.

## Nothing here is changed in the designs yet

The schematics show A to D exactly as they were simulated. The gate stopper, a bigger RISO and B's feedback change are suggestions to decide on.
