#!/usr/bin/env bash
# Any Sprite: run nproc simulation workers against the broker, then exit.
#   control Sprite:  bash spot/sprites/workers.sh http://127.0.0.1:8080
#   worker Sprite:   bash spot/sprites/workers.sh https://<control Sprite URL>
# Needs the token at ~/.pz_token (copied from the control Sprite as a file).
# Stops by itself: each worker exits after 5 idle minutes, and all of them
# after 2 hours whatever happens (PZ_IDLE_EXIT_S, PZ_MAX_HOURS).
set -euo pipefail
export PATH=/usr/bin:/bin:$PATH   # the system python3 (with numpy) ahead of any other
cd "$HOME/pz"
export PZ_BROKER_URL=${1:?broker URL} PZ_BROKER_TOKEN=$(cat "$HOME/.pz_token")
export PZ_IDLE_EXIT_S=${PZ_IDLE_EXIT_S:-300} PZ_MAX_HOURS=${PZ_MAX_HOURS:-2}
exec bash spot/fly/worker_entry.sh
