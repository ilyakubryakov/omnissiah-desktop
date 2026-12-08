# Changing the system safely

The machine is declarative: the files in `/etc/nixos` describe it and the system is built from them. Each switch keeps the previous generation.

## Files

- `/etc/nixos/settings.nix`: the machine settings. This is the only file to change by hand.
- `/etc/nixos/flake.nix`: wires OniNix, disko and the hardware file together. Generated.
- `/etc/nixos/flake.lock`: pins OniNix and nixpkgs. It changes through the update flow only.
- `/etc/nixos/disko.nix`, `/etc/nixos/hardware-configuration.nix`: disk layout and detected hardware. Never edit.
- `/etc/nixos` is owned by root and is not a git repository. Do not initialise one without asking.

## Procedure

1. `scratch=$(mktemp -d)`, then `cp -r /etc/nixos "$scratch/nixos"` and `cp "$scratch/nixos/settings.nix" "$scratch/settings.nix.before"`. Both come from the copy, so the baseline is exactly what you will edit.
2. Read `settings.nix` and keep every setting the request does not touch. Edit `"$scratch/nixos/settings.nix"` only.
3. Build with an explicit result path: `nix build --no-update-lock-file --out-link "$scratch/result" "path:$scratch/nixos#nixosConfigurations.oninix.config.system.build.toplevel"`. A failed build changes nothing.
4. Show the owner two diffs: `diff -u "$scratch/settings.nix.before" "$scratch/nixos/settings.nix"` and `nvd diff /run/current-system "$scratch/result"`. Review this exact result.
5. After the owner agrees, apply the reviewed result, check that nothing changed since the snapshot, and know the way back. ONINIX_APPLY_STEP
6. Confirm afterwards: `oninix-doctor`, and `systemctl --failed`.

Never rebuild from a tree other than the one that was reviewed.

## Updates

The OniNix panel and `oninix-maintenance` check for updates daily. The update changes the OniNix input in `flake.lock` and rebuilds. Do not run `nix flake update` on `/etc/nixos` unless the owner asks for an update.

## Do not

- Edit generated files, the Nix store, or symlinks under `/etc` that point into the store.
- Switch to a build you have not shown to the owner.
- Delete generations, run the garbage collector, or change boot or disk settings without asking.
- Run `disko`, `nixos-install` or `nixos-generate-config` on an installed machine.
- Put secrets into `settings.nix`: it is readable by every user and ends up in the Nix store.
