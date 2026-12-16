* THD transient (filled in by run_sim3.py), one tone per run
.include ROOT/models/vendor/opa1692_ti_ngspice.lib
.include ROOT/v4/circuit/opamps.lib
.include ROOT/v4/circuit/jfe2325_param.lib
.include WORK/params.sp
.include WORK/frontend.cir
VSP   VP 0  DC {vs}
VSN   VN 0  DC {-vs}
VPZ   PZ PZNEG  DC 0 SIN(0 AMP FREQ)
.options gmin=1e-16 SOLVER tnom=25
.temp TEMP_C
.control
set noaskquit
set wr_singlescale
tran TSTEP TSTOP 0 TSTEP
linearize v(out)
wrdata WORK/TAG.txt v(out)
.endc
.end
