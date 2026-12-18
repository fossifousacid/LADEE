{
  description = "LADEE: LLM and Dakota Electronic Experiments";

  inputs = {
    dakota-flake.url = "github:fossifousacid/dakota-flake";
    # Follow dakota-flake's pins so Dakota is the same build, not a rebuild.
    nixpkgs.follows = "dakota-flake/nixpkgs";
    flake-parts.follows = "dakota-flake/flake-parts";
  };

  outputs =
    inputs@{ flake-parts, dakota-flake, ... }:
    flake-parts.lib.mkFlake { inherit inputs; } {
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];

      perSystem =
        { pkgs, system, ... }:
        let
          dakota = dakota-flake.packages.${system}.dakota;
        in
        {
          devShells.default = pkgs.mkShell {
            packages = [
              dakota
              dakota.passthru.python
              pkgs.ngspice
              pkgs.mpi
            ];
            shellHook = ''
              export DAKOTA="${dakota}/bin/dakota"
              export PYTHONPATH="${dakota}/share/dakota/Python''${PYTHONPATH:+:$PYTHONPATH}"
            '';
          };
        };
    };
}
