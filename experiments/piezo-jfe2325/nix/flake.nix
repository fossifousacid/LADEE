# The one source of truth for the toolchain of the piezo-jfe2325 rebuild trial.
# Every pin is here or in flake.lock beside it; nothing else names a version.
#
#   nix develop ./nix --accept-flake-config        the shell the sims run in
#   nix build ./nix#dakota                         Dakota, compiled from source
#   nix build ./nix#ngspice --max-jobs 0            fails if it would compile
#
# Three nixpkgs pins:
#   nixpkgs-ngspice (nixos-24.05 at b134951a): ngspice 42, the version of the
#     local runs. nixpkgs builds ngspice without the KLU solver the sim asks
#     for, and as a debug build (-g -O0), so it is rebuilt here with
#     --enable-klu --disable-debug (-O2). That build was made once and is kept
#     in the signed binary cache in ./cache, which nixConfig below adds; it is
#     never compiled again (the --max-jobs 0 check above proves a machine
#     downloaded it).
#   nixpkgs (nixos-25.11 at b6018f87): the simulator's Python 3.13 with numpy
#     2.3, scipy 1.16, matplotlib 3.10, plus git. The sim needs numpy 2.
#   nixpkgs-dakota (nixos-26.05 at 5d67bbb7): the compiler, Boost, BLAS/LAPACK
#     and Python (3.13, numpy 2.4, pydantic 2.12) Dakota is built with.
#     Dakota 7's Python API (dakota.study) needs pydantic >= 2.12, which
#     nixos-25.11 doesn't have; the simulator's pin is left alone so its
#     numbers don't move.
#
# Dakota 7.0.0 (Sandia, released 2026-11-17) is built here from its source
# release tarball (pinned by sha256), with its Python API on: dakota.study
# (build studies as Python objects, new in 7.0), dakota.environment (run an
# input text in this process) and the direct `python` interface Dakota
# calls back into. Nixpkgs has no Dakota package. The studies run under
# pz-dakota-python (Dakota's interpreter); the simulations run in worker
# processes under the shell's python3 ($PZ_SIM_PYTHON).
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
    nixpkgs-dakota.url = "github:NixOS/nixpkgs/5d67bbb77f884d1241d78cc7037efa20762c5294";
  };

  outputs = { self, nixpkgs, nixpkgs-ngspice, nixpkgs-dakota }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; config = { }; overlays = [ ]; };
      ngspicePkgs = import nixpkgs-ngspice { inherit system; config = { }; overlays = [ ]; };
      dk = import nixpkgs-dakota { inherit system; config = { }; overlays = [ ]; };

      ngspice = ngspicePkgs.ngspice.overrideAttrs (old: {
        configureFlags = (old.configureFlags or [ ]) ++ [ "--enable-klu" "--disable-debug" ];
      });

      # Dakota's own Python: what the studies (dakota/study.py, mc.py,
      # moga.py) run under. numpy for the direct interface, pydantic for
      # dakota.study's configuration models.
      pyDakota = dk.python3.withPackages (ps: [ ps.numpy ps.pydantic ]);

      dakota = dk.stdenv.mkDerivation {
        pname = "dakota";
        version = "7.0.0";
        src = dk.fetchurl {
          url = "https://github.com/snl-dakota/dakota/releases/download/v7.0.0/dakota-7.0.0-public-src-cli.tar.gz";
          hash = "sha256-v14nHFejS8EgviF1EFnPKbC4or6R2wAjaZqK14J9z6E=";
        };
        nativeBuildInputs = [ dk.cmake dk.gfortran dk.perl pyDakota ];
        buildInputs = [ dk.boost dk.blas dk.lapack pyDakota ];
        cmakeFlags = [
          "-DCMAKE_BUILD_TYPE=Release"
          # bundled third-party packages still say cmake_minimum_required < 3.5
          "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"
          # GCC 15 compiles C as C23, where `int f();` takes no arguments;
          # bundled C (DDACE) is older C
          "-DCMAKE_C_STANDARD=17"
          "-DCMAKE_C_EXTENSIONS=ON"
          "-DCMAKE_Fortran_FLAGS=-fallow-argument-mismatch"
          "-DPython3_EXECUTABLE=${pyDakota}/bin/python3"
          "-DDAKOTA_PYTHON=ON"
          "-DDAKOTA_PYTHON_DIRECT_INTERFACE=ON"
          "-DDAKOTA_PYTHON_DIRECT_INTERFACE_NUMPY=ON"
          "-DDAKOTA_PYTHON_WRAPPER=ON"
          "-DDAKOTA_PYTHON_STUDY=ON"
          "-DDAKOTA_ENABLE_TESTS=OFF"
          "-DENABLE_DAKOTA_DOCS=OFF"
          # not used by any study here, and the largest bundled build
          "-DHAVE_ROL=OFF"
        ];
        enableParallelBuilding = true;
        doCheck = false;
        meta.description = "Dakota 7.0.0 from Sandia's source release, with the Python API";
      };

      # Run a study script under Dakota's Python with Dakota's package on the
      # path; the shell's PYTHONPATH (the simulator's numpy) is kept away:
      #   pz-dakota-python dakota/mc.py A '{...}'
      pzDakotaPython = pkgs.writeShellScriptBin "pz-dakota-python" ''
        export DAKOTA=${dakota}/bin/dakota
        export PYTHONPATH=${dakota}/share/dakota/Python
        unset PYTHONHOME
        exec ${pyDakota}/bin/python3 "$@"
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
        inherit ngspice dakota;
        fly-image = flyImage;
        default = ngspice;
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
          dakota
        ];
        shellHook = ''
          export DAKOTA=${dakota}/bin/dakota
          # the simulator's interpreter and packages, for the worker processes
          export PZ_SIM_PYTHON=$(command -v python3)
          export PZ_SIM_PYTHONPATH="$PYTHONPATH"
        '';
      };
    };
}
