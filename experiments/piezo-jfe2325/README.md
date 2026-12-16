# Piezo front end on TI JFE2325 (LADEE experiment 1)

**The spec is [`SPEC.md`](SPEC.md).** It's written in plain English, and
it's the one file meant to last. Everything specific to this circuit
(netlists, sims, Dakota studies, analysis) is one attempt at meeting it,
and could be wiped and rebuilt from `SPEC.md`, [`LESSONS.md`](LESSONS.md)
and the general tools below. Nothing has been wiped yet.

| Kept: general tooling | Disposable: this attempt |
|---|---|
| `scripts/setup_models.py` (fetches and checksums the part models), `models/vendor/`, `models/user/` | `circuit/`, `sim/`, `schematic/`, `v1`..`v4/` |
| `dakota/run_study.sh`, the generic parts of `dakota/driver.py` (parameters in, results out, failure capture) | `dakota/<study>/` decks, `dakota/corners*.json`, the circuit-specific metric code in `driver.py` |
| `spot/` queue, broker, workers and fleets (`queue_*.py`, `worker.py`, `local_fleet.py`, `fly/`, `aws/`, `sprites/` setup, broker and worker scripts) | `spot/jobs.py` (which sim to run), `spot/sprites/run_mc.sh`, `spot/sprites/summarize.py`, `spot/sprites/verify*` |
| `specs/manifest.py` (records commit, seed and tool versions per run), the gate idea in `specs/preflight.py` | `specs/specs.json` and the self-test cases in `specs/preflight.py`, which are this attempt's reading of `SPEC.md` |
| `scripts/check_netlist_match.py` (schematic against simulated netlist) | |

`results/` and `docs/results/` are records of this attempt, kept for
comparing a rebuild against.


**Current state (v4, 2026-12-16).** Four designs from the Dakota Pareto front,
A to D, are drawn in `v4/schematic/design_{A,B,C,D}.pdf` (all four in
`designs_A-D.pdf`) with the Monte Carlo summary in `v4/schematic/mc_summary.md`.
The Monte Carlo that ran on the Fly Sprites (`results/sprites_mc_v4stab/`)
checked stability only, not gain, flatness, THD or noise. That gap is why the
spec gate below exists, and no study runs any more without passing it.

Every way Dakota, ngspice, the pretend spot fleet and the Sprites have been used, study by study, and the current pipeline with what isn't wired up yet, is in [`docs/toolflow.md`](docs/toolflow.md).

## Spec gate (read this before running anything)

