# v2: single-ended JFE2325 front end with composite feedback, real op-amp models

v1 (the differential pair into a three-op-amp INA, generic op amp, my fitted JFET) is
unchanged in the folders above. v2 answers three requests:

1. Use real parts with vendor models instead of a generic op amp.
2. "I bet I can get nearly 6 dB lower input-referred noise": **confirmed, 6.3 dB**.
3. THD under 0.1 %, at or under 0.01 % in normal use, without raising the noise:
   **met with a wide margin** (0.00013 % at the nominal level, 0.0048 % worst case at the
   maximum level, over 200 Monte Carlo samples and 0–70 °C), at no noise cost.

Start with **`schematic/t2_composite.pdf`** (also `.svg`, `.png`).

## The circuit (T2)

Both JFE2325 channels in parallel, common source, gates on the piezo. Their drains go
through `RD` to +VS and, through `CD`, into the inverting input of an OPA1611, which is a
virtual ground. So the drains don't swing, and the op amp turns the drain signal current
into the output voltage. `RF` feeds the output back to the shared source, and `RS1` sets
the gain: OUT = (1 + RF/RS1) · V(gate) = 10× (20 dB). The JFETs only see the small
difference between gate and source, so their distortion is divided by the loop gain.
`RDC‖CC` sets the op amp's DC point and the loop's compensation.

Picked values (Dakota evaluation 328, rounded to E24/E12): ±12 V, RD 7.5k, RS1 9.1 Ω,
RF 82 Ω, CC 39 pF, RDC 680k, CD 100 µF.

`schematic/check_netlist_match.py` checks that the drawing and `circuit/t2_composite.cir`
agree (14 of 14 parts, same nodes).

## Defaults I chose

None of these came from you; change them in `sim/run_sim2.py` (`DEFAULTS`) and the Dakota inputs.

| Spec | My default |
|---|---|
| Gain | 20 dB |
| Piezo | 1 nF with 10 GΩ leakage, ±20 % C in Monte Carlo |
| Band | 20 Hz–20 kHz, flat within ±1 dB, peaking ≤ 1 dB |
| Noise figure of merit | unweighted rms over 20 Hz–20 kHz, referred to the piezo EMF; A-weighted also reported |
| "Normal operation" | 50 mV rms at 1 kHz, THD ≤ 0.01 % |
| Maximum level | 300 mV rms at 1 kHz and 10 kHz, THD ≤ 0.1 % |
| Supply | split ±VS (5–15 V in the search) |
| Temperature | 0–70 °C |
| JFET headroom | VDS at least 0.5 V above saturation |

## Models: what's real

| Part | File | Source | Status |
|---|---|---|---|
| JFE2325 | `../models/user/jfe2325_ng.lib` | **your file**, unchanged (SHA256 in `SHA256SUMS`) | used for everything in v2 |
| JFE2325, parameterized | `circuit/jfe2325_param.lib` | your file with `beta` and `vto` exposed for process spread | `sim/check_param_model.py` shows it gives identical DC and noise to your file at nominal |
| OPA1611 | `../models/vendor/opa1611_ti.lib` | TI's 2018 model, via the kicad-spice-library mirror (commit 3d7c89f) | real vendor model. One change for ngspice in `opa1611_ti_ngspice.lib`: its noiseless resistor model `T_ABS=-273.15` becomes `noisy=0`. Runs with `set ngbehavior=ps`. |
| AD797 | `../models/vendor/ad797_adi.sub` | ADI's 1992 model, same mirror | noise and AC fine; **large-signal transients fail** (timestep too small, or hang over 5 min), so it's in the noise comparison only |
| LT1028 | not used | same mirror | only a 1989 Boyle-type model with no realistic noise |

ti.com and analog.com refused downloads from this machine, so the vendor models came from
the mirror. `../models/vendor/README.md` lists origins and checksums.

### Checks of your JFE2325 model

It loads and matches the datasheet where the datasheet gives numbers:

| | Model, 25 °C, VDS 10 V | Datasheet |
|---|---|---|
| IDSS | 398 µA | 385 µA typ |
| gm at IDSS | 0.72 mS | 0.7 mS |
| VGS(off) | −1.05 V at 1 µA | −0.7 to −1.2 V |
| en at 10 kHz | 4.39 nV/√Hz | 4.3 nV/√Hz |
| en at 1 kHz | 6.9 nV/√Hz | |
| 1/f corner | about 1.9 kHz | |

