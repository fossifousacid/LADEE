#!/usr/bin/env bash
# Run the Dakota studies' simulations on Fly.io Machines. Needs flyctl,
# logged in (`fly auth login`). Run it from the repository root.
#
#   spot/fly/fleet.sh setup             create the app, its token secret, deploy the broker
#   spot/fly/fleet.sh env               print the exports Dakota's driver needs
#   spot/fly/fleet.sh up 4              start 4 worker Machines (they cost money while running)
#   spot/fly/fleet.sh status            queue counts and worker Machines
#   spot/fly/fleet.sh down              destroy every worker Machine now
#   spot/fly/fleet.sh cost 4 1.5        what 4 Machines for 1.5 h cost
#   spot/fly/fleet.sh delete            remove the app and everything in it
#
# Limits, so nothing keeps billing:
#   PZ_FLY_MAX_MACHINES  most worker Machines `up` will ever have running (default 4)
#   PZ_MAX_HOURS         each worker Machine ends itself after this (default 2)
#   PZ_IDLE_EXIT_S       a worker with no job for this long exits (default 300);
#                        when all its workers exit the Machine ends and, started
#                        with --rm, is destroyed
#   the broker Machine stops when idle (fly.toml) and exits after 15 idle minutes
#
# Settings: PZ_FLY_APP (default pz-sim-<your user>), PZ_FLY_REGION (default iad),
#           PZ_FLY_SIZE (default performance-8x: 8 dedicated vCPU, 16 GB)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
FLY=${FLY:-fly}
APP=${PZ_FLY_APP:-pz-sim-$(whoami | tr -cd 'a-z0-9-' | cut -c1-20)}
REGION=${PZ_FLY_REGION:-iad}
SIZE=${PZ_FLY_SIZE:-performance-8x}
MAXM=${PZ_FLY_MAX_MACHINES:-4}
MAXH=${PZ_MAX_HOURS:-2}
IDLE=${PZ_IDLE_EXIT_S:-300}
TOKEN_FILE=${PZ_TOKEN_FILE:-$HOME/.config/pz-fly/$APP.token}
LABEL_FILE=$(dirname "$TOKEN_FILE")/$APP.image
cd "$ROOT"

workers() {   # ids of this app's worker Machines (metadata role=pz-worker)
  "$FLY" machine list -a "$APP" --json \
    | python3 -c 'import json,sys; [print(m["id"]) for m in json.load(sys.stdin) if (m.get("config") or {}).get("metadata",{}).get("role")=="pz-worker" and m.get("state") not in ("destroyed","destroying")]'
}
token() { [ -s "$TOKEN_FILE" ] || { echo "no token at $TOKEN_FILE: run setup first" >&2; exit 1; }; cat "$TOKEN_FILE"; }

case "${1:-}" in
  setup)
    "$FLY" apps create "$APP" 2>/dev/null || echo "(app $APP exists)"
    if [ ! -s "$TOKEN_FILE" ]; then
      mkdir -p "$(dirname "$TOKEN_FILE")"; umask 077
      python3 -c 'import secrets; print(secrets.token_hex(24))' > "$TOKEN_FILE"
    fi
    # the token goes from this file to Fly's secret store; it is never printed
    printf 'PZ_BROKER_TOKEN=%s\n' "$(cat "$TOKEN_FILE")" | "$FLY" secrets import -a "$APP" --stage
    LABEL=pz-$(date +%Y%m%d-%H%M%S)
    "$FLY" deploy -a "$APP" -c spot/fly/fly.toml --dockerfile spot/fly/Dockerfile \
      --primary-region "$REGION" --ha=false --image-label "$LABEL" .
    echo "registry.fly.io/$APP:$LABEL" > "$LABEL_FILE"
    echo "broker deployed: https://$APP.fly.dev  (image registry.fly.io/$APP:$LABEL)" ;;
  env)
    echo "export PZ_DISPATCH=http"
    echo "export PZ_BROKER_URL=https://$APP.fly.dev"
    echo "export PZ_BROKER_TOKEN=\$(cat $TOKEN_FILE)" ;;
  up)
    n=${2:?how many worker Machines}
    have=$(workers | wc -l)
    if [ $((have + n)) -gt "$MAXM" ]; then
      echo "refusing: $have running + $n asked > cap PZ_FLY_MAX_MACHINES=$MAXM" >&2; exit 1
    fi
    tok=$(token)
    [ -s "$LABEL_FILE" ] || { echo "no image recorded: run setup first" >&2; exit 1; }
    image=$(cat "$LABEL_FILE")
    for i in $(seq 1 "$n"); do
      # the token is passed as an env var of the Machine (visible to the app's
      # owner only); --rm destroys the Machine when its command ends
      "$FLY" machine run "$image" spot/fly/worker_entry.sh \
        -a "$APP" -r "$REGION" --vm-size "$SIZE" --rm --restart no --detach \
        -m role=pz-worker \
        -e PZ_BROKER_URL="https://$APP.fly.dev" -e PZ_BROKER_TOKEN="$tok" \
        -e PZ_MAX_HOURS="$MAXH" -e PZ_IDLE_EXIT_S="$IDLE"
    done
    echo "$n worker Machine(s) started ($SIZE, end by themselves after ${IDLE}s idle or ${MAXH}h)" ;;
  status)
    tok=$(token)
    python3 - "$APP" "$tok" <<'PY'
import sys, json, urllib.request
app, tok = sys.argv[1:3]
req = urllib.request.Request(f'https://{app}.fly.dev/stats', headers={'Authorization': f'Bearer {tok}'})
try:
    print('queue:', json.dumps(json.load(urllib.request.urlopen(req, timeout=40))))
except Exception as e:
    print('queue: broker not answering:', e)
PY
    echo "worker Machines:"; workers | sed 's/^/  /' ;;
  down)
    for id in $(workers); do "$FLY" machine destroy "$id" -a "$APP" --force; done
    echo "worker Machines remaining: $(workers | wc -l)" ;;
  cost)
    python3 spot/fly/cost_fly.py --machines "${2:?machines}" --hours "${3:?hours}" --size "$SIZE" ;;
  delete)
    "$FLY" apps destroy "$APP" ;;
  *) sed -n '2,24p' "$0"; exit 1 ;;
esac
