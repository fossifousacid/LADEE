* =====================================================================
*  Testbench: piezo front end. Runs OP, AC (gain, PSRR), NOISE and a
*  1 kHz transient with THD, then prints "RESULT <name> <value>" lines
*  that dakota/driver.py parses. Run from the project root:
*      ngspice -b sim/tb_frontend.sp
* =====================================================================
.include models/jfe2325_fitted.lib
.include models/opamp_generic.lib
.include PARAMS_FILE
.include circuit/piezo_frontend.cir

* supply: DC plus a 1 V AC tone used only by the PSRR run
VSUP  VCC 0  DC {vcc} AC 0
* piezo open-circuit voltage: 1 V AC for gain/noise; sine of amplitude
* vtest_pk (default 42.4 mV = 30 mV rms) at 1 kHz for THD and swing
VPZ   PZ_INT PZ_N  DC 0 AC 1 SIN(0 {vtest_pk} 1k)

.options gmin=1e-15 reltol=1e-4 tnom=25
.temp TEMP_C

.control
set noaskquit
set wr_singlescale
* ---------------- operating point
op
let id1 = (v(vcc)-v(d1))/@rd1[resistance]
let id2 = (v(vcc)-v(d2))/@rd2[resistance]
let isup = -i(vsup)
print id1 id2 isup v(d1) v(d2) v(pz_p) v(pz_n) v(out) v(vref)
let vgs1 = v(pz_p)
let vds1 = v(d1)
let vds2 = v(d2)
let vdsmin = vds1
if vds2 lt vds1
  let vdsmin = vds2
end
echo "RESULT id1 $&id1"
echo "RESULT id2 $&id2"
echo "RESULT isup $&isup"
echo "RESULT vgs1 $&vgs1"
echo "RESULT vds_min $&vdsmin"
let vout_dc = v(out)
echo "RESULT vout_dc $&vout_dc"

* ---------------- AC: differential gain from piezo open-circuit voltage
ac dec 50 0.01 10Meg
let gdb = vdb(out)
meas ac gain_1k   find gdb at=1k
meas ac gmax      max gdb
let g3 = gmax - 3
meas ac f_hp      when gdb=g3 rise=1
meas ac f_lp      when gdb=g3 fall=1
echo "RESULT gain_db $&gain_1k"
set g1k = "$&gain_1k"
echo "RESULT f_hp $&f_hp"
echo "RESULT f_lp $&f_lp"
wrdata OUTDIR/out_ac.txt vdb(out) vp(out)

* ---------------- PSRR: 1 V AC on the supply, piezo AC off
alter vpz ac = 0
alter vsup ac = 1
ac dec 20 10 100k
let psr = vdb(out)
meas ac psr_1k find psr at=1k
let psrr_1k = $g1k - psr_1k
echo "RESULT psrr_db $&psrr_1k"
alter vsup ac = 0
alter vpz ac = 1

* ---------------- NOISE: integrated, input-referred to VPZ, 10 Hz..10 kHz
noise v(out) vpz dec 50 10 10k 1
let in_uV = inoise_total*1e6
let on_uV = onoise_total*1e6
echo "RESULT noise_in_uVrms $&in_uV"
echo "RESULT noise_out_uVrms $&on_uV"
* breakdown: share of output noise power by device group
let p_tot = onoise_total^2
let p_jfet = (onoise_total_j.xj1.j1^2 + onoise_total_j.xj2.j1^2)/p_tot*100
let p_rd = (onoise_total_rd1^2 + onoise_total_rd2^2)/p_tot*100
let p_opa = (onoise_total_r.xu1.rnoise^2 + onoise_total_r.xu2.rnoise^2 + onoise_total_r.xu3.rnoise^2)/p_tot*100
echo "RESULT noise_share_jfet_pct $&p_jfet"
echo "RESULT noise_share_rd_pct $&p_rd"
echo "RESULT noise_share_opamp_pct $&p_opa"
* full spectrum for the plot
noise v(out) vpz dec 20 1 100k
setplot previous
wrdata OUTDIR/out_noise.txt inoise_spectrum onoise_spectrum

* ---------------- TRAN: 10 mV rms, 1 kHz on the piezo; THD at OUT
tran 2u 12m 2m
fourier 1k v(out)
meas tran vpp pp v(out) from=4m to=12m
echo "RESULT vout_pp $&vpp"
wrdata OUTDIR/out_tran.txt v(out) v(pz_p) v(pz_n) v(d1) v(d2)
.endc
.end
