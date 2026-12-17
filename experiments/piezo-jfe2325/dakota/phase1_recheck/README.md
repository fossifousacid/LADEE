# Phase-1 designs A to E, rechecked on the fixed simulator

Phase 1 searched topology 1 only (moga_opt) and named five frontier designs, A to E.
The simulator was fixed after that (commit a3c369c: the op-amps-alone step and the
gate-balance range). These five designs were run again at the optimizer's 5 corners
on the fixed simulator by `recheck.py` (stored as study `phase1_recheck`), so they can sit on the combined frontier with
the phase-2 searches. All five are feasible. design_X.json holds each design's values,
read from results/X/SCHEMATIC.md (A and B match their design.json exactly).
