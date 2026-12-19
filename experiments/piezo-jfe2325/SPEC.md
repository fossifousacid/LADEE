# Piezo preamp: spec

Battery-powered audio preamp for a piezo pickup (about 1 nF), amp close to the piezo.
`*` marks an assumption, not set by the user.

## Fixed

- Input: JFE2325 dual JFET, no gate resistor.
- Op amp: OPA1692.
- Supply: ±18 V.
- Piezo: not ground-referenced (floating or bootstrapped).
- Gain: anywhere from 0 to 40 dB at 1 kHz; no fixed target.
- Response: band-pass, about 60 Hz to 20 kHz. Filter order on each side is open (for Dakota
  to choose); positive and negative feedback may both be used to shape it.

## Part notes

- JFE2325 has a built-in diode from source to gate, so each gate biases itself near its
  source. Gate bias resistors are not needed unless they are there for filtering. (In TI's
  model the gates settle at VGS ≈ +0.1 V with no bias resistor.)
- TI's JFE2325 model leaks from drain to gate, rising steeply with VDS: about 2 GΩ at 10 V,
  negligible at 3 V. The model's leakage carries no noise.

## Requirements

| Parameter | Requirement | Condition |
|---|---|---|
| THD | ≤ 0.01 % | 1 kHz, 10 to 100 mV rms in* |
| THD, clip onset | report only | 1 kHz, 10 mV to 10 V rms in, 5 points/decade |
| Gain | 0 to 40 dB | 1 kHz |
| Gain tolerance | within ±1 dB of typical* | 1 kHz, corners and Monte Carlo |
| Low corner (−3 dB) | 48 to 72 Hz | relative to 1 kHz; rolls off below |
| High corner (−3 dB) | 16 to 24 kHz | relative to 1 kHz; rolls off above |
| Passband flatness | within ±1 dB of 1 kHz | 120 Hz to 10 kHz* |
| Passband peaking | ≤ 1 dB | anywhere, relative to 1 kHz |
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
