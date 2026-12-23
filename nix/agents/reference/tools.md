# OniNix tools

OniNix reference · [Options](options.md) · [System changes](safe-change.md) · [Fleetwright](fleetwright.md)

All of these are on `PATH`. Most print their options with `--help`.

## Health and maintenance

| Tool | Use |
|---|---|
| `oninix-doctor` | Health check: failed services, disk, crashes, backups. `--events` shows the last day, `--json` is machine readable, `--ack-crashes` marks crashes as seen. |
| `oninix-maintenance` | Update check and update flow. `status` and `check` only report. `sudo oninix-maintenance apply-system` updates and switches. |
| `oninix-spirit` | Machine spirit: system change by request, `apply-settings FILE` (apply a prepared settings file, `--preview` to only look), `status`, `undo`, `use agy`, `use claude` or `use codex`, `set-timezone ZONE`. |

## Desktop and devices

| Tool | Use |
|---|---|
| `oninix-theme` | Palettes, metrics, icons and wallpaper. `list`, `set PALETTE`, `check`, `diff`. |
| `oninix-display` | Monitor profiles and layout. |
| `oninix-voice-profile` | Picks the Whisper model this machine can run. |
| `oninix-livewall` | Live wallpapers from the Steam Workshop. |
| `oninix-audio`, `oninix-soundcheck` | Audio routing and device inspection. |
| `oninix-battery` | Battery status and charge limits. |
| `oninix-shelf` | Temporary files and snippets. |
| `oninix-tools` | Lists a curated subset of the tools. Others exist; look in `PATH` for `oninix-*`. |

## Backup

| Tool | Use |
|---|---|
| `oninix-backup` | With `oninix.backup.enable`: `sudo oninix-backup init`, `run`, `snapshots`, `check`, `restore SNAPSHOT EMPTY_DIRECTORY`. |

Control Station (Super+,) holds the same settings with a search box. Prefer it for appearance and panel settings: those files belong to the desktop and are rewritten by it.

Hyprland is configured in Lua. Your overrides go into `~/.config/oninix/hypr/user.lua`; a module of the same name replaces a shipped one. Check for errors with `hyprctl configerrors` after a change.
