#!/bin/bash
# Run studies one after another on one Sprite, as a Sprite service:
#   dakota/sprite_queue.sh moga_t1 moga_t11 ...
# Sprites restart their services when they wake, so this resumes instead of
# starting over: a study with run_local/DONE is skipped, and an interrupted
# one restarts from its Dakota restart file (only the missing evaluations run).
export HOME=/home/sprite PATH=/home/sprite/.nix-profile/bin:$PATH
HERE=$(cd "$(dirname "$0")" && pwd)
# a second queue on the same Sprite: QUEUE_LOCK=$HOME/.queue2.lock
exec 9>${QUEUE_LOCK:-$HOME/.queue.lock}
flock -n 9 || { echo "queue already running"; sleep infinity; }
for s in "$@"; do
  R=$HERE/$s/run_local
  [ -f "$R/DONE" ] && continue
  # one queue per study at a time, even when two queues list it
  exec 8>"$HERE/$s/.study.lock"
  flock -n 8 || { echo "$(date -u +%FT%TZ) $s is running in another queue, skipped" >> "$HERE/$s/queue.log"; continue; }
  extra=""
  if [ -s "$R/dakota.rst" ]; then
    prev=$R/prev_$(date +%s).rst; mv "$R/dakota.rst" "$prev"
    extra="-read_restart $prev"
    echo "$(date -u +%FT%TZ) resume $s from $prev" >> "$HERE/$s/queue.log"
  fi
  echo "$(date -u +%FT%TZ) start $s" >> "$HERE/$s/queue.log"
  if nix develop "path:$HERE/../nix" -c env PZ_SIM=piezo \
      "$HERE/run_study.sh" "$s" local $extra \
      >> "$HERE/$s/queue.log" 2>&1; then
    touch "$R/DONE"; echo "$(date -u +%FT%TZ) done $s" >> "$HERE/$s/queue.log"
  else
    echo "$(date -u +%FT%TZ) FAILED $s" >> "$HERE/$s/queue.log"
  fi
done
echo "queue finished"; sleep infinity
