# Changing the system safely

OniNix reference · [Options](options.md) · [Commands](tools.md) · [Fleetwright](fleetwright.md)

The machine is declarative: the files in `/etc/nixos` describe it and the system is built from them. Each switch keeps the previous generation.

## Files

- `/etc/nixos/settings.nix`: the machine settings. This is the only file to change by hand.
- `/etc/nixos/flake.nix`: wires OniNix, disko and the hardware file together. Generated.
- `/etc/nixos/flake.lock`: pins OniNix and nixpkgs. It changes through the update flow only.
- `/etc/nixos/disko.nix`, `/etc/nixos/hardware-configuration.nix`: disk layout and detected hardware. Never edit.
- `/etc/nixos` is owned by root and is not a git repository. Do not initialise one without asking.

## Procedure

1. `scratch=$(mktemp -d)`, then `cp /etc/nixos/settings.nix "$scratch/settings.nix"`.
2. Read `settings.nix` and keep every setting the request does not touch. Edit `"$scratch/settings.nix"` only.
3. Preview: `oninix-spirit apply-settings --preview "$scratch/settings.nix"`. It reads `/etc/nixos` once, builds the system with your file in place of `settings.nix`, and prints the settings diff and the package diff. A failed build changes nothing: read the first error, fix the file, preview again. The preview does not reserve anything for the next step.
4. Apply: `oninix-spirit apply-settings "$scratch/settings.nix"`. It reads `/etc/nixos` again, builds again and prints the diffs again: this second diff is the one that counts. The owner reads it, answers the question in the terminal and enters the password; there is no way to skip the question, and you must not answer it for them. Then one system service builds the change from its own snapshot, checks that the result is the one that was shown and that `/etc/nixos` and the running system are still what was shown, writes `settings.nix` and switches. If anything changed in between it refuses and nothing is written: start again from step 1.
5. Confirm afterwards: `oninix-doctor`, and `systemctl --failed`.

Do not run `nixos-rebuild switch`, `nixos-rebuild boot` or write into `/etc/nixos` yourself: that bypasses the checks and the record that makes going back possible.

## Going back

- `oninix-spirit undo` reverts the last change that this user made with `apply-settings` or through the machine spirit: the previous `settings.nix` byte for byte, and the previous system activated again as a new generation. The undo record belongs to the user who made the change. If something else changed the system afterwards (an update, another change), undo refuses and says why.
- `sudo oninix-maintenance recover` is for an unfinished record only: a change or an update that was interrupted by power loss or a failed switch. It shows the record and offers the choices: try again, rebuild, go back, restore the saved file, keep the current system, or set the record aside. Read what each one says before choosing; ask the owner. With nothing unfinished it has nothing to do.
- An older generation in the boot menu, or switching generations by hand, brings back the old system but not `/etc/nixos`. Afterwards the files and the running system disagree until an update, a change or `recover` reconciles them.

## Updates

The OniNix panel and `oninix-maintenance` check for updates daily. The update changes the OniNix input in `flake.lock` and rebuilds. Do not run `nix flake update` on `/etc/nixos` unless the owner asks for an update.

## Do not

- Edit generated files, the Nix store, or symlinks under `/etc` that point into the store.
- Switch to a build you have not shown to the owner.
- Delete generations, run the garbage collector, or change boot or disk settings without asking.
- Run `disko`, `nixos-install` or `nixos-generate-config` on an installed machine.
- Put secrets into `settings.nix`: it is readable by every user and ends up in the Nix store.
