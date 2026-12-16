# Pinned toolchain for the piezo-jfe2325 rebuild trial (used on the Fly Sprites).
# nixpkgs nixos-24.05 at b134951a gives ngspice 42 (same as the local runs) and
# Python 3.11 with numpy, scipy and matplotlib, all from the binary cache.
# nixpkgs has no Dakota package, so Dakota 6.16.0 comes from conda-forge
# (see nix/dakota-conda.txt) and is put on PATH by run scripts via $DAKOTA.
let
  nixpkgs = builtins.fetchTarball {
    url = "https://github.com/NixOS/nixpkgs/archive/b134951a4c9f3c995fd7be05f3243f8ecd65d798.tar.gz";
    sha256 = "0zydsqiaz8qi4zd63zsb2gij2p614cgkcaisnk11wjy3nmiq0x1s";
  };
  pkgs = import nixpkgs { config = {}; overlays = []; };
in
pkgs.mkShell {
  packages = [
    pkgs.ngspice
    (pkgs.python3.withPackages (ps: [ ps.numpy ps.scipy ps.matplotlib ]))
    pkgs.git
    pkgs.coreutils
    pkgs.gnused
    pkgs.gawk
  ];
}
