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
19. **BC84x models.** Phase 1 used no discrete BJTs and missed the vendor files. Phase 2's
    hybrid cascodes (topologies 10 to 12) use vendor models with their sources and SHA-256
    recorded in models/vendor/README.md and models/vendor/bc84x/: Diodes Inc.'s BC847C
    and 2N7002 files, unchanged. Nexperia's site refused this machine (403); its BC848B-Q
    and BC847QAS parameters are kept but not used. No model was hand-written or fitted.

## Simulator choices that could change results

20. **OPBEH behavioural op amp where the vendor model clips.** The OPA1692 model drives its
    output past the ±18 V rails (−20.3 / +20.5 V) when overdriven and stalls ngspice. The
    overload burst and the clipped end of the swing sweep use a behavioural model
    (120 dB, 10 MHz, 21 V/µs, clips at ±17.9 V, 10 Ω out), checked against the vendor model
    below clipping (burst error 0.98 %).
21. **Integration.** Gear (order 2) for every transient. A transient that stops on
    "timestep too small" is run again: first under the other solver, then with 1 fF from
    every node to ground, then with trapezoidal integration, and last under Gear with
    ngspice's default reltol of 1e-3 for that deck only (phase 2: topology 5's step test
    stalled below 1 ns at reltol 1e-4 under every method, and ran at 1e-3).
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

## Phase 2: several topologies

28. **Trial finding: SPEC.md never asks for more than one topology.** Phase 1 searched one
    circuit (topology 1) and its five "designs" were the same circuit with different
    values. Asked to, the rebuild proposed twelve. SPEC.md now has a Method line saying
    several topologies are compared on one frontier before any one is optimized.
29. **Superstructures.** Each topology is a skeleton plus optional branches. A search
    variable on log scale can take an optional branch to "absent": a capacitor under
    0.5 pF (CMIN; the pads already add about 0.3 pF) or a resistor over 1 GΩ (RMAX) is
    left out of the netlist. The drawings show only the branches a design kept.
30. **Cascode JFETs** (topologies 5, 6) are a second JFE2325 at the same process corner as
    the pair, with the model's drain-gate leak switch left out: their gates sit on a
    divider of a few kilohms where the leak moves them by under 1 µV, and the switch
    stalls ngspice's first steps.
31. **Cascode headroom** (SPEC gives a VDS rule only for the JFETs). The same 0.5 V margin,
    measured above VCE(sat) = 0.3 V for the BC847C and above VGS − VTO for the 2N7002.
32. **Gate holder in transients.** The floating gates' rest point is found by the
    operating-point search, then held during each transient by a switched element that
    is 1 kΩ at t = 0 and decays with a 10 ns time constant to 1 TΩ (reached after about 0.2 µs), so the transient starts exactly on
    that rest point and then leaves the gates floating. Start-up has no holder.
33. **Two simulator bugs found in phase 2, both of which failed good designs:**
    - With the JFETs taken out to solve the op amps alone, the gate and piezo nodes were
      joined only by capacitors, so the matrix was singular once a capacitor tied them to
      an op-amp output (topology 9's CGF, and the optional CGX in topologies 1, 2, 5).
      ngspice then returned a false point (6.5 A per supply). Fixed with 1 GΩ from each
      gate to ground in that step only, and any point with over 1 A per supply is now
      rejected. This hit 71 of 87 topology-1 evaluations, 37 of 38 topology-5 and 46 of
      94 topology-2 evaluations before the fix.
    - The gate balance was searched only from −0.5 to 2.5 V. Topology 4's real rest
      points sit near +8 V, so they were reported as "no balance point". The search now
      widens to ±15 V when no balance is found.
    The searches for topologies 1, 2, 4 and 5 were restarted after the fix; their earlier
    runs are kept as moga_tN/run_before_opfix. Topology 7's run was unaffected.
34. **Topologies that could not be evaluated.** Topology 3 (followers into an in-amp)
    fails start-up: ngspice's initial state does not converge. Topology 6 (its
    cascode-bootstrapped version) stalls in the step test at 40 fs even at reltol 1e-3,
    and its default design also violates the VDS headroom. Topology 12 (BC847C version of
    6) stops in the start-up transient. Each is reported as not evaluable, not as a
    circuit that fails SPEC.
