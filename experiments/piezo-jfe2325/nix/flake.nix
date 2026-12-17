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
      # Dakota's own Python (3.10, numpy 1, with dakota.environment) runs the
      # studies (dakota/study.py, mc.py, moga.py); the simulations run in
      # worker processes under the shell's python3 ($PZ_SIM_PYTHON). This
      # launcher keeps the shell's PYTHONPATH (numpy 2) away from Dakota's
      # Python:  pz-dakota-python dakota/mc.py A '{...}'
      pzDakotaPython = pkgs.writeShellScriptBin "pz-dakota-python" ''
        prefix=''${DAKOTA_ENV:-$HOME/dakota-env}
        if [ ! -x "$prefix/bin/python3" ]; then
          echo "no Dakota at $prefix: run  nix run ./nix#dakota-env" >&2; exit 1
        fi
        export DAKOTA_ENV="$prefix"
        exec env -u PYTHONPATH -u PYTHONHOME "$prefix/bin/python3" "$@"
      '';
      # The simulation worker as an OCI image for Fly Machines (or any
      # container host), built with nixpkgs' own dockerTools: the same
      # ngspice (from the signed cache) and the same Python and numpy as
      # the shell above, plus the code a worker runs (models/, sims/,
      # spot/). It plays both roles of spot/fly/: by default the job broker
      # (spot/fly/broker.py); started with pz-worker as its command, a
      # worker Machine (spot/fly/worker_entry.sh after a model check).
      # Dakota is not in it: Dakota stays on the head node and only sends
      # evaluations to the broker (dakota/study.py, mode fly).
      # The SPICE models are not in it either: they carry their owners'
      # copyright and are kept out of git (models/vendor/README.md), so a
      # Machine gets them as files at /pz/models when it is created
      # (fly machine run --file-local /pz/models/...=...), and pz-worker
      # checks each one against models/*/SHA256SUMS and the derived-file
      # hashes in scripts/setup_models.py before any job runs.
      #   nix build ./nix#fly-image --accept-flake-config --max-jobs 0
      #   docker load < result
      pySim = pkgs.python3.withPackages (ps: [ ps.numpy ps.scipy ]);
      workerSrc = builtins.path {
        name = "pz-worker-src";
        path = ../.;
        filter = path: type:
          let rel = pkgs.lib.removePrefix (toString ../. + "/") (toString path);
              top = builtins.head (pkgs.lib.splitString "/" rel);
          in builtins.elem top [ "models" "sims" "spot" "scripts" ]
             && !(pkgs.lib.hasInfix "__pycache__" rel);
      };
      pzWorker = pkgs.writeShellScriptBin "pz-worker" ''
        set -eu
        cd /pz
        # every model file present must match its recorded hash
        python3 - <<'PY'
        import hashlib, os, sys
        sys.path.insert(0, 'scripts')
        import setup_models as m
        want = {out: sha for out, (_, _, sha) in m.DERIVED.items()}
        want.update({out: m.PARAM_SHA for out in m.PARAM_OUT})
        for d in ('models/user', 'models/vendor', 'models/vendor/bc84x'):
            if os.path.exists(f'{d}/SHA256SUMS'):
                for line in open(f'{d}/SHA256SUMS'):
                    sha, name = line.split()
                    want[name if name.startswith('models/') else f'{d}/{name}'] = sha
        for need in ('models/user/jfe2325_param.lib', 'models/vendor/opa1692_ti_ngspice.lib'):
            if not os.path.exists(need): sys.exit(f'model missing: {need}')
        for out, sha in want.items():
            if os.path.exists(out) and hashlib.sha256(open(out, 'rb').read()).hexdigest() != sha:
                sys.exit(f'{out} differs from its recorded sha256')
        print('models checked:', sum(os.path.exists(o) for o in want), 'files')
        PY
        exec bash spot/fly/worker_entry.sh "$@"
      '';
      flyImage = pkgs.dockerTools.buildLayeredImage {
        name = "pz-sim";
        tag = "nix";
        contents = [ ngspice pySim pkgs.bashInteractive pkgs.coreutils
                     pkgs.gnused pkgs.gawk pkgs.tini pkgs.cacert pzWorker ];
        extraCommands = ''
          mkdir -m 1777 tmp
          mkdir -p pz etc
          cp -r ${workerSrc}/. pz/
          echo 'root:x:0:0:root:/root:/bin/bash' > etc/passwd
          echo 'root:x:0:' > etc/group
        '';
        config = {
          WorkingDir = "/pz";
          Env = [ "PYTHONUNBUFFERED=1" "PYTHONDONTWRITEBYTECODE=1"
                  "SSL_CERT_FILE=${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt"
                  "PATH=/bin" "HOME=/tmp" ];
          Entrypoint = [ "/bin/tini" "--" ];
          Cmd = [ "python3" "spot/fly/broker.py" "--port" "8080" ];
        };
      };
    in
    {
      packages.${system} = {
        inherit ngspice;
        dakota-env = dakotaEnv;
        fly-image = flyImage;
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
          pzDakotaPython
        ];
        shellHook = ''
          export DAKOTA_ENV=''${DAKOTA_ENV:-$HOME/dakota-env}
          export DAKOTA=''${DAKOTA:-$DAKOTA_ENV/bin/dakota}
          # the simulator's interpreter and packages, for the worker processes
          export PZ_SIM_PYTHON=$(command -v python3)
          export PZ_SIM_PYTHONPATH="$PYTHONPATH"
        '';
      };
    };
}
