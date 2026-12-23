# OniNix options

OniNix reference · [Commands](tools.md) · [System changes](safe-change.md) · [Fleetwright](fleetwright.md)

Set these in `/etc/nixos/settings.nix` under `oninix`. Everything not listed here is an ordinary NixOS option. A drift check in the repository keeps this list equal to the real options.

## System and hardware

| Option | Type and default | What it does |
|---|---|---|
| `oninix.enable` | bool, set by the installer | Turns the distribution on. |
| `oninix.user.name` | string | Login of the main user. |
| `oninix.user.description` | string, empty | Full name on the greeter. |
| `oninix.hardware.gpu` | `nvidia`, `amd`, `intel` or `none` | Graphics driver profile. |
| `oninix.hardware.laptop` | bool, false | Laptop lid, backlight and power handling. |
| `oninix.hardware.autoMount` | bool, false | Mount removable media in the desktop session. |
| `oninix.trustedDevices.devices` | attribute set, empty | Device identities and public keys, including the local device. See [pairing](../../../docs/trusted-devices.md). |
| `oninix.trustedDevices.desktop` | bool, false | Share an unlocked display with a paired device for up to five minutes. |
| `oninix.trustedDevices.approvals` | bool, false | Review one prebuilt system over a separate paired SSH terminal. |

## Desktop and greeter

| Option | Type and default | What it does |
|---|---|---|
| `oninix.desktop.defaultStyle` | `classic`, `omarchy`, `beos` or `plasma` | Initial panel layout. |
| `oninix.desktop.defaultEffects` | `classic`, `omarchy`, `haiku` or `breeze` | Initial Hyprland effects. |
| `oninix.desktop.musicVisualizer` | bool, true | Music visualizer and lock-screen spectrum. |
| `oninix.desktop.monoIcons` | bool, true | Automatic monochrome app icons. |
| `oninix.desktop.gpuRecording` | bool, false | Hardware-accelerated recording. |
| `oninix.desktop.vramGuard` | bool, `features.ai` and NVIDIA | Evict local AI models under VRAM pressure and recover a damaged panel. |
| `oninix.greeter.quickshell.enable` | bool, true | Use the Quickshell login screen instead of ReGreet. |
| `oninix.greeter.quickshell.host` | `cage` or `hyprland`, `cage` | Compositor under the Quickshell login screen. |
| `oninix.greeter.quickshell.layouts` | list of strings, follows XKB layout | Keyboard layouts for the Hyprland greeter host. |

## Feature sets

| Option | Type and default | What it does |
|---|---|---|
| `oninix.features.gaming` | bool, false | Steam, Proton, Game mode, launchers. |
| `oninix.features.coding` | bool, false | Editors, toolchains, developer tools. |
| `oninix.features.music` | bool, false | Low-latency audio and a DAW. |
| `oninix.features.unity` | bool, false | Unity Hub and editor launcher. |
| `oninix.features.ai` | bool, false | Claude Code, Codex, Ollama and the agent harness. |

## Agents and voice

| Option | Type and default | What it does |
|---|---|---|
| `oninix.forgebraid.package` | package, pinned ForgeBraid | Override the desktop manager and its CLI for this host. |
| `oninix.agents.enable` | bool, follows `features.ai` | Set up Fleetwright config, hourly timers and starter notes. The OS always includes the tools. |
| `oninix.agents.instructions.enable` | bool, false (the installer sets true with the AI set) | System-wide instruction files for Claude Code and Codex. |
| `oninix.agents.vaultPath` | string, `~/Vault` | Where the first seed creates the notes folder. Later changes go into the Fleetwright config. |
| `oninix.voice.enable` | bool, true | Local dictation and voice for the machine spirit. |

## Wallpapers and titlebars

| Option | Type and default | What it does |
|---|---|---|
| `oninix.liveWallpapers.enable` | bool, follows `features.gaming` | Wallpaper Engine wallpapers. |
| `oninix.titlebars.enable` | bool, true | Titlebars on floating workspaces. |
| `oninix.titlebars.x11MoveResizePatch` | bool, titlebars and gaming | Hyprland patch for X11 move and resize. |

## Power and backup

| Option | Type and default | What it does |
|---|---|---|
| `oninix.laptopPower.enable` | bool, follows `hardware.laptop` | Battery power policy. |
| `oninix.laptopPower.runtimePM` | bool, false | Runtime power management for more PCI and USB devices. |
| `oninix.backup.enable` | bool, false | Encrypted local backup of the home directory and `/etc/nixos`. |
| `oninix.backup.mountPoint` | string (absolute path), `/mnt/oninix-backup` | Where the backup disk is mounted. |
| `oninix.backup.passwordFile` | string (absolute path), `/etc/oninix/backup-password` | Root-only password file, outside the Nix store. |

## Release metadata

| Option | Type and default | What it does |
|---|---|---|
| `oninix.release` | read-only | Version, date and notes of this OniNix release. Do not set it. |
| `oninix.sourceRevision` | read-only string | Revision of the OniNix source this system was built from. Set by the flake. |
| `oninix.sourceNarHash` | read-only string | Content hash of that source. Set by the flake. |

Rules of thumb:

- A feature set is a switch, not a package list. Prefer `oninix.features.*` over adding its packages by hand.
- A single extra program goes into `environment.systemPackages = with pkgs; [ ... ];` (add `pkgs` to the function arguments).
- The time zone is `time.timeZone`; keyboard layouts and locales are standard NixOS options.
- Search the exact option or package name before using it: `nix search nixpkgs NAME`, and `man configuration.nix` for NixOS options.
