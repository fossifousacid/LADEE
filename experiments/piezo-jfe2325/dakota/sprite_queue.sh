#!/bin/bash
# Run searches one after another on one Sprite, as a Sprite service. Each
# argument is one dakota/moga.py command line:
#   dakota/sprite_queue.sh "topo=1 seeds=dakota/seeds_t1_frontier.json" "topo=11" ...
# Sprites restart their services when they wake, so this resumes instead of
# starting over: a search that finished is skipped, and an interrupted one
# runs again with every evaluation already in the study store taken from
# there (the MOGA is seeded, so it asks for the same designs again).
export HOME=/home/sprite PATH=/home/sprite/.nix-profile/bin:$PATH
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(dirname "$HERE")
LOG=$HOME/queue.log DONE=$HOME/.queue_done
mkdir -p "$DONE"
# a second queue on the same Sprite: QUEUE_LOCK=$HOME/.queue2.lock
exec 9>${QUEUE_LOCK:-$HOME/.queue.lock}
flock -n 9 || { echo "queue already running"; sleep infinity; }
cd "$ROOT"
for s in "$@"; do
  tag=$(echo "$s" | tr -c 'A-Za-z0-9=._-' '_')
  [ -f "$DONE/$tag" ] && continue
  echo "$(date -u +%FT%TZ) start $s" >> "$LOG"
  # shellcheck disable=SC2086  # $s is a list of moga.py arguments
  if nix develop "path:$ROOT/nix" -c pz-dakota-python dakota/moga.py $s workers="$(nproc)" >> "$LOG" 2>&1; then
    touch "$DONE/$tag"; echo "$(date -u +%FT%TZ) done $s" >> "$LOG"
  else
    echo "$(date -u +%FT%TZ) FAILED $s" >> "$LOG"
  fi
done
echo "queue finished"; sleep infinity
