# How the tools have been used in this experiment

Two diagrams, both drawn from the study files, run folders and scripts in this
repository (2026-12-16):

1. **Every way the tools were used, v1 to v4**: each Dakota study, what it
   optimized or sampled, what it constrained, what was checked only
   afterward, and where it ran. The table under it gives the numbers.
2. **The pipeline as it stands now**, with the spec gate.

Key: **O** = Dakota objective, **C** = Dakota constraint (every corner must
pass), **A** = checked only afterward, outside the optimizer.
Limits marked * were my own assumptions, not yours. Green = your limit,
amber = my assumption, red = not checked at that stage.

## 1. Every way the tools were used

```mermaid
flowchart TD
    subgraph BUILD["Tool build (once)"]
        DB["Dakota 6.24 built from Sandia source here<br/>(banner says 6.23+)"]
        NG["ngspice 42 + Python run_sim*.py per version"]
        XS["xschem schematics from make_*_sch.py,<br/>render.sh to PDF/SVG/PNG,<br/>check_netlist_match.py vs the sim netlist"]
        DRV["dakota/driver.py + spot/jobs.py:<br/>one Dakota evaluation = one job,<br/>run in-process or through a queue"]
    end

    subgraph V1["v1: generic op amp, 3.3 to 5 V, my fitted JFET model"]
        V1MC["mc_process: LHS 200 at the hand design<br/>A: gain, noise, en, VDS margin<br/>ran local, pretend spot, and a kill-and-restart test"]
        V1OPT["opt_worstcase: pattern search (APPS), 400 evals<br/>knobs RD, VCC, RG; 3 corners -40/25/85 C<br/>O: worst noise<br/>C*: VDS margin 0.3 V, gain 25 dB, THD 1 % at 30 mV, power 30 mW<br/>ran local and pretend spot"]
        V1VER["mc_verify: LHS 200 at the optimized design<br/>A: gain, noise, VDS margin; ran local"]
        V1MC --> V1OPT --> V1VER
    end

    subgraph V2["v2: OPA1611, your JFE2325 model, audio band"]
        V2T["v2_topologies: list study of 4 topologies<br/>A: noise, THD, power, gain; ran local"]
        V2P["v2_pareto: MOGA 600 evals, 3 corners 0/25/70 C<br/>knobs n_jfet, VS, RD, RS1, CC, RDC<br/>O: worst noise, worst power<br/>C: THD 0.01 % at 50 mV*, 0.1 % at 300 mV*,<br/>VDS 0.5 V*, gain 19-21 dB*, flat 1 dB*, peak 1 dB*<br/>pretend spot; stopped at 101, resumed from restart file"]
        V2MC["v2_mc_verify: LHS 200 at the picked point<br/>A: noise, THD, power; pretend spot"]
        V2T --> V2P --> V2MC
    end

    subgraph V3["v3: OPA1692 at +-18 V, battery"]
        V3P["v3_pareto: MOGA 900 evals, 3 corners<br/>knobs n_jfet, RB, RG, RD, RS1, CC, RDC<br/>O: worst noise, power, swing<br/>C: v2 set + THD 0.1 % at 90 % of swing*<br/>pretend spot; restarted after the CG fix"]
        V3MC["v3_mc_A..D: LHS 60 each at 4 frontier points<br/>A: noise, power, swing, THD at 50 mV; pretend spot"]
        V3ST["stability bench run_stab3 on frontier points<br/>loop gain, kicks, clip: Python by hand, local, no Dakota"]
        V3P --> V3MC --> V3ST
    end

    subgraph V4["v4: no gate resistor, floating piezo, cascode"]
        V4R1["v4_pareto run 1: piezo ground-referenced<br/>died at eval 128 (driver bug, fixed)"]
        V4R3["v4_pareto runs 2-3: MOGA, piezo connection and topology added as choices<br/>(floating / bootstrapped, T4a / T4b)<br/>restarted once at eval 419; 624 evals, 0 feasible"]
        HAND["hand grid checks in Python + whatif_casc.py<br/>(BC84x cascode), local; 6 hand designs found"]
        V4C["v4_casc run 4: MOGA 1200 evals, seeded with the 6 hand designs<br/>O: worst noise, power, swing, hum*<br/>C: v3 set + 60 Hz -3 dB (yours), caps 47 uF*, start-up 3 s*<br/>pretend spot; 740 feasible, frontier picks A-D"]
        V4T["v4_mc_T, v4_mc_U: 4-sample test decks<br/>through the Fly broker and workers on this machine"]
        V4MC["v4_mc_A..D: LHS 24 each, board parasitics + tolerances<br/>A: stability only, PM, GM, LF peak, kick, step, clip, recovery, start-up<br/>stop at first failure (limits* 45 deg, 6 dB, 1 dB, 0.3, 10 %)<br/>ran on one Fly Sprite: broker + 8 workers, Dakota 6.16"]
        DIAG["diagnosis by hand, local: load-cap sweep, RISO 470,<br/>gate stopper 22/47 ohm, base stopper, CC sweep,<br/>DC operating-point fix"]
        SCH["schematics for A-D from their netlists,<br/>netlist match 21/21, 20/20"]
        V4R1 --> V4R3 --> HAND --> V4C --> V4T --> V4MC --> DIAG
        V4C --> SCH
    end

    subgraph NOW["2026-12-16: spec gate"]
        GATE["specs.json + preflight gate + self-tests + coverage<br/>v4_mcfull_A..D written: every spec measured<br/>not run yet: refused until your limits come"]
    end

    BUILD --> V1 --> V2 --> V3 --> V4 --> NOW

    NOTSTAB["Not checked during any optimization:<br/>stability, HF oscillation, recovery<br/>(only afterward, v3 bench and v4 MC)"]
    NOTPERF["Not checked in the v4 Sprite MC:<br/>gain, flatness, THD, noise, power"]
    V4C -.- NOTSTAB
    V4MC -.- NOTPERF

    classDef assumed fill:#fff4d6,stroke:#b7791f,color:#5c3d00
    classDef gap fill:#fde2e1,stroke:#c0392b,color:#7b1d14
    classDef done fill:#e6f4ea,stroke:#2e7d32,color:#1b5e20
    class V1OPT,V2P,V3P,V4C,V4MC assumed
    class NOTSTAB,NOTPERF,V4R1 gap
    class GATE done
```

