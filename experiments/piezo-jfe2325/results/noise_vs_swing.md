# Noise vs clean swing, 2026-12-19

Dakota `pareto_set` over COBYLA, 5 weightings (1, 0.8, 0.6, 0.4, 0.2 on log noise), 80
evaluations each: `designs/optimize.py <design> --evals 80 --run runs/<run>`, commit ff7836d
(before the designs were renamed). The optima per weighting are in `<run>/dakota.out`; every
evaluation is in `<run>/evals.dat` (from `dakota_restart_util to_tabular`). Raw runs stay in
`runs/`, not tracked.

Noise is input-referred, 20 Hz-20 kHz. Swing is the 1 kHz input where THD reaches 1 %
(bisected). Dynamic range = swing / noise. The tables are the non-dominated points among all
evaluations that meet every fast SPEC.md line and draw <= 125 mW (COBYLA's reported "best"
for a weighting can be infeasible, so the table is taken from `evals.dat`, not `dakota.out`).

Single-ended hybrid cascode: 264 evaluations, 232 feasible.

| Gain | Noise | Clean swing | Dynamic range | THD (10-100 mV) |
|---|---|---|---|---|
| 39.8 dB | 0.477 uV | 0.12 V | 108 dB | 0.0095 % |
| 36.2 dB | 0.488 uV | 0.18 V | 112 dB | 0.0028 % |
| 31.4 dB | 0.506 uV | 0.33 V | 116 dB | 0.0034 % |
| 26.4 dB | 0.535 uV | 0.58 V | 121 dB | 0.0032 % |
| 19.9 dB | 0.618 uV | 1.20 V | 126 dB | 0.0022 % |
| 15.2 dB | 0.784 uV | 2.13 V | 129 dB | 0.0035 % |
| 10.2 dB | 1.16 uV | 3.78 V | 130 dB | 0.0046 % |
| 6.4 dB | 1.66 uV | 5.83 V | 131 dB | 0.0039 % |

Balanced hybrid cascode: 202 evaluations, 150 feasible.

| Gain | Noise | Clean swing | Dynamic range | THD (10-100 mV) |
|---|---|---|---|---|
| 39.5 dB | 0.941 uV | 0.13 V | 103 dB | 0.0034 % |
| 30.2 dB | 0.983 uV | 0.38 V | 112 dB | 0.0045 % |
| 20.3 dB | 1.07 uV | 1.20 V | 121 dB | 0.0031 % |
| 15.2 dB | 1.22 uV | 2.13 V | 125 dB | 0.0010 % |
| 9.7 dB | 1.56 uV | 4.07 V | 128 dB | 0.0017 % |

Overload recovery and start-up (the slow SPEC.md lines, not in the optimization), at the
current netlists:

| Point | Overload recovery | Start-up |
|---|---|---|
| single-ended 36.2 dB | ngspice aborted in the burst | 58 ms |
| single-ended 19.9 dB | 12 ms | 62 ms |
| single-ended 6.4 dB | 19 ms | 115 ms |
| balanced 36.1 dB | ngspice aborted in the burst | ngspice aborted at 0.9 ms |
| balanced 20.3 dB | 14 ms | < 1 ms |
| balanced 9.7 dB | 15 ms | < 1 ms |

Completed runs pass with a wide margin (limits 1 s and 3 s). The aborts are "timestep too
small" inside the op-amp model, numerical rather than measured.

Findings:
- Single-ended has about half the balanced design's noise at every gain and 2-5 dB more dynamic
  range. The floor (~0.48 uV) is the JFET pair; with no gate resistor its gm is set by IDSS.
- Dynamic range levels off near 131 dB: below ~10 dB of gain, noise rises as fast as swing.
  140 dB needs a dual-gain split at the input stage.
- Several knobs sit on their bounds across the front: collector split at 0.2, collector
  position (vc_frac) at 0.3, and in the balanced design op-amp stage gain k at 3. The ranges
  are probably excluding better designs.
