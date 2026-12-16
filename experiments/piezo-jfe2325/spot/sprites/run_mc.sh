#!/usr/bin/env bash
# Control Sprite: run the Monte Carlo studies through the broker, all at
# once, then write ~/pz-results.csv (one line per sample, a few KB) and
# pack everything into ~/pz-results.tgz.
#   bash spot/sprites/run_mc.sh A B C D
set -euo pipefail
export PATH=/usr/bin:/bin:$PATH   # the system python3 (with numpy) ahead of any other
cd "$HOME/pz"
export PATH=/opt/dakota/bin:$PATH PZ_SIM=v4stab
export PZ_BROKER_URL=http://127.0.0.1:8080 PZ_BROKER_TOKEN=$(cat "$HOME/.pz_token")
# RESUME=1: reuse every sample already finished in an earlier, stopped run
# (Dakota's restart file), so only the missing ones are simulated
pids=()
for L in "$@"; do
  args=()
  R=dakota/v4_mc_$L/run_fly
  if [ "${RESUME:-0}" = 1 ] && [ -s "$R/dakota.rst" ]; then
    cp "$R/dakota.rst" "$R/done_$(date +%H%M%S).rst"; cp "$R/dakota.rst" "$R/done.rst"
    args=(-read_restart done.rst)
  fi
  dakota/run_study.sh "v4_mc_$L" fly "${args[@]}" > "$HOME/mc_$L.log" 2>&1 & pids+=($!)
done
rc=0; for p in "${pids[@]}"; do wait "$p" || rc=1; done
python3 spot/sprites/summarize.py "$@" > "$HOME/pz-results.csv" || rc=1
tar czf "$HOME/pz-results.tgz" $(for L in "$@"; do echo dakota/v4_mc_$L/run_fly; done) -C "$HOME" $(cd "$HOME"; ls mc_*.log)
echo "RESULTS $HOME/pz-results.csv ($(wc -c < "$HOME/pz-results.csv") bytes)  full: $HOME/pz-results.tgz  exit=$rc"