| Study | Method, evals | Where it ran | Objectives | Constraints (every corner) | Checked only afterward |
|---|---|---|---|---|---|
| v1 mc_process | LHS 200 at the hand design | local; pretend spot; kill-and-restart test | none | none | gain, noise, VDS margin |
| v1 opt_worstcase | pattern search, 400 | local; pretend spot | worst noise | VDS ≥ 0.3 V*, gain ≥ 25 dB*, THD ≤ 1 % at 30 mV*, power ≤ 30 mW* | MC of the result (mc_verify) |
| v1 mc_verify | LHS 200 at the optimized design | local | none | none | gain, noise, VDS margin |
| v2_topologies | list study, 4 designs | local | none | none | noise, THD, power, gain |
| v2_pareto | MOGA, 600 | pretend spot, resumed from a restart file | worst noise, power | THD ≤ 0.01 % at 50 mV (limit yours, level*), ≤ 0.1 % at 300 mV (limit yours, level*), VDS ≥ 0.5 V*, gain 19–21 dB*, 20 kHz ≥ −1 dB*, peaking ≤ 1 dB* | MC: noise, THD, power |
| v3_pareto | MOGA, 900 | pretend spot, restarted after a circuit fix | worst noise, power, swing | v2 set + THD ≤ 0.1 % at 90 % of swing | MC: noise, power, swing, THD; hand stability bench |
| v3_mc_A..D | LHS 60 each | pretend spot | none | none | noise, power, swing, THD at 50 mV |
| v4_pareto (runs 1–3) | MOGA | pretend spot; run 1 died at 128, run 3 restarted at 419 | runs 2–3: worst noise, power, swing, hum* | v3 set + 60 Hz ≥ −3 dB (yours), caps ≤ 47 µF*, start-up ≤ 3 s* | none: 0 feasible |
| v4_casc (run 4) | MOGA, 1200, seeded with 6 hand designs | pretend spot | worst noise, power, swing, hum* | same as runs 1–3 | MC on Sprite: stability only |
| v4_mc_T, U | LHS 4, test decks | Fly broker and workers, all on this machine | none | none | stability set |
| v4_mc_A..D | LHS 24 each | one Fly Sprite, Dakota 6.16 | none | none | stability only, stop at first failure (45°*, 6 dB*, 1 dB*, 0.3*, 10 %*) |
| v4_mcfull_A..D | LHS 24 each | not run: the gate refuses them | none | none | every spec, once limits exist |

Corners: v1 used 3 (typical 25 °C, high IDSS −40 °C, low IDSS 85 °C); v2 to v4
used 3 (typical 25 °C, high 0 °C, low 70 °C), all with maximum JFET mismatch.
"Pretend spot" is `spot/local_fleet.py`: workers on this machine that are killed
at random, to show Dakota's runs survive spot interruptions. The AWS path
(SQS + EC2 spot) and the Fly Machines path were built and tested offline
but never launched on real capacity.

## 2. The pipeline as it stands now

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

### What is and isn't wired up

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
