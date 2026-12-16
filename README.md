# LADEE: LLM and Dakota Electronic Experiments

Each experiment lives in its own folder under `experiments/`. In each one, an
LLM agent drives [Dakota](https://dakota.sandia.gov/) (Sandia's optimization and
uncertainty-quantification toolkit) and ngspice to design and check a circuit,
and every Dakota study has to pass the same gate before it may start.

| Experiment | What it is |
|---|---|
| [`piezo-jfe2325`](experiments/piezo-jfe2325/) | Low-noise, battery-powered audio front end for a floating piezo on TI's JFE2325 dual JFET, OPA1692 op amp, ±18 V rails; Pareto search and Monte Carlo on spot capacity (Fly Sprites). |

Every way the tools have been used in the piezo experiment, and the current pipeline: [`experiments/piezo-jfe2325/docs/toolflow.md`](experiments/piezo-jfe2325/docs/toolflow.md).

## The rule every study follows

Each experiment's spec is a short plain-English `SPEC.md`, with process
lessons in `LESSONS.md`. The code that meets it is disposable: the aim is that
a fresh session can rebuild it from those two files and the general tooling.

Inside the current attempt, the gate's own table (`specs/specs.json`) lists
every requirement, its limit, where the limit came from, the simulation that
measures it, and whether it applies at nominal, in optimization and in Monte
Carlo.

`specs/preflight.py check <study.in>` runs before Dakota, from `dakota/run_study.sh`,
and **refuses the run** if any spec that applies:

- has no limit (limits the user hasn't given stay empty and block; they are never filled in with a guess),
- is not measured by the simulation the study calls,
- is not wired into the Dakota study (a constraint at that limit, or a recorded response),
- or fails its own check: a known-good design must pass and a known-bad one must fail (`specs/preflight.py selftest`).

It prints a coverage table before the run and again after it, showing per spec how
many samples were checked, passed, failed or never reached. Each run folder also
gets `run_manifest.json`: git commit (and whether the tree had uncommitted changes),
study file hash and seed, spec table hash, and Dakota / ngspice / Python / NumPy versions.

## Setting up

ngspice, Python 3 with NumPy, and Dakota (`DAKOTA=/path/to/dakota`).
`experiments/piezo-jfe2325/spot/sprites/node_setup.sh` installs all of them on a
fresh Ubuntu machine, Dakota from Sandia's GitHub releases with its published
SHA-256 checked. Vendor SPICE models are copyrighted and not stored here: run
`python3 experiments/piezo-jfe2325/scripts/setup_models.py` (it says which two
files you have to place yourself).
