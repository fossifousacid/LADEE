# How the tools are used right now

Drawn from the code as it stands on 2026-12-16 (commit after `77db395`), not
from the plan. Red boxes are parts that exist but are not wired up, or that
the gate currently blocks. Dashed arrows are paths that are built but have
not run for real.

```mermaid
flowchart TD
    subgraph SETUP["Setup"]
        SM["scripts/setup_models.py<br/>downloads OPA1611 + AD797 from a public mirror,<br/>checks hand-placed OPA1692, JFE2325 and BC84x files,<br/>builds the ngspice and parameterized JFET models,<br/>SHA-256 must match the files the results used"]
        NS["spot/sprites/node_setup.sh<br/>installs ngspice, Python, NumPy, Dakota on a Sprite"]
    end

    subgraph SPEC["Spec table and gate"]
        SJ[("specs/specs.json<br/>25 specs: limit, source, metric,<br/>which sim measures it, where it applies,<br/>known-good and known-bad case")]
        ST["preflight.py selftest<br/>known-good must pass, known-bad must fail,<br/>run through the real sims (cached by code hash)"]
        PF{"preflight.py check<br/>every applicable spec: limit set?<br/>measured by this sim? wired into the study?<br/>self-test passed?"}
        NOLIM["specs with no limit yet<br/>(noise, power, swing, hum, gain, flatness, peaking,<br/>cap size, VDS margin, PM, GM, LF peak, kick,<br/>overshoot, recovery, start-up, clip HF)"]
        CLIPHF["clip HF while clipping:<br/>self-test fails, no known-bad case"]
        REFUSE["REFUSED<br/>Dakota never starts"]
    end

    subgraph GEN["Study files"]
        MC4["v4/make_mc4.py --full<br/>Monte Carlo .in, PZ_SIM=v4full,<br/>responses = every spec metric"]
        OLDIN["older studies: v4_pareto (sim v4),<br/>v4_mc_A..D (sim v4stab)<br/>measure only part of the specs"]
    end

    subgraph RUN["dakota/run_study.sh STUDY MODE"]
        MANS["manifest.py start<br/>commit, dirty flag, seed, spec hash,<br/>Dakota / ngspice / Python / NumPy versions"]
        DAK["Dakota 6.23<br/>LHS sampling (Monte Carlo)<br/>or MOGA (Pareto)"]
        DRV["dakota/driver.py<br/>params.in to a job, waits for the result,<br/>appends to evals.jsonl, writes results.out"]
        COV["preflight.py report<br/>coverage per spec: checked, pass, fail,<br/>no limit, not reached"]
        MANE["manifest.py end<br/>exit code, eval count"]
    end

    subgraph DISP["Where each evaluation runs (PZ_DISPATCH)"]
        LOC["local: in-process"]
        SPS["spotsim: file queue + spot/local_fleet.py,<br/>pretend spot workers killed at random"]
        FLYM["fly: HTTP broker on Fly.io + Fly Machines"]
        SPR["Fly Sprites: broker and workers on one control Sprite<br/>(spot/sprites/run_mc.sh)"]
        AWS["aws: SQS + EC2 spot"]
    end

    subgraph SIM["spot/jobs.py: sim v4full = v4/sim/run_full4.py"]
        S1["1. design rules<br/>rails = 18 V, no gate resistor,<br/>piezo not ground-referenced"]
        S2["2. performance, run_sim4 (ngspice)<br/>gain, 60 Hz, 20 kHz, peaking, noise, power,<br/>swing, hum, cap size, VDS margin,<br/>THD sweep 10 mV to 10 V in, 16 levels"]
        S3["3. stability, run_stab4 (ngspice)<br/>loop gain PM/GM, LF peak, kicks, step,<br/>clip, recovery, start-up"]
        EX["stop at the first spec that fails its limit;<br/>later checks recorded as not reached"]
    end

    subgraph OUT["Results"]
        EV[("evals.jsonl, .dat, .out,<br/>preflight.txt, coverage.txt,<br/>run_manifest.json")]
        AN["v4/analyze_v4.py, dakota/analyze.py<br/>plots and frontier picks<br/>use their own limit tables, not specs.json"]
        GIT[("LADEE on GitHub")]
    end

    SM --> SIM
    NS -.-> SPR
    SJ --> ST --> PF
    SJ --> PF
    MC4 --> PF
    OLDIN --> PF
    NOLIM --> PF
    CLIPHF --> PF
    PF -- "any spec blocked (every study today)" --> REFUSE
    PF -- "all clear" --> MANS --> DAK
    DAK <--> DRV
    DRV --> LOC & SPS & SPR
    DRV -.-> FLYM & AWS
    LOC & SPS & SPR & FLYM & AWS --> S1
    S1 -- pass --> S2 -- pass --> S3
    S1 -- fail --> EX
    S2 -- fail --> EX
    S3 -- fail --> EX
    S3 --> DRV
    EX --> DRV
    DAK --> COV --> MANE --> EV
    EV --> AN
    EV --> GIT

    classDef notwired fill:#fde2e1,stroke:#c0392b,color:#7b1d14
    class NOLIM,CLIPHF,REFUSE,AN,OLDIN notwired
    class SPR notwired
```

## What is and isn't wired up

- **Gate:** every study is refused today. 18 of the 25 specs have no limit
  (gain tolerance counts as two), and the HF-while-clipping check has no
  known-bad case, so its self-test fails. The 5 specs with your limits
  (rails, no gate resistor, floating piezo, 60 Hz, THD at 10 to 100 mV) and
  the 2 recorded-only ones (THD above 100 mV, clip onset) pass the gate.
- **Early exit:** a spec with no limit can't fail, so today a sample only
  stops early on a design rule, the 60 Hz limit or the 0.01 % THD limit.
- **Sprites:** the Monte Carlo that ran there (`results/sprites_mc_v4stab/`)
  used the older stability-only studies, before the gate existed.
  `spot/sprites/run_mc.sh` still points at those (`PZ_SIM=v4stab`,
  `v4_mc_A..D`), so the gate would refuse it. It has not been switched
  to the `v4_mcfull` studies yet.
- **Fly Machines and AWS:** the code paths exist (`spot/fly/`, `spot/aws/`)
  but have not run on real capacity. Fly was tested only as `flylocal`
  (same broker and workers on one machine).
- **Analysis scripts:** `v4/analyze_v4.py` (used by `make_mc4.py` to pick
  frontier points) and `dakota/analyze.py` still carry their own limit
  tables instead of reading `specs/specs.json`.
