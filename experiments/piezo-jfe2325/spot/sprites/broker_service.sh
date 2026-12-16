#!/usr/bin/env bash
# Control Sprite, run as a service on port 8080 (the Sprite's URL).
# Makes the queue's token the first time (never printed), then serves.
# Exits by itself after 15 idle minutes, so the Sprite can hibernate.
set -euo pipefail
export PATH=/usr/bin:/bin:$PATH   # the system python3 (with numpy) ahead of any other
cd "$HOME/pz"
TOK="$HOME/.pz_token"
[ -s "$TOK" ] || (umask 077; python3 -c 'import secrets;print(secrets.token_hex(24))' > "$TOK")
export PZ_BROKER_TOKEN=$(cat "$TOK") PZ_LEASE_S=60 PZ_BROKER_IDLE_S=${PZ_BROKER_IDLE_S:-900}
exec python3 spot/fly/broker.py --port 8080
