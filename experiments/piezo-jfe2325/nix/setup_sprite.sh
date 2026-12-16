#!/bin/bash
# Set up one Fly Sprite with the pinned toolchain. Run as a Sprite service
# (background jobs started from a plain exec are killed when the exec ends).
#   1. single-user Nix, then the pinned shell in nix/shell.nix, all from binary
#      caches (cache.nixos.org, and nix/cache for the KLU ngspice)
#   2. Dakota 6.16.0 from conda-forge with micromamba (nixpkgs has no Dakota)
# Writes ~/setup.done and ~/nixenv/versions.txt, or ~/setup.failed.
export HOME=/home/sprite USER=sprite
export PATH=$HOME/.nix-profile/bin:$HOME/bin:$PATH
HERE=$(cd "$(dirname "$0")" && pwd)
# Sprites restart every defined service when they wake, so two service names
# can run this at once. Only one may work; the other just waits.
exec 9>$HOME/.setup.lock
flock -n 9 || { echo "setup already running"; sleep infinity; }
rm -f $HOME/setup.done $HOME/setup.failed
if ! command -v nix-build >/dev/null; then
  sudo install -d -m755 -o sprite -g sprite /nix
  curl -sL -o $HOME/nix-install.sh https://nixos.org/nix/install
  sh $HOME/nix-install.sh --no-daemon --yes > $HOME/nix-install.log 2>&1
fi
mkdir -p $HOME/nixenv && cp "$HERE/shell.nix" $HOME/nixenv/shell.nix
mkdir -p $HOME/.config/nix && cp "$HERE/nix.conf" $HOME/.config/nix/nix.conf
cd $HOME/nixenv
# ngspice comes from the cache in nix/cache; --max-jobs 0 makes this fail
# rather than compile it, so a setup that succeeds compiled nothing.
( nix-build shell.nix -A ngspiceKlu --no-out-link --max-jobs 0 &&
  nix-build shell.nix -A inputDerivation -o env ) > build.log 2>&1 & P1=$!
( export MAMBA_ROOT_PREFIX=$HOME/mamba
  if [ ! -x $HOME/bin/micromamba ]; then
    mkdir -p $HOME/bin
    curl -sL https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C $HOME bin/micromamba
  fi
  [ -x $HOME/dakota-env/bin/dakota ] || micromamba create -y -p $HOME/dakota-env \
     -c conda-forge --override-channels "$(grep -v '^#' "$HERE/dakota-conda.txt")" > $HOME/dk.log 2>&1 ) & P2=$!
wait $P1; R1=$?; wait $P2
if [ $R1 = 0 ] && [ -x $HOME/dakota-env/bin/dakota ]; then
  nix-shell shell.nix --run 'ngspice -v 2>&1 | grep -Ei "ngspice-|solver"; python3 -c "import sys,numpy,scipy,matplotlib;print(\"python\",sys.version.split()[0],\"numpy\",numpy.__version__,\"scipy\",scipy.__version__,\"matplotlib\",matplotlib.__version__)"; git --version' > versions.txt 2>&1
  $HOME/dakota-env/bin/dakota -v | head -1 >> versions.txt 2>&1
  touch $HOME/setup.done
else
  echo "nix=$R1" > $HOME/setup.failed
fi
echo finished; sleep infinity