Things that look off, or that I can't confirm:

- **The datasheet's 5 pF noise test comes out about 10 dB quieter** than the datasheet
  (A-weighted −119 dBV vs −110 dBV). My guess is the real part has gate-current noise that the
  model under-represents; into 5 pF that dominates. With a 1 nF piezo the source impedance is
  about 200× lower, so it hardly matters here, but it would for a small-capacitance sensor.
- **gm rises with temperature** (0.60 mS at −40 °C, 0.84 mS at 85 °C) because `BETATCE` is
  positive. Real JFETs usually lose gm when hot. I can't check this against the datasheet.
- **The gate bias depends on supply voltage** through the model's gate-drain leakage switch:
  higher VDG pulls the gate positive, which raises the drain current and gm. At RD 4.7k, going
  from ±5.4 V to ±15 V moves the gate from −0.01 V to +0.32 V and the current from 0.74 to
  1.32 mA, and lowers noise about 1 dB. Part of why the optimizer likes ±12 V comes from this.
  Worth checking on a real part.
- ngspice ignores the `N=1` parameter (it says so). Harmless, since 1 is the default.
- The file has Windows line endings; ngspice doesn't mind.

## The 6 dB claim

`sim/compare_topologies.py`, all at ±12 V, RD 4.7k, OPA1611, typical part. Noise is
input-referred, unweighted, 20 Hz–20 kHz. `docs/topology_noise.png`

