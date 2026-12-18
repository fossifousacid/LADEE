# LADEE: LLM and Dakota Electronic Experiments

Each experiment lives in its own folder under `experiments/`. In each one, an
LLM agent drives [Dakota](https://dakota.sandia.gov/) (Sandia's optimization and
uncertainty-quantification toolkit) and ngspice to design and check a circuit.

| Experiment | What it is |
|---|---|
| [`piezo-jfe2325`](experiments/piezo-jfe2325/) | Low-noise, battery-powered audio front end for a floating piezo on TI's JFE2325 dual JFET, OPA1692 op amp, ±18 V rails. Restarting from scratch: spec and models only. |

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
