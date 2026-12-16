opa1692 output limits at +-18 V, inverting so CM stays at 0
.include /home/user/piezo/models/vendor/opa1692_ti_ngspice.lib
VP VP 0 18
VN VN 0 -18
VIN IN 0 0
R1 IN INN 100k
R2 INN OUT 100k
XU 0 INN VP VN OUT OPA1692
RL OUT 0 {rl}
.param rl=1meg
.control
op
print -i(VP) i(VN)
foreach r 1meg 10k 2k 1k 500 300 200 100
  alterparam rl=$r
  reset
  dc VIN -19 19 0.05
  let vo=v(out)
  let io=v(out)/$r
  print vecmax(vo) vecmin(vo) vecmax(io) vecmin(io)
end
.endc
.end
