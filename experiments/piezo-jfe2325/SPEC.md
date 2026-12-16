# Piezo preamp: spec

Battery-powered audio preamp for a piezo pickup (about 1 nF), amp close to the piezo.
`*` marks an assumption, not set by the user.

## Fixed

- Input: JFE2325 dual JFET, no gate resistor.
- Op amp: OPA1692.
- Supply: ±18 V.
- Piezo: not ground-referenced (floating or bootstrapped).
- Gain: 20 dB at 1 kHz.* Other gains to be explored later.

## Requirements

| Parameter | Requirement | Condition |
|---|---|---|
| THD | ≤ 0.01 % | 1 kHz, 10 to 100 mV rms in* |
| THD, clip onset | report only | 1 kHz, 10 mV to 10 V rms in, 5 points/decade |
| Low end | ≥ −3 dB at 60 Hz | relative to 1 kHz |
| Gain tolerance | 19 to 21 dB | 1 kHz |
| Top end | ≥ −3 dB at 20 kHz | relative to 1 kHz |
| Passband peaking | ≤ 1 dB | |
| Input noise | minimize | 20 Hz to 20 kHz*, unweighted |
| Power | minimize | |
| Clean input swing | maximize | |
| Hum | minimize | 1 V, 60 Hz via 1 pF to each terminal* |
| Largest capacitor | ≤ 47 µF | |
| JFET VDS above saturation | ≥ 0.5 V | idle |
| Phase margin | ≥ 45° | output load 10 pF to 1 nF* |
| Gain margin | ≥ 6 dB | same |
| Overshoot | ≤ 10 % | step |
| Overload recovery | ≤ 1 s | 20 kHz burst at 2× clean swing |
| Start-up | ≤ 3 s | to within 0.1 V of rest |

## Test conditions

- Piezo: 1 nF, 0.8 to 1.2 nF in Monte Carlo.*
- Corners: −40 to 70 °C, IDSS 220 to 500 µA, pinch-off −0.8 to −1.2 V, pair mismatch 5 % / 30 mV.
- Monte Carlo: datasheet ranges as ±3σ; resistors 5 % by default, 1 % or better where thin film is needed, C0G 5 %, film 10 %, electrolytic 20 %*; board parasitics.*

## Verified means

Every requirement holds at typical, at every corner, and in every Monte Carlo sample.

## Method

- Several plausible topologies are proposed and searched against these same requirements, and compared on one frontier, before any one is optimized further.*
