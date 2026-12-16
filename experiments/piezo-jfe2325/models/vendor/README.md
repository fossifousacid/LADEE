# Vendor op-amp models

| File | Part | Author (from the file's own header) | Where this copy came from |
|---|---|---|---|
| `opa1611_ti.lib` | OPA1611 | Texas Instruments, 22 May 2018, "Final 1.1", Green-Williams-Lis macromodel | GitHub mirror `kicad-spice-library/kicad-spice-library`, commit 3d7c89f, file `Models/uncategorized/Bordodynovs Electronics Lib/sub/OPA1611.txt` |
| `ad797_adi.sub` | AD797 | Analog Devices, Rev. A, 10/92 | same mirror, `.../sub/ad797.sub` |

**Why a mirror:** ti.com and analog.com are blocked from the machine this was
built on (the network proxy refuses them). These copies are the vendors' own
model text as redistributed in that public repository; they were *not*
compared against the vendors' current downloads. `SHA256SUMS` fixes the
exact bytes used. If you can download the models from TI and ADI directly,
drop them in here and diff.

**One change for ngspice** (`opa1611_ti_ngspice.lib`, made by a `sed` line,
see `../../v2/README.md`): TI's model marks its internal resistors noiseless
with `T_ABS=-273.15`, a PSpice idiom ngspice ignores, which made the model
report about 15 µV/√Hz. ngspice's own switch for this is `noisy=0`. After the
change the model gives 1.3 nV/√Hz at 1 kHz in a gain-of-11 test
(datasheet: 1.1 nV/√Hz), and the AD797 model gives 1.0 nV/√Hz
(datasheet: 0.9). Both need `set ngbehavior=ps` (in `.spiceinit`).

## OPA1692
`opa1692_ti.lib` is TI's model (Final 1.2, 31 Jan 2022) as supplied by the user, line endings changed only. `opa1692_ti_ngspice.lib` swaps `T_ABS=-273.15` for `noisy=0`, as for the OPA1611. Checked in ngspice with `set ngbehavior=ps`: 0.65 mA per rail, swing within 0.2 V of the rails into 10k, 5.9 nV/rtHz at a gain of 10 with 900 ohm of feedback resistance.
