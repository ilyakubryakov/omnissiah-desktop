# This folder is the system configuration

`/etc/nixos` holds the NixOS flake of this OniNix computer. It is owned by root and is not a git repository.

- Edit `settings.nix` only. `flake.nix`, `disko.nix`, `hardware-configuration.nix` and `flake.lock` are generated or pinned: do not edit them.
- Change the system in a scratch copy: build, show the diff, switch after the owner agrees. The procedure is in `/etc/oninix/agents/safe-change.md`, the options are in `/etc/oninix/agents/options.md`.
- Never run `disko`, `nixos-install` or `nixos-generate-config` here. Never put secrets in these files.
- How to apply a reviewed change and how to go back are in `/etc/oninix/agents/safe-change.md`.
