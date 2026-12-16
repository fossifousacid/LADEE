#!/usr/bin/env bash
# SUPERSEDED: the rebuild trial's Sprites are set up from nix/flake.nix (the
# single source of truth for the toolchain) by nix/setup_sprite.sh. This
# script came with the branch and is not used by those runs.
# Prepare one Sprite (control or worker) for the studies.
# Run from the folder that holds pz-min.tar.xz:
#     bash node_setup.sh worker
#     bash node_setup.sh control      (also installs Dakota, see below)
#
# Dakota on the control Sprite is downloaded by the Sprite itself:
#   1. the newest official Linux build on github.com/snl-dakota/dakota
#      releases (built on RHEL 8), checked against the sha256 digest that
#      GitHub publishes for that asset; used only if it actually runs here.
#   2. otherwise conda-forge's dakota package through micromamba (micromamba
#      from github.com/mamba-org/micromamba-releases, checked the same way;
#      the conda packages are checked by micromamba against conda-forge's
#      index). conda-forge's newest Linux build is Dakota 6.16.
# Either way the result is reachable as /opt/dakota/bin/dakota.
set -euo pipefail
ROLE=${1:-worker}
HERE=$(pwd)
SUDO=$([ "$(id -u)" = 0 ] || echo sudo)
APT="$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends"
$SUDO apt-get update -q
$APT ngspice python3 python3-numpy coreutils bc curl xz-utils ca-certificates

# gh_asset REPO REGEX -> prints "URL SHA256 TAG" of the newest stable release
# asset whose name matches REGEX and that carries a sha256 digest
gh_asset() {
  curl -fsSL "https://api.github.com/repos/$1/releases?per_page=30" | python3 -c '
import json, re, sys
rx = re.compile(sys.argv[1])
for rel in json.load(sys.stdin):
    if rel.get("draft") or rel.get("prerelease"):
        continue
    for a in rel.get("assets", []):
        d = a.get("digest") or ""
        if rx.search(a["name"]) and d.startswith("sha256:"):
            print(a["browser_download_url"], d[7:], rel["tag_name"]); sys.exit(0)
sys.exit(1)' "$2"
}

fetch_checked() {   # URL SHA256 OUTFILE
  curl -fsSL -o "$3" "$1"
  echo "$2  $3" | sha256sum -c - >/dev/null || { echo "sha256 MISMATCH for $1" >&2; rm -f "$3"; return 1; }
  echo "fetched $1  sha256 $2"
}

dakota_runs() { "$1" -v >/dev/null 2>&1; }

install_dakota_github() {
  local info url sha tag tmp dir
  info=$(gh_asset snl-dakota/dakota 'rhel8.*Linux.*x86_64.*cli.*\.tar\.gz$') || { echo "no checked Linux asset on GitHub"; return 1; }
  read -r url sha tag <<<"$info"
  tmp=$(mktemp -d)
  fetch_checked "$url" "$sha" "$tmp/dakota.tgz" || return 1
  $SUDO rm -rf /opt/dakota-gh && $SUDO mkdir -p /opt/dakota-gh
  $SUDO tar xzf "$tmp/dakota.tgz" -C /opt/dakota-gh --strip-components=1
  $APT libgfortran5 liblapack3 libblas3 libgomp1 >/dev/null || true
  if ! dakota_runs /opt/dakota-gh/bin/dakota; then
    echo "official build $tag does not run on this OS; missing:"; ldd /opt/dakota-gh/bin/dakota | grep 'not found' || true
    return 1
  fi
  echo "DAKOTA_SOURCE github $tag $url sha256=$sha"
  link_dakota /opt/dakota-gh/bin/dakota
}

install_dakota_conda() {
  local info url sha tag
  info=$(gh_asset mamba-org/micromamba-releases '^micromamba-linux-64$') || { echo "no checked micromamba asset"; return 1; }
  read -r url sha tag <<<"$info"
  fetch_checked "$url" "$sha" "$HOME/micromamba" && chmod +x "$HOME/micromamba"
  $SUDO "$HOME/micromamba" create -y -q -r /opt/mamba -p /opt/dakota-conda -c conda-forge --override-channels dakota
  dakota_runs /opt/dakota-conda/bin/dakota || { echo "conda-forge dakota does not run"; return 1; }
  echo "DAKOTA_SOURCE conda-forge $(/opt/dakota-conda/bin/dakota -v | head -1)  (micromamba $tag sha256=$sha)"
  link_dakota /opt/dakota-conda/bin/dakota
}

link_dakota() {
  $SUDO mkdir -p /opt/dakota/bin
  printf '#!/bin/sh\nexec %s "$@"\n' "$1" | $SUDO tee /opt/dakota/bin/dakota >/dev/null
  $SUDO chmod +x /opt/dakota/bin/dakota
}

if [ "$ROLE" = control ]; then
  install_dakota_github || install_dakota_conda || { echo "SETUP FAILED: no Dakota" >&2; exit 1; }
  /opt/dakota/bin/dakota -v | head -1
fi
mkdir -p "$HOME/pz" && tar xJf "$HERE/pz-min.tar.xz" -C "$HOME/pz"
echo "ngspice: $(ngspice -v 2>/dev/null | grep -o 'ngspice-[0-9]*' | head -1)   python: $(python3 -V)   numpy: $(python3 -c 'import numpy;print(numpy.__version__)')   cores: $(nproc)"
echo "SETUP OK ($ROLE)"
