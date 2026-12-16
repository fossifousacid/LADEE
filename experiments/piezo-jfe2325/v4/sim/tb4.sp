* =====================================================================
*  v4 testbench (filled in by v4/sim/run_sim4.py). Noise: 20 Hz .. 20 kHz.
*  Low end: -3 dB at 60 Hz allowed (the user's spec); peaking checked from 0.01 Hz. Prints "RESULT name value"
*  lines and writes spectra / waveforms for Python to post-process.
* =====================================================================
.include ROOT/models/vendor/opa1692_ti_ngspice.lib
.include ROOT/v4/circuit/opamps.lib
.include ROOT/v4/circuit/jfe2325_param.lib
.include WORK/params.sp
.include WORK/frontend.cir

VSP   VP 0  DC {vs} AC 0
VSN   VN 0  DC {-vs}
VPZ   PZ PZNEG  DC 0 AC 1 SIN(0 {vtest_pk} {ftest})

.options gmin=1e-16 reltol=1e-5 vntol=1e-9 abstol=1e-14 tnom=25
.temp TEMP_C

.control
set noaskquit
set wr_singlescale
set wr_vecnames
op
let ip = -i(vsp)
let in = i(vsn)
echo "RESULT isup_p $&ip"
echo "RESULT isup_n $&in"
OP_PRINTS
let vout_dc = v(out)
echo "RESULT vout_dc $&vout_dc"

ac dec 40 0.01 100Meg
let gdb = vdb(out)
meas ac g1k  find gdb at=1k
meas ac g20  find gdb at=20
meas ac g60  find gdb at=60
meas ac g20k find gdb at=20k
meas ac gpk  max gdb from=0.01 to=100Meg
let g3 = g1k - 3
meas ac f_lp when gdb=g3 fall=last
echo "RESULT gain_db $&g1k"
echo "RESULT g20_db $&g20"
echo "RESULT g60_db $&g60"
echo "RESULT g20k_db $&g20k"
echo "RESULT gpk_db $&gpk"
echo "RESULT f_lp $&f_lp"

noise v(out) vpz dec 50 20 20k 1
setplot noise1
wrdata WORK/noise.txt inoise_spectrum onoise_spectrum
setplot noise2
let in_uV = inoise_total*1e6
echo "RESULT noise_in_uVrms $&in_uV"
NOISE_BREAKDOWN
.endc
.end
