* ---------------------------------------------------------------------
*  Design and process parameters for the piezo front end.
*  Dakota's driver writes its own copy of this file per evaluation;
*  this one holds the hand-picked starting point.
* ---------------------------------------------------------------------
* -- supply
.param vcc   = 3.3          ; single supply [V]
* -- stage 1: JFE2325 common-source pair
.param rd    = 2.2k         ; drain resistor, each side
* -- stage 2: instrumentation amplifier, gain = 1 + 2*rf/rg
.param rf    = 10k          ; INA first-stage feedback, each side
.param rg    = 2.2k         ; INA gain-set resistor
.param cc    = 1u           ; drain coupling capacitors
.param rbias = 1Meg         ; INA input bias to VREF (sets HPF with cc)
* -- piezo sensor (Thevenin: open-circuit voltage behind Cp)
.param cpz   = 1n           ; piezo capacitance
.param rpz   = 10G          ; piezo leakage resistance
* -- JFE2325 process / mismatch (typical values; Dakota varies these)
.param idss1 = 385u   idss2 = 385u   ; IDSS of channel 1 and 2
.param vto1  = -1.1   vto2  = -1.1   ; pinch-off of channel 1 and 2
.param kf    = 1e-17                 ; 1/f coefficient (not fitted)
* -- testbench stimulus (used by sim/tb_frontend.sp only)
.param vtest_pk = 42.43m    ; 30 mV rms, 1 kHz piezo test tone for THD
