#!/usr/bin/env bash
# Command of a worker Machine. Runs one worker per vCPU against the broker,
# and makes sure the Machine ends (and, started with --rm, is destroyed)
# however the run goes:
#   - each worker exits after PZ_IDLE_EXIT_S with no job (default 300 s)
#   - the whole Machine ends after PZ_MAX_HOURS (default 2 h), work or not
set -u
URL=${PZ_BROKER_URL:?PZ_BROKER_URL}
: "${PZ_BROKER_TOKEN:?PZ_BROKER_TOKEN}"
N=${PZ_WORKERS:-$(nproc)}
IDLE=${PZ_IDLE_EXIT_S:-300}
MAXH=${PZ_MAX_HOURS:-2}
echo "worker machine: $N workers -> $URL, idle exit ${IDLE}s, hard stop ${MAXH}h"
pids=()
for i in $(seq 1 "$N"); do
  timeout --signal=TERM --kill-after=30 "${MAXH}h" \
    python3 spot/worker.py --queue "$URL" --idle-exit "$IDLE" &
  pids+=($!)
done
wait "${pids[@]}"
echo "all workers done; machine exits"
