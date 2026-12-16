# LADEE: LLM and Dakota Electronic Experiments

Each experiment lives in its own folder under `experiments/`. In each one, an
LLM agent drives [Dakota](https://dakota.sandia.gov/) (Sandia's optimization and
uncertainty-quantification toolkit) and ngspice to design and check a circuit,
and every Dakota study has to pass the same gate before it may start.

| Experiment | What it is |
|---|---|
| [`piezo-jfe2325`](experiments/piezo-jfe2325/) | Low-noise, battery-powered audio front end for a floating piezo on TI's JFE2325 dual JFET, OPA1692 op amp, ±18 V rails; Pareto search and Monte Carlo on spot capacity (Fly Sprites). |

## The rule every study follows

Each experiment's spec is a short plain-English `SPEC.md`, with process
lessons in `LESSONS.md`. The circuit-specific code is disposable: the aim is
that a fresh session can rebuild it from those two files and the general
tooling, and reach a design that passes.

`dakota/run_study.sh` refuses to start a study unless `specs/preflight.py`
(written with the circuit code) passes it. The gate refuses the run if any
requirement in `SPEC.md` that applies:

- has no limit (a missing number blocks; it is never filled in with a guess),
- is not measured by the simulation the study calls,
- is not wired into the Dakota study (a constraint at that limit, or a recorded response),
- or fails its own check: a known-good design must pass and a known-bad one must fail.

Each run folder also gets `run_manifest.json` (`specs/manifest.py`): git
commit and whether the tree had uncommitted changes, study file hash and seed,
the `SPEC.md` hash and the commit that last changed it, and Dakota / ngspice /
Python / NumPy versions.

## Setting up

ngspice, Python 3 with NumPy, and Dakota (`DAKOTA=/path/to/dakota`).
`experiments/piezo-jfe2325/spot/sprites/node_setup.sh` installs all of them on a
fresh Ubuntu machine, Dakota from Sandia's GitHub releases with its published
SHA-256 checked. Vendor SPICE models are copyrighted and not stored here: run
`python3 experiments/piezo-jfe2325/scripts/setup_models.py` (it says which
files you have to place yourself).
