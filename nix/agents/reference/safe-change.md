# Changing the system safely

The machine is declarative: the files in `/etc/nixos` describe it and `nixos-rebuild` makes it so. Each switch keeps the previous generation, so a bad change can be undone.

## Files

- `/etc/nixos/settings.nix`: the machine settings. This is the only file to change by hand.
- `/etc/nixos/flake.nix`: wires OniNix, disko and the hardware file together. Generated.
- `/etc/nixos/flake.lock`: pins OniNix and nixpkgs. It changes through the update flow only.
- `/etc/nixos/disko.nix`, `/etc/nixos/hardware-configuration.nix`: disk layout and detected hardware. Never edit.
- `/etc/nixos` is owned by root and is not a git repository. Do not initialise one without asking.

## Procedure

1. Read `settings.nix` and keep every setting the request does not touch.
2. Work in a scratch copy: `cp -r /etc/nixos "$TMPDIR/nixos"` (use `mktemp -d`), edit `settings.nix` there.
3. Evaluate and build without switching: `nixos-rebuild build --flake path:SCRATCH#oninix`. A failed build changes nothing.
4. Show the owner two diffs: `diff -u /etc/nixos/settings.nix SCRATCH/settings.nix` and `nvd diff /run/current-system SCRATCH/result`.
5. After the owner agrees, copy the reviewed `settings.nix` to `/etc/nixos` with sudo, then `sudo nixos-rebuild switch --flake /etc/nixos#oninix`.
6. Confirm: `oninix-doctor`, and `systemctl --failed`.

## Going back

- `sudo nixos-rebuild switch --rollback` returns to the previous generation.
- `nixos-rebuild list-generations` lists them; every retained generation is in the boot menu.
- `oninix-spirit undo` restores the previous settings and generation after a machine spirit change.
- Rollback covers system software and configuration. Files in the home directory keep their current contents.

## Updates

The OniNix panel and `oninix-maintenance` check for updates daily. The update changes the OniNix input in `flake.lock` and rebuilds. Do not run `nix flake update` on `/etc/nixos` unless the owner asks for an update.

## Do not

- Edit generated files, the Nix store, or symlinks under `/etc` that point into the store.
- Use `nixos-rebuild switch` with a flake you have not built and shown first.
- Delete generations, run the garbage collector, or change boot or disk settings without asking.
- Run `disko`, `nixos-install` or `nixos-generate-config` on an installed machine.
- Put secrets into `settings.nix`: it is readable by every user and ends up in the Nix store.
