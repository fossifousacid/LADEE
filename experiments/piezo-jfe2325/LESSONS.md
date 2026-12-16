# Lessons

Process lessons for building a design from SPEC.md.

## Spec

- Check every fixed choice in the netlist before simulating: both rails
  used, no forbidden parts, the named parts.
- Mark every value you choose as an assumption. Never fill a missing limit
  to get a study through.
- Keep part values buildable even where the spec sets no limit.

## Verification

- Every study checks every requirement it claims. List each requirement
  and the measurement that covers it before running.
- Check the checks: one design that should pass, one change that should
  fail, and a clear gap between them.
- Constrain stability inside the optimizer, not only afterwards.
- Run the cheapest checks first, and stop a sample at its first failure.
- Use both corners and Monte Carlo. Corners miss combinations.
- Simulate board parasitics: lead and trace inductance, pad capacitance,
  capacitor ESR and ESL, supply leads, output load.
- Record the spec version, code commit, tool versions and seed with every
  run.

## Simulation

- In ngspice, `M` is milli. Use `meg`.
- Verify the THD measurement on a signal with known distortion.
- Refer noise to the input with the mid-band gain, not the gain at each
  frequency.
- Cross-check loop-gain probes against the closed-loop response.
- Check start-up with its own transient from 0 V.
- Treat a DC operating point that won't converge as a failure, never as a
  dropped sample.
- Vendor models have limits. Check each model in the analyses you need
  (AC, noise, large-signal transient) before relying on it, and check
  leakage-driven bias at the temperature extremes.

## Dakota

- The analysis driver always writes a results file, with a failure value
  when the simulation fails.
- Log every evaluation's measurements before scoring.
- Keep the restart file and resume from it.
- Seed a genetic algorithm with a few hand-checked designs.
- Deliver a Pareto frontier with representative points. Don't pick for
  the user.

## Spot capacity

- Batch many short simulations per job.
- Use leased work items with timeouts, so jobs lost with a worker come
  back.
- No cloud spending or new accounts without the user's yes.

## Repo

- Keep vendor models out of the repo. Fetch and checksum them with the
  setup script.
- When a part or model can't be found, say where you looked. Don't
  substitute another part without saying so.
