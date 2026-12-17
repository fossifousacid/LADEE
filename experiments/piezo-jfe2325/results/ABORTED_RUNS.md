# Stopped search runs (kept for the record)

The search stored as study `moga_opt` is the one the results come from. Four
earlier starts were stopped after a few minutes each and are kept unchanged,
because LESSONS.md asks for every run to be on record: they are studies
`moga_opt_aborted_1` to `_4` in results/studies.sqlite (imported from the old
dakota/moga_opt/run_aborted_N folders, with their Dakota input, manifest and
output). None of their designs is used.

- run_aborted_1: 10 designs. RF and RX were free variables, so almost every
  random design missed the 19 to 21 dB gain window. Fixed by searching RF/RS
  and RX/RY ratios rounded to buildable values.
- run_aborted_2: 4 designs. A cold-corner design failed its step test because
  the transient deck's rest point differed from the AC deck's by 0.7 % at one
  drain (limit then 10 mV). Limit changed to 10 mV or 2 %, whichever is larger.
- run_aborted_3: 18 designs. Some start-up runs crawled for over 20 minutes.
  Start-up, recovery and THD runs were given 60 s, 120 s and 90 s limits.
- run_aborted_4: 39 designs. One step run with no limit held a whole
  generation for 25 minutes. Every remaining run was capped at 120 s.

After each change, specs/preflight.py separate was rerun and every
requirement check still told the known good design from the known bad one.