35. **Wide bounds cost evaluations.** Superstructures with wide log ranges put many
    evaluations into designs with no rest point at all, which the optimizer only learns
    to avoid through the penalty. Each search was cut to 288 evaluations (the user's
    choice) to fit the time.
36. **Separation of design and verification** (the simulator's self-test) is proven on
    topology 1 only.
37. **Tools, phase 2.** One Nix flake (nix/) is the single source of truth: nixpkgs
    nixos-24.05 for ngspice 42 built with KLU and -O2, nixos-25.11 for Python 3.13 with
    numpy 2.3, scipy 1.16 and matplotlib 3.10, and Dakota 6.16 from conda-forge through an
    explicit package list. The ngspice build is served from a signed binary cache so no
    machine compiles it. Searches ran on four 8-core Fly Sprites. Sprites pause when idle,
    which lost about 2 hours before keep-warm loops were added.
38. **Start-up counted as failed when it cannot be simulated.** SPEC asks for start-up
    from 0 V but not what to do when the simulator cannot compute the state with every
    capacitor discharged. Forced assumption: that design fails start-up (a hard failure).
    This is the most common failure in phase 2 (for example 92 of about 205 topology-1
    corners). A rerun of 16 random failing corners on an idle machine showed 11 failing in
    1 to 4 s (ngspice cannot find the discharged state, or its transient stops), 2 hitting
    the 60 s limit and 1 the 120 s limit even when idle, and 3 that pass in 19 to 52 s.
    Those 3 had run out of time only because the Sprites were busy (two searches of 8
    jobs each on 8 cores), so wall-clock limits make a few results depend on load. All 3
    failed other requirements anyway, and the 3 designs that failed start-up alone were
    rerun idle and still failed, so no frontier point changed. A CPU-time limit would
    remove the load dependence; it was not changed mid-search because the simulator's
    hash is pinned in specs/separation.json.
39. **Search housekeeping.** To finish sooner, topologies 8, 10 and 11 were moved to
    Sprites with spare capacity (their old queue entries carry a DONE note saying where
    they went), and each study now takes a lock of its own so two queues can never run it
    at once. Searches run their evaluations in batches, so one slow design (some take over
    30 minutes) leaves the rest of its batch's slots idle.
40. **Phase-1 designs on the fixed simulator.** The five phase-1 designs (A to E) were
    re-evaluated after the item-33 fixes (dakota/phase1_recheck). All five still pass;
    worst-corner noise 1.45 to 1.64 µV, so the fixes did not change their verdict.
41. **Monte Carlo for every topology.** scripts/verify.py drew its Monte Carlo parts from a
    fixed topology-1 list; it now takes them from the design's own fitted parts.
42. **Dakota 7.0.0.** The flake now builds Dakota 7.0.0 (released 2026-11-17) from Sandia's
    source, pinned on nixpkgs nixos-26.05, with the Python interface and the new
    `dakota.study` API; mc.py and moga.py use that API instead of input-deck text. Bundled
    C code needs `-std=gnu17` under GCC 15. mc_A was rerun from its stored input
    (scripts/rerun_mc.py, study mc_A_v7): the 100 LHS draws for seed 777 are identical to
    the 6.16 run sample by sample, and all 14 hard requirements pass 100/100 in both.
    Every metric matches to 1e-6 except THD (paired median difference 16 to 31 %, up to
    4.2x at 10 mV; distributions agree, KS p 0.44 to 0.96) and recovery time (median
    0.6 %, at most 3.4 %). The same pattern appeared when mc_A was rerun under 6.16 after
    the item-33 simulator fixes, so it comes from the simulator and toolchain since the
    original run, not from Dakota. Which change moves the THD figures has not been
    isolated. The short topology-1 MOGA check (pop 8, 16 evaluations) ran to exit 0 with
    13 failed designs: 3 hit the 600 s limit and the rest failed requirements, mostly
    start-up and operating point, as in item 38.
