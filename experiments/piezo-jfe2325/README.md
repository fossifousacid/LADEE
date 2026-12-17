# Piezo front end on TI JFE2325: rebuild trial 1

This branch is the starting point for rebuilding the design from the spec
alone. The spec is [`SPEC.md`](SPEC.md) and the process lessons are in
[`LESSONS.md`](LESSONS.md). The circuit-specific code from the earlier
attempt has been removed here. The goal is a design that meets `SPEC.md`,
reached with the general tooling below.

## What's here

| Path | What it is |
|---|---|
| `scripts/setup_models.py` | Puts the SPICE models in place and checks them byte for byte: downloads what it can, tells you which files to place by hand, makes the ngspice versions of the TI op-amp models and a JFE2325 model with IDSS and pinch-off as parameters (`models/user/jfe2325_param.lib`). |
| `models/` | Checksums and notes for the vendor and user models (the model files themselves are copyrighted and not in git). |
| `dakota/study.py` | Runs one Dakota study in-process through Dakota's Python API (`dakota.environment`): Dakota hands a batch of evaluations to a Python callback, each becomes one job on the chosen queue, and the worst cases over corners (`_max`, `_min`, `neg_`) go back. Refuses to start unless `specs/preflight.py` passes the study. |
| `dakota/mc.py`, `dakota/moga.py` | The Monte Carlo of a design, and the MOGA searches (`moga_opt`, one per topology). They build the Dakota input in memory; nothing is written to the repository. |
| `dakota/store.py` | The study store, `results/studies.sqlite`: every run (Dakota input, manifest, Dakota's log, coverage) and every evaluation, by study name. An evaluation already in the store is not simulated again. |
| `dakota/dispatch.py` | Where the simulations run: local workers, the pretend spot fleet, the Fly broker, or SQS. |
| `specs/manifest.py` | Records the commit, the `SPEC.md` version, the seed and the tool versions for each run. |
| `spot/jobs.py` | Runs a job: register each simulator in `SIMS`. |
| `spot/queue_dir.py`, `spot/local_fleet.py`, `spot/worker.py` | A directory queue with leases, and a pretend spot fleet on one machine whose workers get reclaimed at random. |
| `spot/queue_http.py`, `spot/fly/` | An HTTP broker with leases, for Fly Machines or the Fly Sprites. |
| `spot/sprites/` | Setting up a Sprite (ngspice, Python, Dakota), the broker service and the workers. |
| `spot/aws/` | An SQS and S3 path for EC2 Spot (never deployed). |
| `spot/cost_estimate.py`, `spot/fly/cost_fly.py` | Cost estimates for a study on spot capacity. |

Inside the flake's shell (`nix develop ./nix`; the first time compiles Dakota 7.0.0
from source, about an hour), studies run under Dakota's own Python through
`pz-dakota-python`, built with Dakota 7's Python API (`dakota.study`):

    pz-dakota-python dakota/moga.py topo=7
    pz-dakota-python dakota/mc.py A "$(cat results/A/design.json)"
    python3 dakota/store.py list
    python3 scripts/pareto_all.py moga_t1 moga_t7

## What has to be written

The circuit and testbench netlists, the simulations that measure each
requirement, the simulators registered in `spot/jobs.py`, the gate
`specs/preflight.py`, the Dakota studies, a human-readable schematic checked
against the simulated netlist, and the analysis that shows the Pareto
frontier.

No real cloud spending without the user's yes.
