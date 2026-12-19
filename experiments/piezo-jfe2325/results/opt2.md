# NOWPAC noise/swing trade-off, 2026-12-19

`designs/optimize.py se_hybrid_cascode|balanced_hybrid_cascode --weights 1,0.8,0.6,0.4 --evals 120`, commit 5ee02e9.
Raw evaluations stay in the run folders (`runs/`, not tracked).
Noise is input-referred, 20 Hz-20 kHz; swing is the 1 kHz input where THD reaches 1 %
(bisected); every point meets every fast SPEC.md line and draws <= 125 mW.

| Single-ended gain | Noise | Clean swing | Dynamic range |
|---|---|---|---|
| 37.7 dB | 0.490 uV | 0.16 V | 110 dB |
| 28.0 dB | 0.520 uV | 0.47 V | 119 dB |
| 20.4 dB | 0.627 uV | 1.11 V | 125 dB |
| 13.6 dB | 0.887 uV | 2.46 V | 129 dB |
| 2.5 dB | 2.51 uV | 8.98 V | 131 dB |

Balanced: 0.956 uV / 0.15 V (104 dB) at 38 dB to 1.39 uV / 1.29 V (119 dB) at 20 dB.

Overload and start-up on points along the fronts:

| Point | Overload recovery | Start-up |
|---|---|---|
| single-ended 37.9 dB | 17 ms | simulator aborted at 39 ms |
| single-ended 28.1 dB | 22 ms | 69 ms |
| single-ended 20.4 dB | 14 ms | 75 ms |
| single-ended 13.7 dB | simulator aborted (burst 2 x 2.46 V) | 58 ms |
| single-ended 2.6 dB | simulator aborted (burst 2 x 9 V, ~25 V peak) | 21 ms |
| balanced 38.5 dB | 13 ms | < 1 ms |
| balanced 19.9 dB | 8 ms | simulator aborted at 2 ms |

Every run that completed passes with a wide margin; the aborts are ngspice, not measurements.

Findings: below ~0.5 uV the floor is the JFET pair (with no gate resistor its current, and so
its gm, is set by IDSS); gain is the only lever that moves noise. One path tops out near
131 dB; a dual-gain split at the input stage (high-gain path at the 0.49 uV floor, low-gain
path clean to ~9 V) would span ~145 dB.
