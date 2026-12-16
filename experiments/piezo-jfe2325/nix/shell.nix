# Pinned toolchain for the piezo-jfe2325 rebuild trial (used on the Fly Sprites).
# Two nixpkgs pins, served from the binary cache except for ngspice:
#   nixos-24.05 at b134951a: ngspice 42, the same version as the local runs.
#     nixpkgs builds ngspice without the KLU solver (true of 42, 44.2 and 45),
#     and the sim asks for KLU, as the local Ubuntu build has it. nixpkgs also
#     leaves ngspice's configure at its default, a debug build (-g -O0). So
#     ngspice 42 is rebuilt here with --enable-klu --disable-debug (-O2).
#     That build is kept in a signed binary cache in nix/cache on this branch
#     (see nix/nix.conf), so it compiles once, not on every machine; everything
#     else comes from cache.nixos.org.
#   nixos-25.11 at b6018f87: Python 3.13 with numpy 2.3, scipy 1.16 and
#     matplotlib 3.10, plus git. The sim needs numpy 2 (np.trapezoid), so the
#     24.05 Python (numpy 1.26) can't be used.
# nixpkgs has no Dakota package, so Dakota 6.16.0 comes from conda-forge
# (nix/dakota-conda.txt), installed by nix/setup_sprite.sh.
let
  ngspicePkgs = import (builtins.fetchTarball {
    url = "https://github.com/NixOS/nixpkgs/archive/b134951a4c9f3c995fd7be05f3243f8ecd65d798.tar.gz";
    sha256 = "0zydsqiaz8qi4zd63zsb2gij2p614cgkcaisnk11wjy3nmiq0x1s";
  }) { config = {}; overlays = []; };
  pkgs = import (builtins.fetchTarball {
    url = "https://github.com/NixOS/nixpkgs/archive/b6018f87da91d19d0ab4cf979885689b469cdd41.tar.gz";
    sha256 = "0ln4yw7z3g9lb0x081hc0pd2j1wsx2qqf6bgmwwvdbkcl4bcy1dp";
  }) { config = {}; overlays = []; };
  ngspiceKlu = ngspicePkgs.ngspice.overrideAttrs (old: {
    configureFlags = (old.configureFlags or [ ]) ++ [ "--enable-klu" "--disable-debug" ];
  });
in
pkgs.mkShell {
  packages = [
    ngspiceKlu
    # plain python3 plus its packages: mkShell's setup hook puts them on
    # PYTHONPATH, so no python3.withPackages env (that compiles a small C
    # launcher per script, which stalled on the Sprites)
    pkgs.python3
    pkgs.python3.pkgs.numpy
    pkgs.python3.pkgs.scipy
    pkgs.python3.pkgs.matplotlib
    pkgs.git
    pkgs.coreutils
    pkgs.gnused
    pkgs.gawk
    pkgs.bc
  ];
  # nix-build shell.nix -A ngspiceKlu --max-jobs 0 fetches it or fails,
  # which proves a machine got it from the cache rather than compiling it
  passthru = { inherit ngspiceKlu; };
}
