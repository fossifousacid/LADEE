# Overload recovery, 2026-12-19

Single-ended hybrid cascode, 19.9 dB front point (eval 89 of runs/opt3_sh), the SPEC.md overload
burst (20 kHz, 1-6 ms, 2x the clean swing = 2.4 V rms at the input). Offset from rest after the
burst:

| Node | 6.5 ms | 0.1 s | 0.4 s | 1.0 s | 1.5 s |
|---|---|---|---|---|---|
| Gate (PZP) | -12 mV | -30 mV | -61 mV | -89 mV | -101 mV |
| Collector (C) | +0.26 V | +0.48 V | +0.94 V | +1.37 V | +1.55 V |
| U1 output (O1) | +1.44 V | +1.25 V | +0.91 V | +0.57 V | +0.42 V |
| OUT | +127 mV | 0 | 0 | 0 | 0 |

The measured "recovery" (12 ms) is the 60 Hz high-pass settling at OUT, which hides the shift
inside the loop. The loop has not recovered after 1.5 s.

Cause: charge trapped on the gate. While U1 is on its rails the charge loop is open, the gate
follows the piezo, and the JFE2325's S->G diode clamps the positive peaks only, pumping charge
off the gate. Nothing returns it: the gate's only DC path is that (now reverse-biased) diode,
and CC/RA (1 s) leave the loop open at DC. As O1 relaxes, CF couples it into the gate, so the
gate keeps falling; 100 mV at the gate moves the JFET current ~0.15 mA and the collector 1.5 V.

Possibilities (structural; Dakota sizes whichever is added):
1. Measurement: judge recovery at every op-amp output, not only OUT, so the test catches this.
2. Symmetric clamp: an external low-leakage diode gate-to-source, opposite to the built-in one.
   Symmetric overloads then trap ~no charge; asymmetric slaps still trap some. Cost: its
   capacitance and leakage at the gate (shot noise matters near 60 Hz, not at 1 kHz).
3. Reset switch: a low-capacitance, high-off-impedance FET or analog switch, closed briefly
   after an overload (detector on U1's output near the rails) and at power-up. Places to try:
   gate to source, or across CF (also clears CF's charge, which otherwise drags the gate as O1
   relaxes). To check: charge injection on opening (1 pC into ~1.1 nF is ~1 mV), off leakage
   and its noise, the click a reset makes, and how long it must stay closed for C and A to
   settle. Between resets the gate drifts only by leakage into ~1.1 nF (~1 mV/s per pA).
4. Keep the loop from railing: a limiter ahead of U1. Weak: if the loop cannot follow, the
   error still lands on the gate.
5. Bleed the gate to a DC servo through a very high resistance: the classic charge-amp fix, but
   it is the gate resistor the spec rules out.