| Topology | Noise | vs v1 shape | THD 50 mV / 300 mV |
|---|---|---|---|
| T0: differential pair + three-op-amp INA (v1's shape) | 1.11 µV | 0 dB | 0.25 % / 2.2 % |
| T1: single-ended, both JFETs in parallel, no feedback | 0.53 µV | −6.4 dB | 1.1 % / 8.6 % |
| T2: single-ended, 1 JFET, composite feedback | 0.78 µV | −3.0 dB | 0.00022 % / 0.0024 % |
| **T2: single-ended, 2 JFETs, composite feedback** | **0.54 µV** | **−6.3 dB** | **0.00012 % / 0.0013 %** |
| T2, 2 JFETs, AD797 (noise only) | 0.55 µV | −6.1 dB | not simulated |

Why: the differential pair puts two JFETs' noise in series with the signal (+3 dB), and
paralleling the two channels halves the noise power of one (−3 dB). The open-loop
single-ended stage gets the same noise but fails THD badly; feedback fixes that with no
noise penalty because `RF` and `RS1` are tiny next to the JFET noise (feedback resistors are
under 1 % of the noise). In the pick, the JFETs are 81–85 % of the noise, RD 6–8 %, the op amp 7–10 %.

## THD method

Transient at 1024 points per cycle for 8 cycles, then a least-squares fit of DC, drift and
harmonics 1–10 over the last 4 cycles (`sim/tbthd.sp`, `sim/run_sim2.py`). If ngspice aborts,
it retries with the next of three solver settings. `sim/check_thd_method.py` feeds in signals
with known distortion and recovers them within 7e-7 %. On the picked design the result holds
across solver settings (nominal about 1e-4 %), so the numbers above are the circuit, not the
simulator's floor.

## Dakota studies

Each evaluation runs the design at three process/temperature corners (`dakota/corners_v2.json`):
typical at 25 °C, high IDSS at 0 °C, low IDSS at 70 °C. One corner is an operating point, AC,
noise and three THD transients, about 1.9 s; an evaluation takes about 5.7 s.

| Study | Method | What it does | Result |
|---|---|---|---|
| `dakota/v2_topologies` | list parameter study | T0, T1, T2 × 1 or 2 JFETs | same as the table above |
| `dakota/v2_pareto` | MOGA, 600 evaluations | minimize worst-corner noise and power; vary supply 5–15 V, RD 1–12k, RS1 5–200 Ω, CC 5–220 pF, RDC 100k–3M, 1 or 2 JFETs; 7 limits (THD both levels, headroom, peaking, flatness, gain) | 468 of 600 meet every limit. `docs/pareto.png` |
| `dakota/v2_mc_verify` | LHS Monte Carlo, 200 samples | the pick, with IDSS and VGS(off) spread, channel mismatch, piezo ±20 %, 0–70 °C | 0 fail. `docs/mc_histograms.png` |

The trade-off (`docs/pareto.png`): about 1.0 µV at 41 mW with one JFET at ±5.4 V; 0.66 µV at
43 mW with two; 0.61 µV at 65 mW (±8 V); 0.56 µV at about 100 mW (±12 V). Below that, more
power buys almost nothing. I picked the cheapest design within 2 % of the lowest noise.
My hand-picked starting design was already close (0.565 µV, 104 mW), because the JFETs
dominate the noise: paralleling and the supply are the real levers.

**The pick, worst of the three corners:** 0.563 µV input noise (0.432 µV A-weighted;
5.0 nV/√Hz at 1 kHz at the typical corner), THD 0.00012 % at 50 mV and 0.0044 % at 300 mV, 2.9 V of headroom,
19.9 dB gain, flat to 0.005 dB across 20 Hz–20 kHz, no peaking, 101 mW.

**Monte Carlo of the pick, 200 samples:** noise median 0.545 µV, worst 0.682 µV; THD at
50 mV at most 0.00013 %; THD at 300 mV median 0.0030 %, worst 0.0048 %; headroom at least
2.85 V; power 97–101 mW; gain 19.85–19.92 dB.

## On (pretend) spot

Same machinery as v1: Dakota forks `dakota/driver.py`, which queues jobs for
`spot/local_fleet.py`, a pretend spot group on this machine that reclaims instances at
random. **No cloud instances were launched.** The driver now takes `PZ_SIM=v2`.

| Run | Fleet events | Outcome |
|---|---|---|
| Pareto, part 1 | stopped by me after 101 evaluations (the pretend fleet was set too harsh) | 4 in-flight jobs killed by the stop |
| Pareto, part 2, `-read_restart part1.rst` | 26 instances launched, 6 noticed, 16 killed; 22 jobs re-ran | 600 total (101 reused from the restart file, 499 new), 19 min wall clock on 4 cores |
| Monte Carlo | 16 launched, 8 noticed, 4 killed; 4 jobs re-ran | 200 of 200, 108 s |

The Pareto restart is the "head node lost" case done for real: Dakota picked up from its
restart file without redoing finished evaluations. `docs/spot_timeline_*.png` show each
pretend instance's life.

Cost if run on real spot (`spot/cost_estimate.py`, c7a.2xlarge at v1's prices, 5 % rework):
the whole Pareto study is about 1 core-hour, roughly $0.04 on spot. A 100,000-run study
of this circuit would be about 55 core-hours, 24 minutes on 20 instances, about $1.50 on spot
versus $3.30 on demand.

## How to run

```
PZ_SIM=v2 dakota/run_study.sh v2_topologies local
PZ_SIM=v2 dakota/run_study.sh v2_pareto spotsim
/opt/pzenv/bin/python v2/analyze_v2.py pick      # rounds the best design, writes chosen_design.json and the MC input
PZ_SIM=v2 dakota/run_study.sh v2_mc_verify spotsim
/opt/pzenv/bin/python v2/analyze_v2.py report    # plots and docs/summary.json
cd v2/schematic && python3 make_t2_sch.py && ./render.sh && python3 check_netlist_match.py
```

Needs ngspice with XSPICE (for the gate-leak switch in your model), Dakota, Python 3 with
numpy; matplotlib for the plots; xschem for the schematic.

## Layout

```
v2/circuit/    t0_diff.cir, t1_se_open.cir, t2_composite.cir, jfe2325_param.lib, opamps.lib
v2/sim/        run_sim2.py, tb2.sp (AC/noise), tbthd.sp (THD), checks, compare_topologies.py
v2/schematic/  t2_composite.sch/.pdf/.svg/.png, make_t2_sch.py, check_netlist_match.py
v2/docs/       plots, chosen_design.json, pareto_summary.json, summary.json, topology_compare.json
models/user/   your jfe2325_ng.lib
models/vendor/ OPA1611 and AD797 vendor models
dakota/v2_*    Dakota inputs and the run outputs
```
