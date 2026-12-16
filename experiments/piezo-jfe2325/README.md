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
| `dakota/run_study.sh` | Runs one Dakota study from `dakota/<study>/<study>.in`, locally or through a spot queue. Refuses to start unless `specs/preflight.py` passes the study, and writes `run_manifest.json`. |
| `dakota/driver.py` | Dakota's analysis driver: turns one evaluation into one job, runs it through the chosen queue, takes worst cases over corners (`_max`, `_min`, `neg_`), always writes a results file (`FAIL` on error) and logs every evaluation to `evals.jsonl`. |
| `specs/manifest.py` | Records the commit, the `SPEC.md` version, the seed and the tool versions for each run. |
| `spot/jobs.py` | Runs a job: register each simulator in `SIMS`. |
| `spot/queue_dir.py`, `spot/local_fleet.py`, `spot/worker.py` | A directory queue with leases, and a pretend spot fleet on one machine whose workers get reclaimed at random. |
| `spot/queue_http.py`, `spot/fly/` | An HTTP broker with leases, for Fly Machines or the Fly Sprites. |
| `spot/sprites/` | Setting up a Sprite (ngspice, Python, Dakota), the broker service and the workers. |
| `spot/aws/` | An SQS and S3 path for EC2 Spot (never deployed). |
| `spot/cost_estimate.py`, `spot/fly/cost_fly.py` | Cost estimates for a study on spot capacity. |

## What has to be written

The circuit and testbench netlists, the simulations that measure each
requirement, the simulators registered in `spot/jobs.py`, the gate
`specs/preflight.py`, the Dakota studies, a human-readable schematic checked
against the simulated netlist, and the analysis that shows the Pareto
frontier.

No real cloud spending without the user's yes.