| File | What it does |
|---|---|
| `specs/specs.json` | This attempt's gate table. It predates the settled `SPEC.md` (new corners, resistor tolerances and limits) and hasn't been updated to match: limit, source (`user` with the user's words, or `assumed`), metric, which sim measures it, where it applies, and a known-good and known-bad case. |
| `specs/preflight.py check <study.in> --sim <sim>` | Refuses the study unless every applicable spec has a limit, is measured, is wired into Dakota, and passes its self-test. Called by `dakota/run_study.sh`. |
| `specs/preflight.py selftest` | Runs each spec's known-good and known-bad case through the real sims. |
| `specs/preflight.py report <study.in> <rundir>` | Coverage after a run: checked / pass / fail / no limit / not reached per spec. |
| `specs/manifest.py` | Writes `run_manifest.json` (commit, seed, spec and tool versions) into each run folder. |
| `v4/make_mc4.py LABEL EVAL --full` | Monte Carlo study that measures every spec (`PZ_SIM=v4full`). |

Runs made before the gate existed (everything under `dakota/` dated before
2026-12-16 06:00 UTC) have no `run_manifest.json` and were not gated.

Set up models first: `python3 scripts/setup_models.py`.

---

# v1 (original)


> **v3 is in [`v3/`](v3/README.md)**: battery version on the OPA1692 at ±18 V, with the noise /
> power / swing Pareto frontier from Dakota for you to choose from. Start with `v3/docs/frontier.png`.
>
> **v2 is in [`v2/`](v2/README.md)**: single-ended with both JFE2325 channels in parallel,
> composite feedback around a real OPA1611 model, your JFE2325 ngspice model. 6.3 dB lower
> input noise than this v1 shape, THD far under 0.01 %. Start with `v2/schematic/t2_composite.pdf`.
> v1 below is unchanged.

Start with **`schematic/piezo_frontend.pdf`** (also `.svg`, `.png`). It's drawn in
xschem in five labelled stages, left to right, signal flowing one way:

1. **Piezo**: Thevenin model, source `VPZ` behind `CPZ` (1 nF) and `RPZ` (10 GΩ), floating between the two gates.
2. **JFE2325 pair**: both halves common-source, `RD` to VCC. The part's own gate diodes bias the gates; no gate resistors.
3. **AC coupling**: 1 µF into 1 MΩ to `VREF`, so the op amps sit mid-supply.
4. **Instrumentation amp**: three op amps, gain set by `RG` (gain = 1 + 2·RF/RG).
5. **Mid-rail reference**: 100k/100k divider, 10 µF, buffered.

Each part shows its value; parameters are in grey. `scripts/check_netlist_match.py`
checks that the netlist xschem generates matches the hand-written, commented netlist
`circuit/piezo_frontend.cir` (26 of 26 parts, same nodes). It catches a single rewired
resistor, which I tested.

## What's checked, what's my own

| | Source | Status |
|---|---|---|
| JFE2325 figures: IDSS 385 µA typ (220–500 µA at 25 °C), gfs 0.7 mS, VGS(off) −1.0 V typ (−1.2…−0.7 V), Ciss 0.85 pF, Crss 0.1 pF, en 4.3 nV/√Hz at 10 kHz, gate bias diodes, ±30 mV VGS mismatch, pinout | TI product page and datasheet SLPS816A | read at the source |
| **JFET model** `models/jfe2325_fitted.lib` | my level-1 ngspice fit to those figures | **not TI's model.** TI publishes PSpice/TINA models but ti.com refused downloads from this machine. 1/f noise is a placeholder. |
| Op amp `models/opamp_generic.lib` | generic macromodel: 8 nV/√Hz, 10 MHz GBW, rail to rail, 1 mA | not a real part |
| MC spreads in `dakota/mc_*/` | datasheet limits treated as ±3σ, independent | my assumption; TI gives no distributions |
| Optimization limits (headroom ≥ 0.3 V, gain ≥ 25 dB, THD ≤ 1 %, power ≤ 30 mW) | example targets | mine, not a spec from you |
| Dakota | Sandia's source, tag v6.24.0 (binary banner says "6.23+"), built here | built and run |
| Spot prices | instances.vantage.sh, us-east-1 Linux | c7a.16xlarge read 2026-12-15; c7a.2xlarge page copy dated 2026-12-13 |
| SQS / S3 request prices | commonly quoted list prices | **not checked**: AWS's pages didn't show their price tables to my reader |
| Ubuntu AMI lookup path | Canonical's docs | read at the source |

To use TI's model: download the PSpice model from the JFE2325 product page, drop the
`.lib` in `models/`, and change the `.include` and the subcircuit name in
`circuit/piezo_frontend.cir` (pin order D G S). PSpice syntax may need ngspice's
`set ngbehavior=ps` in `sim/tb_frontend.sp`.

## Results

**Starting point** (datasheet-style RD 2.2k, RG 2.2k, 3.3 V), typical part:
24.3 dB gain from the piezo, 0.16 Hz to 945 kHz, 1.15 µV rms input noise over 10 Hz–10 kHz
(11.7 nV/√Hz at 1 kHz), THD 0.0035 % at 30 mV rms, 16 mW. In the high-IDSS cold corner the
JFETs have only 0.04 V of headroom, and in the low-IDSS hot corner gain falls to 20 dB.

**Worst-case optimization** (`dakota/opt_worstcase`): asynchronous pattern search over RD,
VCC and RG. Every evaluation simulates three corners (typical; high IDSS at −40 °C;
low IDSS at 85 °C; each with worst-case channel mismatch), and the score is the worst corner.
It settled at RD ≈ 3.8–3.9k, RG ≈ 1.5–1.7k, VCC = 5 V. Rounded to standard parts
(**RD 3.9k, RG 1.8k, 5 V**): worst-corner noise **1.35 µV** (was 1.92), worst headroom
0.33 V, worst gain 26.7 dB, at 28 mW worst case (24 mW typical). The price of lower noise
is more supply and more power. `docs/results/opt_trace.png`

**Monte Carlo** (`dakota/mc_process`, `dakota/mc_verify`): 200 Latin-hypercube samples of
IDSS, VGS(off), channel mismatch, piezo C and temperature, run on both designs with the same
samples. The starting design misses 25 dB gain in 123 of 200; the optimized one in 0 of 200.
Median noise 1.13 → 0.85 µV, worst sample 1.59 → 1.16 µV. Temperature and IDSS drive
nearly everything; mismatch barely matters (rank correlations in `summary.json`).
`docs/results/mc_histograms.png`

## Dakota on spot

```
dakota  ─fork, N at once─▶  driver.py  ─job─▶  queue  ─▶  workers (1 ngspice per core)
        ◀─results file───             ◀─result─        ◀─
```

Dakota never sees spot. It forks `dakota/driver.py` per evaluation (`asynchronous
evaluation_concurrency`). The driver turns the evaluation into a job (one design, one or
more corners), queues it and waits for the result. `PZ_DISPATCH` picks the queue:

- `local`: run ngspice in place.
- `dir`: a folder queue plus `spot/local_fleet.py`, a pretend spot group on this machine
  that reclaims "instances" at random, half with a notice and half with a hard kill, and
  launches replacements.
- `sqs`: SQS + S3 with EC2 Spot workers (`spot/aws/`, see its README). **Not deployed.**
  Tested end to end against moto, a local fake of AWS (`spot/aws/test_with_moto.sh`).

How interruptions are absorbed, from the bottom up: a noticed worker finishes its job and
stops taking new ones; a killed worker's lease (SQS visibility timeout) runs out and the job
goes back on the queue; a job that keeps failing goes to a dead-letter queue after 5 tries;
the driver times out and returns FAIL; Dakota's `failure_capture` retries or penalizes;
if the head node itself dies, `dakota -read_restart dakota.rst` resumes without redoing
finished evaluations.

What I actually ran here (`dakota/run_study.sh <study> local|spotsim`):

| Run | Result |
|---|---|
| Monte Carlo, 200 samples, pretend fleet | 11 instances launched, 7 reclaimed with notice, 2 killed; 4 jobs re-ran; output **identical** to the local run |
| Optimization, 210 evals, pretend fleet | 30 instances launched, 13 noticed, 15 killed; 12 jobs re-ran; reached the same design region (1.34 vs 1.36 µV). The asynchronous optimizer's path depends on arrival order, so it isn't bit-identical. |
| Head node killed mid-Monte-Carlo, then `-read_restart` | 84 of 200 evaluations reused, 116 new, final data identical |
| SQS path against moto | 12 evaluations, one worker killed, one noticed: all match a local run |

`docs/results/spot_timeline_*.png` show each pretend instance's life.

## What spot would cost

`spot/cost_estimate.py`. One ngspice run of this circuit takes about 0.08 s, so this design
doesn't need a cloud at all; the 200-sample Monte Carlo took 6 s here. It pays off when runs
get big or slow (with c7a.2xlarge at $0.190/h spot vs $0.411/h on-demand):

| Study | Core-hours | Fleet | Wall clock | Spot | On-demand |
|---|---|---|---|---|---|
| 1,000,000 runs × 0.08 s | 23 | 10 × c7a.2xlarge | ~20 min | $0.65 | $1.40 |
| 100,000 runs × 10 s (a transistor-level op amp, long transients) | 292 | 20 × c7a.2xlarge | ~2 h | $7.12 | $15.40 |

Figures include 5 % rework for reclaims (a guess) and 3 min boot per instance. With runs
this short, queue request charges can cost more than the compute (about $6.60 per million
one-run jobs at the unchecked request prices), so batch many runs per job. The head node
running Dakota should be on-demand or your own machine, since losing it stops the study.

## Layout

```
models/      fitted JFE2325 model, generic op amp
circuit/     commented netlist, default parameters
sim/         ngspice testbench, run_sim.py (one simulation → metrics)
schematic/   xschem drawing, symbols, render.sh, rendered PDF/SVG/PNG, generated netlist
scripts/     check_netlist_match.py
dakota/      driver.py, corners.json, run_study.sh, analyze.py, three studies with their output
spot/        job queue, worker, pretend spot fleet, cost estimate, aws/ (CloudFormation, SQS worker, fleet.sh, moto test)
docs/results plots and summary.json
```

Needs: ngspice (42 used), Python 3, Dakota 6.x, xschem 3.4 and rsvg-convert to re-render
the schematic, matplotlib for plots, boto3 (+ moto for the test) for the AWS path.
