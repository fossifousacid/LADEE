# Vendor SPICE models

All vendor models, copyrighted by their makers, so the files themselves are not
in git (see `.gitignore`). Put them in this folder; `SHA256SUMS` fixes the exact
bytes, so `sha256sum -c SHA256SUMS` here checks them.

| File | Part | Source |
|---|---|---|
| `opa1692_ti.lib` | OPA1692 | TI PSpice model, Final 1.2, 31 Jan 2022 (ti.com, OPA1692 product page). Line endings changed only. |
| `jfe2325_ng.lib` | JFE2325 | TI's JFE2325 model, adapted for ngspice. |
| `opa1611_ti.lib` | OPA1611 | TI, "Final 1.1", 22 May 2018. Copy from the KiCad-Spice-Library mirror, commit 3d7c89f, `Models/uncategorized/Bordodynovs Electronics Lib/sub/OPA1611.txt` |
| `ad797_adi.sub` | AD797 | Analog Devices, Rev. A, 10/92. Same mirror, `.../sub/ad797.sub` |
| `nxp_bc848b_q.lib` | BC848B-Q | Nexperia, https://assets.nexperia.com/documents/spice-model/BC848B-Q.txt |
| `nxp_bc847qas.lib` | BC847QAS (matched dual BC847B) | Nexperia, https://assets.nexperia.com/documents/spice-model/BC847QAS.txt |
| `dio_bc847c.lib` | BC847C | Diodes Inc., https://www.diodes.com/spice/download/2847/BC847C.spice.txt, downloaded 2026-12-18 (vendor bytes; the earlier checksum was of a hand-transcribed copy) |

The mirror copies were not compared against the vendors' current downloads.

## ngspice versions

`python3 derive.py` makes these and checks every file against `SHA256SUMS`.

`dio_bc847c_ngspice.lib`: line endings stripped and the file's bare `BJTs` line commented out (ngspice would read it as a B source).

### TI op amps

`opa1692_ti_ngspice.lib` and `opa1611_ti_ngspice.lib` are made from the TI files
by text substitution only. TI marks internal resistors noiseless with
`T_ABS=-273.15`, a PSpice idiom ngspice ignores (the OPA1611 then reports about
15 µV/√Hz); ngspice's switch for this is `noisy=0`.

- `T_ABS=-273.15` → `noisy=0`
- `( TCE=0` → `(TCE=0`
- OPA1692 only: strip `\r`

Both need `set ngbehavior=ps` in `.spiceinit`. Checks after the change: OPA1611
1.3 nV/√Hz at 1 kHz, gain 11 (datasheet 1.1); AD797 1.0 nV/√Hz (datasheet 0.9);
OPA1692 0.65 mA per rail, swing within 0.2 V of the rails into 10k, 5.9 nV/√Hz
at gain 10 with 900 Ω of feedback resistance.

## Notes

- `jfe2325_ng.lib` sets `N=1` on the JFET; ngspice's JFET doesn't accept `N`
  and ignores it (1 is the default).
- The BC84x cards carry no noise spec beyond RB and junction shot noise.
  BC849/BC850 are the noise-screened BC848/BC847, so those models stand in.
