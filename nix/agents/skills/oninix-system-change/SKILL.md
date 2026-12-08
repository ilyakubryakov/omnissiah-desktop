---
name: oninix-system-change
description: Change this OniNix (NixOS) computer safely. Use when asked to install software, turn a feature set on or off, change settings.nix, update the system, roll back, or fix a failed rebuild.
---

# Change the OniNix system

1. Read `/etc/oninix/agents/safe-change.md` for the procedure and `/etc/oninix/agents/options.md` for the `oninix.*` options.
2. Check that no update or machine spirit change is running. Work on a scratch copy of `/etc/nixos` and keep a copy of the current `settings.nix`. Only `settings.nix` is yours to edit.
3. Build with an explicit `--out-link` in the scratch directory. Show the owner the settings diff and `nvd diff /run/current-system SCRATCH/result`.
4. Apply only after the owner agrees, and only the exact reviewed result. ONINIX_APPLY_STEP
5. Rollback restores the system, not `settings.nix` or `flake.lock`: put the saved `settings.nix` back.
6. After the switch run `oninix-doctor` and report what changed and what was verified.

If the build fails, read the first error, fix `settings.nix`, and rebuild. Do not work around an error by editing generated files or the Nix store.

Stop and ask for anything that touches disks, boot, users, secrets or deleting generations.
