# LADEE: LLM and Dakota Electronic Experiments

Each experiment lives in its own folder under `experiments/`. In each one, an
LLM agent drives [Dakota](https://dakota.sandia.gov/) (Sandia's optimization and
uncertainty-quantification toolkit) and ngspice to design and check a circuit.

| Experiment | What it is |
|---|---|
| [`piezo-jfe2325`](experiments/piezo-jfe2325/) | Low-noise, battery-powered audio front end for a floating piezo on TI's JFE2325 dual JFET, OPA1692 op amp, ±18 V rails. Two BC847C-over-JFET hybrid cascode charge amplifiers (single-ended and balanced) sized from design equations, then refined by Dakota (`pareto_set` over COBYLA) for input noise against clean input swing. |

Each experiment has a short plain-English `SPEC.md` and a `models/` folder
of vendor SPICE models. Vendor models are copyrighted and not stored here;
each `models/README.md` says where every file comes from, and `SHA256SUMS`
fixes its bytes.

## Setting up

```sh
nix develop
```

gives Dakota 7.0 (from [dakota-flake](https://github.com/fossifousacid/dakota-flake),
a flake input; nixpkgs follows its pin so the same Dakota build is reused),
its Python with NumPy and the `dakota` package, ngspice and MPI, and sets
`DAKOTA`.

Then, from an experiment folder: place the vendor models and check them
(`python3 models/derive.py`), and run a study through Dakota's Python API:

```sh
python3 sim/study.py se --evals 5000 --pop 200 --run runs/se_1
```
