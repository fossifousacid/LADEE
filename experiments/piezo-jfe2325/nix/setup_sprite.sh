#!/bin/bash
# Set up one Fly Sprite from nix/flake.nix, the single source of truth for
# the toolchain. Run as a Sprite service (background jobs started from a plain
# exec are killed when the exec ends). Nothing here names a version: the flake
# and flake.lock do. The only thing outside the flake is the Nix installer.
#   1. single-user Nix, with flakes on
#   2. the flake's ngspice, from its binary cache with local builds forbidden
#      (so a setup that succeeds compiled nothing), then its dev shell
#   3. Dakota 7, compiled from the flake's pinned source release (the one
#      step that compiles: about an hour on 8 cores)
# Writes ~/setup.done and ~/nixenv/versions.txt, or ~/setup.failed.
export HOME=/home/sprite USER=sprite
export PATH=$HOME/.nix-profile/bin:$PATH
HERE=$(cd "$(dirname "$0")" && pwd)
FLAKE=path:$HERE
# Sprites restart every defined service when they wake, so two service names
# can run this at once. Only one may work; the other just waits.
exec 9>$HOME/.setup.lock
flock -n 9 || { echo "setup already running"; sleep infinity; }
rm -f $HOME/setup.done $HOME/setup.failed
if ! command -v nix >/dev/null; then
  sudo install -d -m755 -o sprite -g sprite /nix
  curl -sL -o $HOME/nix-install.sh https://nixos.org/nix/install
  sh $HOME/nix-install.sh --no-daemon --yes > $HOME/nix-install.log 2>&1
fi
# machine settings, not pins: flakes on, and take the flake's nixConfig
# (its binary cache and key) without asking
mkdir -p $HOME/.config/nix
printf 'experimental-features = nix-command flakes\naccept-flake-config = true\n' > $HOME/.config/nix/nix.conf
mkdir -p $HOME/nixenv && cd $HOME/nixenv
{ nix build "$FLAKE#ngspice" --no-link --max-jobs 0 &&
  nix build "$FLAKE#dakota" --no-link -L --cores "$(( $(nproc) - 1 ))" &&
  nix develop "$FLAKE" --profile $HOME/nixenv/dev -c true; } > build.log 2>&1
R=$?
if [ $R = 0 ]; then
  nix develop "$FLAKE" -c bash -c 'ngspice -v 2>&1 | grep -Ei "ngspice-|solver"; python3 -c "import sys,numpy,scipy,matplotlib;print(\"python\",sys.version.split()[0],\"numpy\",numpy.__version__,\"scipy\",scipy.__version__,\"matplotlib\",matplotlib.__version__)"; git --version; $DAKOTA -v | head -1; pz-dakota-python -c "import dakota.study, pydantic, numpy, sys; print(\"dakota python\", sys.version.split()[0], \"pydantic\", pydantic.__version__, \"numpy\", numpy.__version__)"' > versions.txt 2>&1
  touch $HOME/setup.done
else
  echo "setup=$R (see ~/nixenv/build.log)" > $HOME/setup.failed
fi
echo finished; sleep infinity
