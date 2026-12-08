---
name: oninix-system-change
description: Change this OniNix (NixOS) computer safely. Use when asked to install software, turn a feature set on or off, change settings.nix, update the system, roll back, or fix a failed rebuild.
---

# Change the OniNix system

1. Read `/etc/oninix/agents/safe-change.md` for the procedure and `/etc/oninix/agents/options.md` for the `oninix.*` options.
2. Copy `/etc/nixos/settings.nix` to a scratch directory. Only that copy is yours to edit; keep every setting the request does not touch.
3. Run `oninix-spirit apply-settings --preview SCRATCH/settings.nix`. It builds the change and prints the settings diff and the package diff. Nothing is changed.
4. When the preview is what was asked for, run `oninix-spirit apply-settings SCRATCH/settings.nix` and let the owner answer the confirmation and the password prompt. The command applies exactly what it showed and refuses if the system changed in between: then start again from step 2. Never run `nixos-rebuild switch` or write to `/etc/nixos` yourself.
5. After the switch run `oninix-doctor` and report what changed and what was verified.
6. Going back: `oninix-spirit undo` reverts the last change made this way. If a change was interrupted, `sudo oninix-maintenance recover` explains the state and the choices. Booting an older generation does not restore `settings.nix`.

If the build fails, read the first error, fix `settings.nix`, and rebuild. Do not work around an error by editing generated files or the Nix store.

Stop and ask for anything that touches disks, boot, users, secrets or deleting generations.
