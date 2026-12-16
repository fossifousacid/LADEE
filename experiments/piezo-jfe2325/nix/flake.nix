# The one source of truth for the toolchain of the piezo-jfe2325 rebuild trial.
# Every pin is here or in flake.lock beside it; nothing else names a version.
#
#   nix develop ./nix --accept-flake-config        the shell the sims run in
#   nix run ./nix#dakota-env --accept-flake-config  install Dakota (see below)
#   nix build ./nix#ngspice --max-jobs 0            fails if it would compile
#
# Two nixpkgs pins:
#   nixpkgs-ngspice (nixos-24.05 at b134951a): ngspice 42, the version of the
#     local runs. nixpkgs builds ngspice without the KLU solver the sim asks
#     for, and as a debug build (-g -O0), so it is rebuilt here with
#     --enable-klu --disable-debug (-O2). That build was made once and is kept
#     in the signed binary cache in ./cache, which nixConfig below adds; it is
#     never compiled again (the --max-jobs 0 check above proves a machine
#     downloaded it).
#   nixpkgs (nixos-25.11 at b6018f87): Python 3.13 with numpy 2.3, scipy 1.16,
#     matplotlib 3.10, plus git and micromamba. The sim needs numpy 2.
#
# Dakota is the one part Nix can't hold: nixpkgs has no Dakota package, so
# Dakota 6.16.0 comes from conda-forge. The flake pins it as an explicit
# package list (dakota.explicit.txt: every package by URL and md5) and
# installs it with micromamba from the pinned nixpkgs, outside the Nix store,
# at $DAKOTA_ENV (default ~/dakota-env). The shell sets DAKOTA to its binary.
{
  description = "Pinned toolchain for the piezo-jfe2325 rebuild trial";

  nixConfig = {
    extra-substituters = [
      "https://raw.githubusercontent.com/fossifousacid/LADEE/5b2d3c63ca153551051c37594ff8196a005933ba/experiments/piezo-jfe2325/nix/cache"
    ];
    extra-trusted-public-keys = [
      "piezo-jfe2325-ngspice-1:6GUC+GlJCSTF3e+up/jmUCdUVSIm+FFVz8+f93ubBI0="
    ];
  };

  inputs = {
    nixpkgs-ngspice.url = "github:NixOS/nixpkgs/b134951a4c9f3c995fd7be05f3243f8ecd65d798";
    nixpkgs.url = "github:NixOS/nixpkgs/b6018f87da91d19d0ab4cf979885689b469cdd41";
  };

  outputs = { self, nixpkgs, nixpkgs-ngspice }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; config = { }; overlays = [ ]; };
      ngspicePkgs = import nixpkgs-ngspice { inherit system; config = { }; overlays = [ ]; };

      ngspice = ngspicePkgs.ngspice.overrideAttrs (old: {
        configureFlags = (old.configureFlags or [ ]) ++ [ "--enable-klu" "--disable-debug" ];
      });

      dakotaEnv = pkgs.writeShellApplication {
        name = "dakota-env";
        runtimeInputs = [ pkgs.micromamba pkgs.coreutils ];
        text = ''
          prefix=''${DAKOTA_ENV:-$HOME/dakota-env}
          if [ -x "$prefix/bin/dakota" ]; then
            echo "Dakota already installed at $prefix"; exit 0
          fi
          export MAMBA_ROOT_PREFIX=''${MAMBA_ROOT_PREFIX:-$HOME/mamba}
          micromamba create -y -p "$prefix" --file ${./dakota.explicit.txt}
          "$prefix/bin/dakota" -v | head -1
        '';
      };
    in
    {
      packages.${system} = {
        inherit ngspice;
        dakota-env = dakotaEnv;
        default = ngspice;
      };

      apps.${system}.dakota-env = {
        type = "app";
        program = "${dakotaEnv}/bin/dakota-env";
      };

      devShells.${system}.default = pkgs.mkShell {
        # plain python3 plus its packages: mkShell's setup hook puts them on
        # PYTHONPATH (python3.withPackages compiles a launcher per script,
        # which stalled on the Sprites)
        packages = [
          ngspice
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
        shellHook = ''
          export DAKOTA=''${DAKOTA:-''${DAKOTA_ENV:-$HOME/dakota-env}/bin/dakota}
        '';
      };
    };
}
