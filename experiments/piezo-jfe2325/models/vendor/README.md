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

**One change for ngspice** (`opa1611_ti_ngspice.lib`, made by
`scripts/setup_models.py`): TI's model marks its internal resistors noiseless
with `T_ABS=-273.15`, a PSpice idiom ngspice ignores, which made the model
report about 15 µV/√Hz. ngspice's own switch for this is `noisy=0`. After the
change the model gives 1.3 nV/√Hz at 1 kHz in a gain-of-11 test
(datasheet: 1.1 nV/√Hz), and the AD797 model gives 1.0 nV/√Hz
(datasheet: 0.9). Both need `set ngbehavior=ps` (in `.spiceinit`).

## OPA1692
`opa1692_ti.lib` is TI's model (Final 1.2, 31 Jan 2022) as supplied by the user, line endings changed only. `opa1692_ti_ngspice.lib` swaps `T_ABS=-273.15` for `noisy=0`, as for the OPA1611. Checked in ngspice with `set ngbehavior=ps`: 0.65 mA per rail, swing within 0.2 V of the rails into 10k, 5.9 nV/rtHz at a gain of 10 with 900 ohm of feedback resistance.

## Hybrid-cascode transistors (topologies 10 to 12)
Downloaded 2026-12-16 from the maker's own site (through a Sprite; this
machine's proxy refuses diodes.com), bytes unchanged, not committed:

| File | Part | Source | SHA-256 |
|---|---|---|---|
| `bc847c_diodes.spice.txt` | BC847C NPN (Diodes Inc., Gummel-Poon `DI_BC847C`) | https://www.diodes.com/spice/download/2847/BC847C.spice.txt | b6fb62cd1d8aea09969b23f1f08372d03784da9c3a57648f51f30fc896733092 |
| `2n7002_diodes.spice.txt` | 2N7002 N-MOSFET (Diodes Inc., subcircuit `N7002`, v0 2017-02-09) | https://www.diodes.com/spice/download/1941/2N7002.spice.txt | ca0fa03b0ff97da1ba91235cf8882ff82a1fe936dfa91d384ae168ec2a35f241 |

`sims/circuit.py` (`vendor_model`) reads each file and uses its model text
from the first model line through its end, unchanged: the files also carry
licence text, and the BC847C file a stray line `BJTs` that ngspice would read
as an element.

Not obtained: Nexperia's model files (BC847C, BC850C, BF862, 2N7002, BSS138,
PMBFJ310, PMBF4393) answered 403 to this machine and to the Sprites; NXP's
community page with Philips JFET models (BF556A, BFR31) answered 403 to the
Sprites; onsemi's JFET pages (J310, MMBFJ310) did not load. The BF862 model
posted on diyAudio is a modified hobbyist model, so it was not used. No model
was written by hand.
