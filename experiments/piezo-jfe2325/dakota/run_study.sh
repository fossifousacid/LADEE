#!/usr/bin/env bash
# Run one Dakota study, choosing where the simulations execute.
#
#   dakota/run_study.sh <study> <mode> [extra dakota args]
#     study : a folder dakota/<study>/ holding <study>.in; set PZ_SIM to
#             the simulator registered in spot/jobs.py
#     mode  : local     every evaluation runs ngspice on this machine
#             spotsim   evaluations go through a job queue to a pretend
#                       spot fleet on this machine that gets reclaimed at
#                       random (spot/local_fleet.py)
#             aws       evaluations go to SQS; EC2 Spot workers run them
#                       (needs spot/aws/fleet.sh deploy + up, and the
#                       variables from `spot/aws/fleet.sh env`)
#             fly       evaluations go to the broker on Fly.io; Fly Machines
#                       run them (needs spot/fly/fleet.sh setup + up, and
#                       eval "$(spot/fly/fleet.sh env)")
#             flylocal  the same broker and workers as fly, all on this
#                       machine, to test that path without Fly
#
# Dakota itself always runs here, on the head node. It never needs to
# know about spot: it just calls driver.py, and driver.py waits for the
# answer from wherever the job ran.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
STUDY=${1:?study}; MODE=${2:?mode}; shift 2
DAKOTA=${DAKOTA:-dakota}; export DAKOTA
RUN="$HERE/$STUDY/run_$MODE"
mkdir -p "$RUN"; cp "$HERE/$STUDY/$STUDY.in" "$RUN/"
# driver paths in the .in file are relative to the study folder
sed -i "s#\.\./driver\.py#$HERE/driver.py#; s#\.\./\(corners[a-z0-9_]*\.json\)#$HERE/\1#" "$RUN/$STUDY.in"
cd "$RUN"

# Preflight gate: nothing launches unless specs/preflight.py (written for
# the circuit) passes the study: every requirement in SPEC.md that applies
# is measured by this run's simulator, wired into the Dakota responses with
# its limit, and its check has been shown to tell a good design from a bad
# one. Without a gate, nothing runs.
[ -f "$HERE/../specs/preflight.py" ] || { echo "no specs/preflight.py: write the gate before running a study" >&2; exit 2; }
python3 "$HERE/../specs/preflight.py" check "$STUDY.in" --sim "${PZ_SIM:?set PZ_SIM}" | tee preflight.txt
[ "${PIPESTATUS[0]}" -eq 0 ] || { echo "preflight refused the run (see preflight.txt)" >&2; exit 2; }
# record the commit, seed, spec version and tool versions this run used
python3 "$HERE/../specs/manifest.py" start "$STUDY.in" "$PZ_SIM" "$MODE"

case "$MODE" in
  local) export PZ_DISPATCH=local ;;
  spotsim)
    export PZ_DISPATCH=dir PZ_QUEUE="$RUN/queue" PZ_LEASE_S=${PZ_LEASE_S:-3}
    rm -rf "$PZ_QUEUE"; mkdir -p "$PZ_QUEUE"; rm -f fleet.log STOP
    python3 "$HERE/../spot/local_fleet.py" --queue "$PZ_QUEUE" \
      --instances ${PZ_INSTANCES:-3} --slots ${PZ_SLOTS:-2} \
      --mean-life ${PZ_MEAN_LIFE:-6} --hard-frac 0.5 --replace-delay 1 \
      --stop-file STOP --log fleet.log --seed ${PZ_SEED:-11} &
    FLEET=$!
    trap 'touch STOP; wait $FLEET 2>/dev/null || true' EXIT ;;
  aws)
    : "${PZ_SQS_URL:?run: eval \$(spot/aws/fleet.sh env)}"
    export PZ_DISPATCH=sqs ;;
  fly)
    : "${PZ_BROKER_URL:?run: eval \"\$(spot/fly/fleet.sh env)\"}"
    : "${PZ_BROKER_TOKEN:?run: eval \"\$(spot/fly/fleet.sh env)\"}"
    export PZ_DISPATCH=http ;;
  flylocal)
    PORT=${PZ_BROKER_PORT:-18080}
    export PZ_DISPATCH=http PZ_BROKER_URL="http://127.0.0.1:$PORT"
    export PZ_BROKER_TOKEN=${PZ_BROKER_TOKEN:-$(python3 -c 'import secrets;print(secrets.token_hex(16))')}
    PZ_BROKER_IDLE_S=60 python3 "$HERE/../spot/fly/broker.py" --port "$PORT" > broker.log 2>&1 &
    BROKER=$!; sleep 1; PIDS=()
    for i in $(seq ${PZ_WORKERS:-4}); do
      python3 "$HERE/../spot/worker.py" --queue "$PZ_BROKER_URL" --idle-exit 30 > "worker$i.log" 2>&1 &
      PIDS+=($!)
    done
    trap 'kill $BROKER "${PIDS[@]}" 2>/dev/null || true' EXIT ;;
  *) echo "unknown mode $MODE" >&2; exit 2 ;;
esac

start=$(date +%s.%N)
rc=0
"$DAKOTA" -i "$STUDY.in" -o "$STUDY.out" -e "$STUDY.err" "$@" || rc=$?
echo "wall_s $(echo "$(date +%s.%N) - $start" | bc)" | tee wall.txt
# coverage at the end: what every spec actually got in this run
[ -f evals.jsonl ] && python3 "$HERE/../specs/preflight.py" report "$STUDY.in" . | tee coverage.txt
python3 "$HERE/../specs/manifest.py" end "$rc"
[ "$rc" -eq 0 ] || exit "$rc"
