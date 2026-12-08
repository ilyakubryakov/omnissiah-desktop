# Changing the system safely

The machine is declarative: the files in `/etc/nixos` describe it and the system is built from them. Each switch keeps the previous generation.

## Files

- `/etc/nixos/settings.nix`: the machine settings. This is the only file to change by hand.
- `/etc/nixos/flake.nix`: wires OniNix, disko and the hardware file together. Generated.
- `/etc/nixos/flake.lock`: pins OniNix and nixpkgs. It changes through the update flow only.
- `/etc/nixos/disko.nix`, `/etc/nixos/hardware-configuration.nix`: disk layout and detected hardware. Never edit.
- `/etc/nixos` is owned by root and is not a git repository. Do not initialise one without asking.

## Procedure

1. Check that nothing else is changing the system: no running `oninix-spirit`, `oninix-maintenance apply-system` or `nixos-rebuild` (`pgrep -a -f 'oninix-spirit|oninix-maintenance|nixos-rebuild'`). If something runs, wait or ask.
2. `scratch=$(mktemp -d)`, then `cp -r /etc/nixos "$scratch/nixos"` and `cp /etc/nixos/settings.nix "$scratch/settings.nix.before"`. The second copy is your way back for the file.
3. Read `settings.nix` and keep every setting the request does not touch. Edit `"$scratch/nixos/settings.nix"` only.
4. Build with an explicit result path: `nix build --no-update-lock-file --out-link "$scratch/result" "path:$scratch/nixos#nixosConfigurations.oninix.config.system.build.toplevel"`. A failed build changes nothing.
5. Show the owner two diffs: `diff -u /etc/nixos/settings.nix "$scratch/nixos/settings.nix"` and `nvd diff /run/current-system "$scratch/result"`. Review this exact result.
6. Apply after the owner agrees. ONINIX_APPLY_STEP
7. Never rebuild from a tree other than the one that was reviewed. If `/etc/nixos/flake.lock` or `settings.nix` changed since step 2 (an update ran), start again from step 2.
8. Confirm: `oninix-doctor`, and `systemctl --failed`.

## Going back

- `sudo nixos-rebuild switch --rollback` returns to the previous generation. `nixos-rebuild list-generations` lists them. The boot menu lists recent generations (GRUB shows up to 20 by default).
- Generation rollback restores the system only. It does not restore `/etc/nixos/settings.nix` or `/etc/nixos/flake.lock`. Put the saved `settings.nix.before` back, otherwise the next rebuild applies the change again.
- `oninix-spirit undo` restores the previous settings and generation after a machine spirit change.
- Files in the home directory keep their current contents.

## Updates

The OniNix panel and `oninix-maintenance` check for updates daily. The update changes the OniNix input in `flake.lock` and rebuilds. Do not run `nix flake update` on `/etc/nixos` unless the owner asks for an update.

## Do not

- Edit generated files, the Nix store, or symlinks under `/etc` that point into the store.
- Switch to a build you have not shown to the owner.
- Delete generations, run the garbage collector, or change boot or disk settings without asking.
- Run `disko`, `nixos-install` or `nixos-generate-config` on an installed machine.
- Put secrets into `settings.nix`: it is readable by every user and ends up in the Nix store.
