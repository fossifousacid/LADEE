# Binary cache for the KLU ngspice build

A Nix binary cache holding one store path: ngspice 42 from the nixos-24.05 pin,
rebuilt with `--enable-klu --disable-debug` (see `../shell.nix`). It was built
once on Sprite 1 and signed there. Everything it references is on
cache.nixos.org, so only this path lives here.

- Store path: see `STORE_PATH`
- Public key: see `PUBLIC_KEY` (the signing key stays on Sprite 1 in
  `~/.nix-cache-key/`, never in the repo)
- Served from GitHub's raw file host at a fixed commit; `../nix.conf` has the
  substituter line, and `../setup_sprite.sh` installs it.

To check that a machine fetched it rather than compiling it:
`nix-build nix/shell.nix -A ngspiceKlu --max-jobs 0` (fails if it would build).
