# SPEC.md: ambiguities, gaps and forced assumptions

What this rebuild had to decide that SPEC.md does not settle, and what it chose.
Each choice is also marked `ASSUMPTION` where it lives in the code. Items that most
change the results come first.

## Contradictions and ambiguities

1. **Battery-powered, but ±18 V.** The first line says battery-powered; Fixed says
   ±18 V. The rebuild uses ±18 V as fixed. The designs draw roughly 100 to 140 mW
   (the op amps' quiescent current alone is about 115 mW at ±18 V), which is a lot for a
   battery. If battery life matters, SPEC needs a power limit or a lower rail.
2. **"No gate resistor" leaves the gate DC level to leakage.** With nothing from the
   gates to ground, each gate settles where the JFET's own drain-gate leakage balances
   gate-source conduction. At −40 °C the gates sit about +0.33 V above the sources, near
   forward conduction. That is how the circuit behaves as specified, but it makes the
   rest point depend on a leakage current the datasheet only bounds. In the simulator the
   leak comes from the vendor model's own drain-gate switch; the AC decks hold the gate
   DC with a 1e12 H inductor and the transient decks with 1 TΩ (both open circuits at
   audio). SPEC should say whether a bias path of some kind is allowed.
3. **Which op-amp output the stability requirement covers.** The circuit has two op-amp
   loops (A, the differential stage that drives the output, and B, the unity inverter in
   the feedback). Phase and gain margin are required on both, at 10 pF and at 1 nF on the
   output. Loop B usually sets the margin.
4. **"Passband peaking"** has no band. Judged as the largest rise above the 1 kHz gain
   anywhere from 1 Hz to 30 MHz, at both load extremes (stricter than the audio band, so
   it also catches a resonance above 20 kHz).
5. **"Clean input swing"** has no definition. Taken as the largest 1 kHz input (V rms at
   the piezo) with THD ≤ 0.01 %, found by sweep and log bisection.
6. **"Within 0.1 V of rest" (start-up) and "recovery".** Rest is the DC operating point at
   the output. Recovery is the time from the end of the burst until the output stays
   within 0.1 V of rest (SPEC gives no recovery criterion; the start-up one is reused).
7. **Overload burst length** is not given. Used 5 ms (100 cycles) at 20 kHz, 2× clean swing,
   from rest.
8. **Step size and edge** for overshoot are not given. Used a 10 mV step at the piezo
   (about 0.1 V out, small-signal) with a 100 ns edge, at both load extremes.
9. **THD load.** SPEC gives loads only for stability. THD, swing and noise use 100 pF.
10. **Pinch-off sign.** SPEC writes −0.8 to −1.2 V (n-channel convention); the model's VTO
    is set to the matching value.
11. **"Hum via 1 pF to each terminal"**: a 1 V, 60 Hz source through 1 pF to each piezo
    terminal, in phase; the objective is the output at 60 Hz divided by the gain
    (input-referred). It varies about 300× across corners because it depends on the
    gates' leakage impedance.

## Gaps the rebuild had to fill

12. **Absolute JFET VDS limit.** SPEC has none. Added a safety constraint, VDS ≤ 30 V.
13. **Tolerance classes.** "1 % or better where thin film is needed": the gain-setting and
    balance resistors (RS, RF, RD, RI) are taken as 0.1 % thin film; RZ 1 %; other
    resistors 5 %; C0G 5 %, film 10 %, electrolytic 20 %.
14. **Buildable values.** Resistors E96 (thin film) or E24; C0G E12, film E6, electrolytic
    10/22/47 µF. The search picks RF and RX through ratios to RS and RY, then rounds to the
    nearest buildable value.
15. **Monte Carlo distributions.** SPEC gives ranges as ±3σ: all normal, truncated at the
    range; temperature uniform −40 to 70 °C; board parasitics one scale factor, uniform
    0.5 to 1.5. Monte Carlo seed 777, LHS.
16. **Board parasitics** (SPEC says only "board parasitics"): supply 200 nH and 0.3 Ω, rail
    decoupling 10 µF electrolytic (ESR 1 Ω, ESL 5 nH) and 100 nF ceramic (0.03 Ω, 1 nH)
    per rail, 0.3 pF per pad, 5 nH per feedback trace, film capacitor ESR 0.05 Ω and ESL
    10 nH, 20 nH to the load.
17. **Corners for the optimizer.** The optimizer runs 5 corners (typical plus the four
    temperature × IDSS × pinch-off × mismatch extremes that bound the margins, bias and
    hum). Verification runs all 33.
18. **Start-up conditions.** The rails come up at once (the op-amp model will not run
    through a supply ramp from 0 V); every circuit capacitor starts discharged.
19. **BC84x models** (named in the repo's model list) were not available and are not used;
    the circuit needs no discrete BJTs.

## Simulator choices that could change results

20. **OPBEH behavioural op amp where the vendor model clips.** The OPA1692 model drives its
    output past the ±18 V rails (−20.3 / +20.5 V) when overdriven and stalls ngspice. The
    overload burst and the clipped end of the swing sweep use a behavioural model
    (120 dB, 10 MHz, 21 V/µs, clips at ±17.9 V, 10 Ω out), checked against the vendor model
    below clipping (burst error 0.98 %).
21. **Integration.** Gear (order 2) for every transient; one automatic retry with 1 fF from
    every node to ground when a transient stops on "timestep too small".
22. **Convergence aids.** gmin 1e-14, rshunt 1e15 Ω.
23. **Rest-point check.** Every deck re-solves the rest point and must agree with the AC
    decks within 10 mV or 2 % of the node voltage; a disagreement fails the design.
24. **Run limits.** A run that does not finish counts as a failure. Start-up runs are cut
    at 60 s, recovery runs at 120 s, THD runs at 90 s and every other run at 120 s;
    passing designs finish them in seconds.
25. **Solver fallback.** ngspice's KLU solver has no noise analysis, and a few decks fail
    under one solver but run under the other. Noise decks always use the sparse solver,
    and any other deck that fails is run once more with the other solver. Before this fix
    the search counted such designs as failures, which can only have left good designs out;
    in verification it failed 3 of design A's 100 Monte Carlo samples, which pass after it.
26. **Corners for the optimizer, effect.** The 5-corner worst case under-states the 33-corner
    worst case: design A's noise is 1.45 µV over 5 corners and 2.03 µV over 33, its power
    144 mW and 154 mW. The frontier is ranked on the 5-corner figures; RESULTS.md gives
    both.
27. **Tools.** ngspice 42 (KLU), Dakota 6.16 (MOGA, seed 4242; LHS, seed 777), Python 3 with
    numpy and scipy.
