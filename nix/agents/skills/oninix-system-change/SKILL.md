---
name: oninix-system-change
description: Change this OniNix (NixOS) computer safely. Use when asked to install software, turn a feature set on or off, change settings.nix, update the system, roll back, or fix a failed rebuild.
---

# Change the OniNix system

1. Read `/etc/oninix/agents/safe-change.md` for the procedure and `/etc/oninix/agents/options.md` for the `oninix.*` options.
2. Work on a scratch copy of `/etc/nixos`. Only `settings.nix` is yours to edit.
3. Build with `nixos-rebuild build --flake path:SCRATCH#oninix`. Show the owner the settings diff and `nvd diff /run/current-system SCRATCH/result`.
4. Switch only after the owner agrees. Name the way back: `sudo nixos-rebuild switch --rollback`.
5. After the switch run `oninix-doctor` and report what changed and what was verified.

If the build fails, read the first error, fix `settings.nix`, and rebuild. Do not work around an error by editing generated files or the Nix store.

Stop and ask for anything that touches disks, boot, users, secrets or deleting generations.
