opa1692 output limits at +-18 V
.include /home/user/piezo/models/vendor/opa1692_ti_ngspice.lib
VP VP 0 18
VN VN 0 -18
VIN IN 0 0
XU IN OUT VP VN OUT OPA1692
RL OUT 0 {rl}
.param rl=10k
.control
op
print -i(VP) i(VN)
foreach r 100k 10k 2k 1k 500 300 200
  alterparam rl=$r
  reset
  dc VIN -19 19 0.05
  let vo=v(out)
  let io=v(out)/$r
  print $r vecmax(vo) vecmin(vo) vecmax(io) vecmin(io)
end
.endc
.end
