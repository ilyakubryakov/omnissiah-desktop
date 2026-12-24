<a id="top"></a>

<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/relay-dark.svg">
    <img src="docs/assets/relay-light.svg" width="1080" alt="OniNix">
  </picture>
</h1>

<p align="center">A Linux desktop built on NixOS and Hyprland.<br>Find your project, review a change and keep a way back.</p>

<p align="center">
  <a href="https://oninix.k3lmiir.eu/">Website</a> ·
  <a href="https://oninix.k3lmiir.eu/iso/oninix-latest-x86_64.iso">Download ISO</a> ·
  <a href="https://oninix.k3lmiir.eu/iso/SHA256SUMS">Checksums</a> ·
  <a href="#try-in-a-vm">Try in a VM</a> ·
  <a href="docs/README.md">Guides</a> ·
  <a href="https://github.com/ilyakubryakov/oninix/releases">Releases</a>
</p>

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/developer-light.png">
  <img src="docs/screenshots/developer.png" alt="ForgeBraid shows an unstaged edit. A separate terminal shows Fleetwright search results for the same recovery decision.">
</picture>

*OniNix 0.5.2 development build in a virtual machine. A developer checks a README change against a local decision before committing it.*

Start with **Super+Space** or **Super+K**. Type a project name, press **Ctrl+Space** to inspect its actions and press **Esc** to return to the same result. Open the repository in [ForgeBraid](#agents-and-the-harness) to read the patch. In a separate terminal with an indexed vault, run `fleet-search query "release decision" -n 1 --no-save` to look up the reasoning in Fleetwright. This example uses local keyword search with the AI set off.

[Online manual](https://oninix.k3lmiir.eu/docs/) · [Install](#install) · [Machine Spirit](#the-machine-spirit) · [Developer tools](#agents-and-the-harness) · [Desktop layer](#on-ubuntu-fedora-or-arch)

<a id="testing-the-next-update"></a>

## Release and test status

This guide covers **OniNix 0.5.2**. The download button follows the latest published ISO. Until [v0.5.2 appears on GitHub](https://github.com/ilyakubryakov/oninix/releases), treat this build as a candidate. Check the version and checksum before installing.

[Try it in an x86-64 VM](#try-in-a-vm) with UEFI and Secure Boot off.

We tested an encrypted installation, a failed sign-in followed by a successful retry, and a boot into an earlier generation on `86e5c4b`. The seven installation and upgrade runs used the earlier `ed037f2` build. The [test matrix](docs/testing.md) lists the results by build. We have no physical hardware results for 0.5.2. [Report a result](https://github.com/ilyakubryakov/oninix/issues/new?template=boot-report.yml) for the version you booted.

## New in 0.5.2

- **Return to work.** Both launcher shortcuts now open the same palette. Search apps, windows, projects and local sessions. Review a session before ending it.
- **Keep an edit.** Quick Notes in Notebook saves local drafts when another editor changes the file. Compare the conflict before reloading. Choose Cancel to keep the note or Move to Trash to remove it.
- **Make room on a small screen.** Group widgets, choose what stays visible and adjust window tiles in the dock. Try Lagoon in **Control Station → Panels & windows**.
- **Connect deliberately.** Review [trusted device setup](docs/trusted-devices.md) before pairing. A request to approve a specific build is separate from a remote desktop session. Authentication stays on the target. Tests used fixtures, with no physical device pair.
- **Recognize each boot step.** Relay artwork carries through the boot menu, disk unlock, sign-in and Fastfetch. The live image includes the matching titlebar plugin for offline startup.
- **Check a patch and its context.** OniNix OS now includes ForgeBraid and Fleetwright. The optional [desktop layer](#on-ubuntu-fedora-or-arch) uses tools installed on the host.

| Choose a project action | Cancel a deletion |
| --- | --- |
| [![Inspect options for one project](docs/screenshots/project-actions.png)](docs/screenshots/project-actions.png) | [![Quick Notes keeps Cancel selected](docs/screenshots/notebook-cancel.png)](docs/screenshots/notebook-cancel.png) |

The download links below follow the latest **published** release. For instructions on building from source, see [Or build it](#or-build-it).

## Try it now

### Get the ISO

Download [oninix-latest-x86_64.iso](https://oninix.k3lmiir.eu/iso/oninix-latest-x86_64.iso) (~4 GB, resumable). Versioned releases and `SHA256SUMS` are in the [same folder](https://oninix.k3lmiir.eu/iso/).

Verify the download on Linux, in the download folder, before booting or writing it to USB (for Windows PowerShell, see [Verify on Windows](#verify-on-windows)):

```sh
curl -fsSO https://oninix.k3lmiir.eu/iso/SHA256SUMS
sha256sum --ignore-missing -c SHA256SUMS
```

It must print `oninix-latest-x86_64.iso: OK`.

### Try in a VM

The fastest way to see the desktop without installing Nix or touching a disk is to boot `oninix-latest-x86_64.iso` in **virt-manager**, **GNOME Boxes**, or **QEMU**:

- **Firmware:** x86-64 **UEFI** (OVMF) with **Secure Boot disabled**
- **Compute:** 2+ CPU cores and **4 GiB RAM** recommended (2 GiB minimum for the live desktop)
- **Graphics:** Virtio (`virtio-gpu` / DRM-KMS; enable 3D acceleration if your hypervisor supports it)

The live ISO auto-logs straight into the Hyprland desktop (user `nixos`). From there you can switch between the five desktop styles in **Control Station → Panels & windows** (`Super+,`), or attach an empty 32 GB+ virtual disk and launch **Install OniNix** to test a full install.

If you already have Nix with flakes enabled and prefer building a preconfigured demo VM (`demo` / `demo`) from source:

```sh
nix --extra-experimental-features 'nix-command flakes' build github:ilyakubryakov/oninix#nixosConfigurations.demo.config.system.build.vm
./result/bin/run-oninix-demo-vm
```

(The first build downloads several gigabytes; the prebuilt ISO above is faster if you just want to look around.)

> **Tried the live ISO or installer?** Please share a 1-minute [Boot / VM test report](https://github.com/ilyakubryakov/oninix/issues/new?template=boot-report.yml) (your VM or hardware, whether it reached the desktop, and where you got stuck).

## The machine spirit

![A proposal is built for review. Decline to keep the current system or approve the reviewed change. Undo has separate checks.](docs/diagrams/review.svg)

See the [versioned test results](docs/testing.md) for preview, decline and undo.

**Try a manual change first.** On an installed OniNix OS, copy `/etc/nixos/settings.nix` to a new file named `proposal.nix` in a working directory. Edit the copy, then run `oninix-spirit apply-settings proposal.nix --preview`. Read the configuration and package diffs. You can stop here with the current system still active. Work in your own directory as a regular user.

Run `oninix-spirit apply-settings proposal.nix` to review the proposed build again. Answer **n** to decline. If you approve, authenticate in the terminal when prompted. Check the result before making another change. For example, if you added GNU Hello to a system without it, run `/run/current-system/sw/bin/hello` and look for `Hello, world!`. The same user can run `oninix-spirit undo` while the recorded state still matches. See the [manual workflow](nix/agents/reference/safe-change.md).

**To ask an agent for a proposal**, press **Super+A**, or hold **Right Ctrl** and say it. "Install Blender." "Turn on the gaming set." "Add the German layout."

1. Claude Code, Codex, or Antigravity edits a scratch copy of `settings.nix` in a sandbox. Set up an account and choose the default in **Control Station → Agents** first (the AI set packages Claude Code, Codex and Ollama. Antigravity works when installed with file-backed OAuth or `GEMINI_API_KEY`, as the sandbox does not expose desktop keyring OAuth). OniNix takes only that file as a configuration proposal. The agent CLI can refresh its own login. Your request and configuration can go to the provider, so keep secrets out of both.
2. OniNix builds the proposal. If the build fails, the running system stays active.
3. You get the config diff and the package diff.
4. **Apply** asks for sudo and switches to exactly the build you looked at. `oninix-spirit undo` puts the previous settings back, byte for byte, and activates the previous system again as a new generation.

> **Review before applying.** A NixOS configuration can change anything an administrator can. Rollback covers system software and configuration. Files in your home directory keep their current contents.

### Local history and privacy

- Spirit records only the time, scope and operation of successful changes in `$XDG_STATE_HOME/oninix/spirit/events.jsonl` (by default under `~/.local/state`). Each write keeps at most 100 events from the past 30 days.
- Older installations may still have a separate `history.jsonl` containing requests. Review that file privately before deciding whether to keep it.
- Undo and recovery need separate configuration snapshots. Keep credentials out of configuration files and prompts.

## Voice

Hold **Right Alt** in a text field, speak, let go. The text lands where your cursor is. Whisper runs on your machine, the audio doesn't go anywhere.

On first login `oninix-voice-profile` looks at what you have (NVIDIA, AMD or Intel through Vulkan, or just the CPU), downloads a model sized for it and benchmarks it. It steps down from that model toward a target of about three seconds. In a VM without GPU, or on a potato, dictation stays off and **Control Station → System → Software → Voice and machine spirit** tells you why and lets you turn it on anyway. Small models are worse with languages other than English. Just so you know.

For first-run troubleshooting, see the [dictation status on a VM without GPU acceleration](docs/screenshots/voice-disabled.png).

## What is inside

### Desktop and windows

- Switch between Classic twin panels, Omarchy Dock, BeOS / Haiku Deskbar, Plasma Breeze with Kickoff and Lagoon. Welcome offers four presets. Choose Lagoon in Control Station. Panel and compositor styles are independent.
- Tiling or floating per workspace: a floating workspace works like a classic desktop, with windows at a comfortable size, shadows and titlebars (animated left-aligned Pin button, close, maximize, minimize to the panel).
- Folio handles folders and file dialogs. See [optional SSHFS folders and camera import](docs/folio-devices.md) for setup and limits. Open a file from the Shelf or drop several there to keep them handy between apps.
- `Print` copies the focused display to both the clipboard and the Shelf. Remove sensitive captures from both. You can take a scrolling screenshot with `Ctrl+Shift+Print` or sample a color with `Super+Print`.

### Media and power

- Live wallpapers from Wallpaper Engine's Steam Workshop with the Gaming set: browse, customize and place them; they pause under your windows, step aside in Game mode and when another app needs the video memory.
- Auto-lock respects visible fullscreen windows, visible Wayland idle requests and systemd idle blockers. A maximized editor or a background D-Bus ScreenSaver request alone will not keep the session unlocked.

### Panels and appearance

- Control Center keeps everyday toggles and sound one chord away. Tools puts capture, clipboard and workspace actions on the bar. Control Station is the searchable home for deeper settings, including agent accounts, active idle/sleep inhibitor locks, saved Wi-Fi priority, manual Night Light warmth, and notifications.
- Square or Soft panel corners, separate app-window corners, Retrosmart (Haiku-inspired 3D isometric), Papirus and Breeze icon themes, and palette tint for Launchpad, Dock and pinned icons. The Dock can use generated monochrome app icons.
- A resizable Launchpad, a searchable launcher, clipboard history with previews, a file Shelf, and Alt+Tab across workspaces.

### Widgets and daily tools

- Movable desktop cards for today's agenda and an audio spectrum. The music visualizer also opens in its own window, and the lock screen can show audio levels.
- Notebook: Markdown notes (point it at an Obsidian vault), calculator, timers, dictation and meeting transcripts.
- Notification history stacks messages by app. Choose where popup stacks land and use do not disturb and delivery rules to quiet noisy apps.
- Calendars: Google, Microsoft 365, iCalendar feeds.
- Palettes with day and night switching, wallpapers, lock screen, all in the same colors.

### Gaming and boot

- Game mode with the Gaming set: switches on by itself when a game starts, pauses selected apps and services and restores them when the game closes.
- The GRUB menu keeps generation numbers and dates visible beside the ASCII Relay mark. During startup, columns of characters fall into place in Plymouth. Press Esc for the boot log. The disk prompt and sign-in screen stay still.
- Relay artwork on the lock screen, desktop icons and Fastfetch.

### Screenshots

| Lagoon | Plasma Breeze |
| --- | --- |
| [![Lagoon layout](docs/screenshots/lagoon.png)](docs/screenshots/lagoon.png) | [![Plasma Breeze and Kickoff](docs/screenshots/plasma-breeze.png)](docs/screenshots/plasma-breeze.png) |

[Browse all screenshots](docs/gallery.md) · [Desktop shortcuts](#keys-worth-knowing)

<details>
<summary>Installer walkthrough</summary>

[![Disk selection](docs/screenshots/installer-disk.png)](docs/screenshots/installer-disk.png)

[![Optional sets](docs/screenshots/installer-sets.png)](docs/screenshots/installer-sets.png)

[![Encrypted install summary](docs/screenshots/installer-summary.png)](docs/screenshots/installer-summary.png)

</details>

#### Boot and recovery

At the encrypted disk prompt, press **Esc** to see the boot log. Press **Esc** again to return to the prompt.

| GRUB | Plymouth |
| --- | --- |
| [![Installed GRUB menu](docs/screenshots/grub.png)](docs/screenshots/grub.png) | [![Relay in Plymouth](docs/screenshots/plymouth.png)](docs/screenshots/plymouth.png) |

| Disk unlock | Sign-in |
| --- | --- |
| [![Unlock the encrypted disk](docs/screenshots/luks-unlock.png)](docs/screenshots/luks-unlock.png) | [![Sign in to the desktop](docs/screenshots/greeter.png)](docs/screenshots/greeter.png) |

The boot and sign-in images come from `86e5c4b`. The [gallery](docs/gallery.md) also shows the [live ISO menu](docs/screenshots/live-grub.png), [a rejected sign-in](docs/screenshots/greeter-retry.png) and [the previous generation selected for one boot](docs/screenshots/rollback-grub.png). The desktop and installer examples use earlier 0.5.2 development builds.

## Desktop apps

I like the small, focused apps from the [Omarchy team](https://github.com/omacom). OniNix packages Folio, Omasnap, Omaview, Omacalc and other tools with Nix. Omasnap sends captures to the Shelf, so you can drag a screenshot straight into another app. See [NOTICE](NOTICE) for upstream credits and licenses.

### External monitor brightness on laptops

DDC controls appear for detected monitors when laptop power support is enabled and your account has access to the matching I2C device. Enabling `hardware.i2c.enable` in your machine configuration adds `ddcutil` on that profile. Device access stays under your local policy. On the desktop layer, the host distribution supplies both the tool and device permissions.

## Agents and the harness

OniNix OS 0.5.2 includes two separate tools, [ForgeBraid 1.1.0](https://github.com/ilyakubryakov/forgebraid/tree/00e4c908f6a901b51512de011f369a33b3474b53) and [Fleetwright from 2026-12-23](https://github.com/ilyakubryakov/fleetwright/tree/40d4fb4204ec8a25a5d464b01c13d44309353087). The optional desktop layer leaves both installations to the host.

| Task | Where to start |
| --- | --- |
| Inspect a branch or read a patch | Open the repository in ForgeBraid. Version 1.1 can follow your OniNix palette. |
| Check which Fleetwright installation ForgeBraid found | Run `fbraid fleetwright status` in a terminal. The first line shows the detected runtime. The installer revision refers to ForgeBraid's optional private copy. |
| Inspect the same project in a terminal | Run `git status -sb` in the repository and use `fleet-search` to look up a decision in an indexed vault. |
| Review system settings | Follow the [Machine Spirit workflow](#the-machine-spirit) or the [manual procedure](nix/agents/reference/safe-change.md). |

On **OniNix 0.5.1**, install ForgeBraid separately. The Fleetwright package in that release predates `agent-console`. Choose **Agents > Install Fleetwright** in ForgeBraid if you have no compatible checkout.

### Agent instructions

When you select the AI set in the installer, Claude Code and Codex get instructions that explain this system: it is a NixOS flake in `/etc/nixos`, `settings.nix` is the file to change, build and read the diff before you switch, and `nixos-rebuild switch --rollback` takes you back. They also know the `oninix.*` options and the `oninix-*` tools.

The instructions live in the system, so an OniNix update updates them. Claude Code reads `/etc/claude-code/CLAUDE.md` and two skills from `/etc/claude-code/.claude/skills`. Codex reads the same two skills from `/etc/codex/skills` and a short pointer from `/etc/codex/config.toml`. If you set your own `developer_instructions` in `~/.codex/config.toml`, it replaces that pointer. The longer pages (options, safe changes, tools, workflow) are in `/etc/oninix/agents`, which exists on every OniNix machine, and agents open them only when they need them. Your own `~/.claude` and `~/.codex` files stay yours.

The instruction files are opt-in.

- `oninix.agents.instructions.enable` is off by default, and the installer writes `oninix.agents.instructions.enable = true;` into `settings.nix` when you choose the AI set.
- If you are upgrading from 0.3, nothing in `/etc/claude-code` or `/etc/codex` changes until you add that line yourself, so an update never takes over agent policy you manage by hand.
- With it on, OniNix owns `/etc/claude-code/CLAUDE.md`, the two skills and `/etc/codex/config.toml`. A file you made by hand at one of those paths is replaced at activation, and turning the option off does not bring it back.
- To keep your own while the option is on, define the same `environment.etc` entry in `settings.nix`: your definition wins, and if you give only `text` it is installed as a read-only copy unless you set `mode`.

You can use Fleetwright without installing system-wide agent instructions.

### Sessions and project memory

Install a coding agent through the AI set or on your own. Run `agent` in a project terminal to start or resume a tmux session. `fleet-search` finds earlier decisions in your notes, `agent-ledger` shows where tokens went, and `agent-review` asks the other agent to check a change.

With `oninix.agents.enable` on (the default with the AI set), two user timers refresh the search index and the ledger every hour, and they wait while Game mode is on. If an earlier Fleetwright `install.sh` left its own units in `~/.config/systemd/user`, they shadow the system units. To remove the old user units, run `./install.sh --uninstall` from that checkout.

At login, the same option creates any missing starter vault (`~/Vault`) and config (`~/.config/fleetwright/config.toml`). It never overwrites them. `oninix.agents.vaultPath` sets the initial location. To change it later, edit `vault_path` in the Fleetwright config. Control Station → Agents shows the notes folder and installed instructions. Turning off `oninix.agents.enable` keeps the tools and your existing files.

If your installation lacks `AGENTS.md` or `CLAUDE.md` in `/etc/nixos`, enable `oninix.agents.enable` and run `sudo oninix-agents config-docs` to add them. It only creates missing files, in a root-owned `/etc/nixos`.

## Install

Download and verify [oninix-latest-x86_64.iso](https://oninix.k3lmiir.eu/iso/oninix-latest-x86_64.iso) (see [Get the ISO](#get-the-iso) above). If you saved the file under another name, run `sha256sum` on that file and compare the result with the line in [SHA256SUMS](https://oninix.k3lmiir.eu/iso/SHA256SUMS) by eye.

### Verify on Windows

In PowerShell in the download folder:

```powershell
(Get-FileHash oninix-latest-x86_64.iso).Hash
```

Compare the result with the line for `oninix-latest-x86_64.iso` in [SHA256SUMS](https://oninix.k3lmiir.eu/iso/SHA256SUMS) (PowerShell prints it in capitals, that's fine).

### Or build it

You need about 25 GB of free disk. The first build downloads around 15 GB.

On Linux, install Git and Nix, then build:

```sh
sh <(curl -L https://nixos.org/nix/install) --daemon
```

Open a new terminal so Nix is on your path:

```sh
git clone https://github.com/ilyakubryakov/oninix.git
cd oninix
```

These commands check out the public default branch. For an existing checkout, start here from the repository root. Check the version in `nix/release.json` first.

```sh
nix --extra-experimental-features 'nix-command flakes' build .#iso
cp -L result/iso/*.iso .
```

On Windows, build inside WSL2. In an admin PowerShell:

```powershell
wsl --install -d Ubuntu
```

Reboot if it asks, open **Ubuntu** from the Start menu and create a user. Then run the same Linux commands above inside Ubuntu, and copy the ISO to your Windows Downloads folder:

```sh
cp -L result/iso/*.iso "$(wslpath "$(cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')")/Downloads/"
```

### Write it to a USB stick

This wipes the stick.

On Windows, use [Rufus](https://rufus.ie). Pick the stick under **Device**, the ISO under **Boot selection**, leave **GPT** and **UEFI**, press **START**. When Rufus asks about an ISOHybrid image, choose **Write in DD Image mode**. ISO mode copies files and the stick won't boot.

On Linux, find the stick and write the image to the whole device, not a partition:

```sh
lsblk -d -o NAME,SIZE,MODEL,TRAN
sudo dd if=oninix-latest-x86_64.iso of=/dev/sdX bs=4M status=progress conv=fsync
```

Replace `sdX` with your stick (and replace `oninix-latest-x86_64.iso` with the built `.iso` filename if you built it from source). Get the target device wrong and you erase another disk. GNOME Disks with **Restore Disk Image** or Fedora Media Writer do the same with a window.

### Boot and install

Boot the stick in UEFI mode with Secure Boot disabled. Click **Install OniNix** on the live desktop or run `oninix-install-gui`. For the terminal wizard, run `oninix-installer`. Have an internet connection and an available target disk of at least 32 GB.

The base desktop needs an x86-64 CPU and DRM/KMS graphics. Allow at least 4 GiB of RAM for installation and several apps. Earlier tests at 2 GiB filled swap. The 0.5.2 OS test guests use 12 GiB.

The installer asks for the disk, encryption, your name, login, password, computer name, time zone and keyboard layouts. Graphics and laptop are detected. Then you tick what you want:

- **Gaming:** Steam, Proton, Game mode, launchers
- **Coding:** editors, toolchains, developer tools
- **Music:** low-latency audio and a DAW
- **AI:** Claude Code and Codex (the machine spirit uses one of them, or Antigravity with file-backed OAuth or `GEMINI_API_KEY`) and local models through Ollama
- **Unity:** Unity Hub and the editor launcher

The installer has two modes. Pick one first.

- **Erase a whole disk:** it wipes the disk you picked, writes a new partition table, makes a 1 GB boot partition and one btrfs partition with the subvolumes `@`, `@home` and `@nix`, and can encrypt it with LUKS. It does all of that itself, on the one disk you reviewed, without any storage tool that works across disks. I refuse a disk that carries LVM, RAID, ZFS, bcache or Windows dynamic-disk data, a filesystem that spans another disk, or anything stacked on it, because wiping it could damage other disks. Clear such a disk in GParted first.
- **Use prepared partitions:** I use this to keep Windows or another system. You create one new, empty, unformatted partition yourself (steps below) and pick it as the root. I format only that partition as btrfs, with the same subvolumes. I mount the existing EFI system partition at `/boot/efi` and never format it. `/boot` stays on the root filesystem, because the Windows EFI partition is usually only 100 MB. I check the free space on the EFI partition before I touch anything. GRUB's files are written once, at the end, into their own folder `EFI/OniNix-xxxxxxxx`. I register exactly one firmware entry for that folder myself and refuse to continue if another EFI partition already has an entry with a matching name, so I never replace the boot folder or firmware entry of another install. The root and the EFI partition have to be on the same disk in this version, because some firmware cannot start GRUB from another disk without the boot menu. Cross-disk installs are planned for later. OniNix then becomes the first firmware boot entry. Windows stays reachable from the firmware boot menu. The GRUB menu may also list it (through os-prober), but I do not promise that.

Before writing, the installer shows the disk model, serial number and size, every partition and what happens to it, and a Plan ID. The Plan ID also covers the boot session and the installation settings and disk identities, so a saved ID is useless after a reboot or a changed answer. Partitions that are not selected are listed as untouched. In the graphical wizard, read the plan, tick the warning and type the exact action and device shown. Back clears that confirmation. Just before the first write it reads the disks again and refuses if anything differs from the plan. It opens the disk by its kernel sequence number, keeps that handle open and checks it before and after every tool run. That is a strong check, not a lock: the write guarantee assumes the disk is not unplugged or replaced while the install runs, and virtual devices that can be hot-replaced are not supported in this version. While it works I stop the desktop's automounting and refuse to start if a partition editor (GParted, cfdisk) is still running. The installer holds an exclusive lock during each backend operation.

The installer works out which disk it booted from (the boot stick records it early, before Copy to RAM) and leaves that disk alone. The exact rules: a recorded boot disk is excluded by its disk sequence number even if its size looks different, and an incomplete or inconsistent record counts as "could not tell". If it cannot tell and the session runs from the medium, it refuses, because erasing the medium would kill the running installer. If it cannot tell and the session runs from RAM (Copy to RAM), it hides every removable or USB disk and every disk with an ISO signature, and for any other disk you have to type the last 4 characters of its serial number. That is an override: the screen says plainly that the chosen disk will be erased even if the ISO file lives on it, and I cannot protect you from a wrong confirmation.

The install writes a small record (`/var/lib/oninix/install.json`, root only, mode 0600) with the identities of the new filesystems. If the last step (writing the boot loader) fails, I do not tear anything down. The new system stays installed and mounted. The terminal wizard offers a retry. The graphical wizard reports the repair command. Later you can boot the OniNix USB stick again (the installer lives only there) and run `oninix-installer --repair-boot ROOT_UUID` (the filesystem UUID of the installed btrfs root, for an unencrypted install) to write only the boot loader. It inspects the root read-only without replaying the btrfs log first, and refuses a root that has no matching record or whose partitions (root, LUKS, EFI: UUIDs, PARTUUIDs, type) do not match it. A retained target has to be unmounted first. For an encrypted install, unlock the volume first and give the UUID of the btrfs inside. No reformatting is ever needed.

The live system also has **GParted** (with NTFS, FAT, ext4, btrfs and exFAT tools) and `cfdisk`. Open GParted from the live launcher or run `sudo cfdisk` in a terminal. Close the editor and click **Rescan** in the graphical installer.

The graphical wizard passes passwords to the installer through a private input pipe. It checks the network and the reviewed plan again before writing. Shut down when the installation finishes, remove the USB stick and start the machine.

On first sign-in, **Welcome to OniNix** offers a panel layout and matching effects, shows a few shortcuts and opens Control Station. Choose **Later** to defer setup. Launch `oninix-welcome` to revisit it. Desktop choices belong to your user profile. The wizard leaves `/etc/nixos/settings.nix` alone.

For automation, the command line also accepts JSON. `oninix-installer --inventory` prints the disks as JSON. `oninix-installer --plan answers.json` prints the plan as JSON with its `digest` and touches nothing. `oninix-installer --apply answers.json --plan-digest DIGEST` runs it, prints one progress line at a time, and refuses unless the plan built from the current disks has exactly that digest. Passwords are never in the answers file: it names files under `/run` (`password_file`, `luks_file`) that must be regular files of mode 0600 owned by root with a single line. I read them without following symlinks and delete them right after reading.

Your machine config lives in `/etc/nixos`: `settings.nix` is yours (and the spirit's), the rest is generated.

### Keep Windows

The [guest tests](docs/testing.md) use a synthetic neighboring partition. They do not cover a physical Windows or BitLocker installation.

This is the manual dual boot. I never resize or move anything for you, so you prepare the space first. Do the steps in this order:

1. Back up what matters. A partition change can always go wrong.
2. If the drive uses BitLocker, make sure you have the recovery key at hand (really tried, not just saved somewhere).
3. Suspend BitLocker protection in Windows. Keep it suspended until the last step, across the firmware changes and the reboots in between.
4. Still in Windows: turn off Fast Startup (Control Panel, Power Options, Choose what the power buttons do), open Disk Management, right-click the big Windows volume and choose **Shrink Volume**. Free at least 32 GB, more if you want room to work. Leave the space unallocated.
5. Shut Windows down completely, right before you boot the OniNix stick: hold Shift while you click Shut down, or run `shutdown /s /t 0`. Do not hibernate and do not restart into the stick. A half-closed Windows volume must not be touched from Linux.
6. Boot the OniNix stick in UEFI mode with Secure Boot off and start **Install OniNix**. Open **GParted** from the live launcher and verify the target disk. Create one partition in the freed space of type Linux filesystem and leave it **unformatted**. Do not touch the Windows partitions or the EFI partition. I refuse a partition that already holds a filesystem or any other signature: delete it and create it again unformatted.
7. Close GParted. In the installer click **Rescan**, choose **Use prepared partitions** and select the new one as root, and the existing EFI system partition (vfat, about 100 MB). Read the plan and confirm twice.
8. After the install, start Windows for the first time from the firmware boot menu (**Windows Boot Manager**), not from GRUB, and resume BitLocker protection there.

The GRUB menu may list a Windows entry, but I do not promise that it always appears. If it is missing, or the firmware starts OniNix first and you want Windows, open the firmware boot menu (often F12, F9 or Esc at power-on) and pick **Windows Boot Manager**. Windows keeps its own boot files on the EFI partition, and I never change them.

The limits, honestly:

- UEFI only. Secure Boot must be off in the firmware, because the GRUB I install is not signed.
- Basic GPT disks only. Windows dynamic disks and Storage Spaces are refused.
- No encryption in this mode yet. Use the whole-disk mode for LUKS.
- I do not resize, move or delete partitions. You prepare the space.
- The root partition must be at least 32 GB, new, empty, unformatted, and not mounted.
- If the session runs from RAM (Copy to RAM) and I cannot tell which disk it came from, I hide every removable or USB disk and every disk with an ISO signature.
- Windows updates can rewrite the boot order and put Windows first. The firmware boot menu or `efibootmgr` puts OniNix back.

## On Ubuntu, Fedora or Arch

I made this desktop available as a Nix layer on x86-64. From a clone of this repository, run:

```sh
./oninix-install
```

See the [guest results](docs/testing.md) for Ubuntu 26.10, Fedora 45 and Arch Linux. On Fedora, run `./oninix-install --fedora-copr` to enable the community `sdegler/hyprland` COPR for the Hyprland stack. Arch runs a normal full pacman upgrade. Pick **OniNix** at the login screen.

The layer uses Hyprland's Lua configuration and needs Hyprland 0.55 or newer. Ubuntu 26.04 LTS ships an older version. I run the installer with my regular user and authenticate through sudo if asked.

On first install you can pipe a downloaded installer into `bash -s -- --source FLAKE`. With no `--source`, the script uses this GitHub repository over SSH. Reinstalling keeps the source in your saved layer flake.

I use the distro's Hyprland, lock screen, login, audio and graphics drivers. Nix supplies the OniNix panels and desktop utilities. The layer leaves ForgeBraid and Fleetwright to the host. The panels use Qt software rendering, so palette tint leaves app icons in their normal colors and the shader-based music spectrum is unavailable. The layer profiles Whisper on the CPU. Apps I add that need OpenGL or Vulkan may need a driver wrapper.

**Super+A** still opens the machine spirit. It can change the list of nixpkgs package names in `~/.config/oninix/layer/flake.nix`. Sign in to Claude Code or Codex first. Review the build and apply it, or run `oninix-spirit undo` to roll back the profile. Sign out and back in to reload it. Full system rollback requires OniNix on NixOS. For a local clone, pull the branch before checking for a layer update.

To remove the layer, sign out and run `./oninix-install uninstall` from the clone. I leave your settings, Nix and the packages the installer added through your distro package manager in place. The number of packages depends on your host and its repositories. If OniNix set up SDDM, removing the last OniNix user restores the previous login setup for the next boot.

## Updates and going back

I ship OniNix in releases, about every two weeks, with a hotfix in between when something is broken. The `main` branch moves only when I cut a release; the daily work happens in the `next` branch. So when the panel says an update is waiting, it is a new release. `cat /etc/os-release` shows which one I run (`ONINIX_VERSION`), and so does the Updates card in the panel.

The panel checks the OniNix input about once a day. When a newer release is out, the card shows `OniNix 0.5.1 → 0.5.2` and a few plain lines about what changed. **Update** opens a terminal that prints the same lines and asks before it builds anything. It builds exactly the revision I just showed. If `main` moved while the terminal was open, it tells me and asks again instead of building something else. A system installed before release numbers existed shows up as `0.3 or earlier`. The terminal update, the machine spirit and the layer update share one lock. A second one stops at once and says who holds it.

To go back, I pick an older generation in GRUB, or I run `sudo nix-env --profile /nix/var/nix/profiles/system --switch-generation N` and then `sudo /nix/var/nix/profiles/system/bin/switch-to-configuration switch` for generation N. A generation brings back the system and its configuration. It does not bring back what lives outside the system: my home folder, `/var/lib` data, settings written by a newer desktop, or database changes made by a program. OniNix keeps its own state changes small and recorded: `/var/lib/oninix/schema.json` and `~/.local/state/oninix/schema.json` list the migrations that already ran. They run once, in order, after an update or at login, and never block either. If one fails, `oninix-doctor` says so and it runs again next time. The previous generation stays in GRUB until you remove it. If a switch is interrupted or fails, `oninix-doctor`, the panel and the next update report it first. `sudo oninix-maintenance recover` shows the record, with its id, and offers six actions. Each one acts only on the record I was shown.

- **retry**: switch to the system that was recorded. It only runs if `/etc/nixos` is still exactly what that system was built from.
- **rebuild**: build the recorded change again, for example after a power cut lost the build, and switch only if the result is exactly the recorded system.
- **back**: select the generation that ran before, the same one and not a copy, and put the old `flake.lock` or `settings.nix` back only if I have not touched that file since. Otherwise it leaves my file and says so.
- **restore**: put the old `flake.lock` or `settings.nix` back, with the same guard, and do not touch the running system. It lists exactly which files it restored and which it skipped and why, for example because I edited them since.
- **keep**: close the record and change nothing else. If `/etc/nixos` already holds the new file while the running system is the old one, keep refuses and asks me to restore first, or to close the record anyway. Closing anyway leaves `/etc/nixos` as it is, and the next `sudo oninix-maintenance apply-system` applies what `/etc/nixos` says.
- **archive**: rename the whole record directory, with its saved files, to a new name in `/var/lib/oninix` in one step. Nothing is deleted. If the rename fails, everything stays in place and the other actions still work.

`apply-system` keeps two things apart. The release status says whether the running system was built from the release that `/etc/nixos` locks, judged by the content hash of the source, or by its revision when no hash exists. The configuration status says whether `/etc/nixos` is still what the running system was built from, as far as the updater applied it. If the release is installed but the configuration differs, it applies the configuration. If the input has no revision or hash at all, it says it cannot tell and rebuilds to be sure. A system the updater never rebuilt has no configuration record yet, so it says that too.

Both the old and the new system stay protected from garbage collection until the record is closed. If the old generation is already gone, I choose keep or restore. A change runs as one systemd unit, `oninix-system-apply`, so a second change cannot start while it is running, even if the terminal that started it is closed.

Choosing an older entry in GRUB changes the running system for that boot. The system profile and `/etc/nixos` still refer to the newer configuration. Switching the system profile by hand is a separate operation. Neither action restores home files.

If I booted an older entry from GRUB, the system profile and the running system differ and an update stops with an explanation. Either I reboot into the newest generation, or I run `sudo nix-env --profile /nix/var/nix/profiles/system --switch-generation N` for the generation I am running (the message names N), and then update.

The updater copies `/etc/nixos` before it builds, so that tree has limits. It may hold plain files and directories only; a symlink or a special file stops the update and the message names the path. Everything must belong to root and not be writable by others, each file may be at most 1 MiB, the whole tree 64 MiB, at most 4000 entries and 8 levels deep. A `.git` directory and a `result` symlink at the top are left out, and so are the updater's own temporary files at the top, named like `.settings.nix.0123abcd.oninix-new`. Empty directories and a `result` directory in a subfolder are kept.

I can follow `next` instead of releases. In `/etc/nixos/flake.nix` I change the input to `inputs.oninix.url = "github:ilyakubryakov/oninix/next";` and update. Fair warning: `next` is where I work. It can be half finished or broken for a day, and the panel will offer a new revision whenever I push one. Going back to `main` is the same edit in reverse. Installs that point at the old `oninix` branch keep working.

I use `oninix-doctor` to check failed services, disk health, crashes and backups. It leaves out crashes of headless browsers that agents use for screenshots and of programs built in `/tmp`, and `oninix-doctor --ack-crashes` marks what I've already looked at. `oninix-doctor --events` shows the last day of activity, and `/var/lib/oninix-maintenance/last-rebuild.txt` shows the package changes from my last switch.

I can enable local backups with `oninix.backup.enable = true;` in `settings.nix`. I mount a root-owned backup disk at `/mnt/oninix-backup` (or set `oninix.backup.mountPoint`), create a root-owned password file at `/etc/oninix/backup-password` with mode 0600, and keep a separate copy of the password. After a rebuild, `sudo oninix-backup init` creates the encrypted restic repository. OniNix backs up my home and `/etc/nixos` daily and tests a restore weekly. I can run `sudo oninix-backup snapshots` or `sudo oninix-backup restore latest /path/to/empty-directory` whenever I need it.

I can also set `oninix.hardware.autoMount = true;` to mount removable media automatically when my desktop session is active.

## Keys worth knowing

| Keys | Action |
|---|---|
| Super + A | Machine spirit |
| Hold Right Ctrl | Talk to the machine spirit |
| Hold Right Alt | Dictate into the focused field |
| Super + Space or Super + K | Open the command palette |
| Ctrl + Space in the palette | Inspect actions for the current result |
| Esc in the action list | Return to the selected result |
| Super + D | Launchpad |
| Super + , | Control Station |
| Super + Ctrl + C | Control Center |
| Super + Ctrl + U | Notification history |
| Super + Ctrl + V | Music visualizer |
| Super + N | Notebook |
| Super + Shift + V | Clipboard history |
| Super + / | Shortcuts you use every day |
| Super + Shift + H | Every shortcut |
| Alt + Tab | Switch windows |
| Super + E | Folio file manager |
| Ctrl + Print | Omasnap editor |
| Ctrl + Shift + Print | Scrolling screenshot |
| Super + Return | Terminal |
| Super + Shift + Space | Float or tile the current workspace |
| Super + Alt + V | Pin or unpin the active floating window |
| Super + L | Lock |

![Shortcuts](docs/screenshots/cheatsheet.png)

## Floating workspaces and titlebars

Press **Super+Shift+Space** and the workspace floats: windows open at a comfortable size in the middle, step off each other, get shadows and titlebars with an animated left-aligned Pin button, close, maximize and minimize. In the BeOS / Haiku compositor style, full-width titlebars turn into compact yellow Haiku window tabs. Minimized windows wait on the panel. Press **Super+Shift+Space** again and they tile. OniNix remembers the choice per workspace, and the window mode button on the panel floats every workspace at once.

The titlebars come from Omarchy's titlebars plugin, and a Hyprland plugin runs inside the compositor. So OniNix keeps it on a short leash. The live ISO includes a matching build for offline startup. On an installed system a background service builds the plugin after an update against the Hyprland you have, and the session loads it only when it was built for exactly that Hyprland. If it doesn't build, you get floating windows without titlebars, never a broken login. If Hyprland ever crashes while the plugin is loaded, the next session leaves it off and tells you how to turn it back on. `oninix.titlebars.enable = false;` in `settings.nix` drops it.

## Live wallpapers

With the gaming set, **Control Station → Themes & wallpapers → Wallpaper → Live** browses Wallpaper Engine's Steam Workshop (you need Wallpaper Engine in your Steam library and your own [Steam Web API key](https://steamcommunity.com/dev/apikey), stored with `oninix-livewall key set`). Videos, scenes and web wallpapers play on the main display, with their own settings and placement. They pause when windows cover the desktop, unload in Game mode, and when a game or another app needs the video memory they step aside and leave a still of themselves. `oninix.liveWallpapers.enable` turns them on or off independently of the gaming set.

Installed video projects play without Wallpaper Engine assets or a Steam Web API key. Workshop browsing and scene playback still need their respective Steam setup.

![Live wallpaper setup in a VM without Wallpaper Engine or a Steam Web API key](docs/screenshots/wallpaper-live.png)

## Make it yours

- Drop a `~/.config/oninix/hypr/user.lua` for your own Hyprland bits, or a module with the same name as one of ours to replace it.
- Palettes, wallpapers, panels and icons are in Control Station.
- System stuff goes to `/etc/nixos/settings.nix`, by hand or through the spirit.

## Repository

| Path | What |
|---|---|
| `flake.nix` | The NixOS module, the ISO and the demo VM |
| `nix/modules/` | System side: desktop, boot, voice, updates, the spirit |
| `nix/installer/` | The disk installer |
| `nix/layer/`, `oninix-install` | The desktop layer and its distro installer |
| `nix/template/` | The machine flake the installer writes |
| `nix/agents/` | Instructions for coding agents and the per-user seed tool |
| `desktop/hypr/` | Hyprland, in Lua |
| `desktop/quickshell/` | Panels, Control Station, Notebook |
| `desktop/bin/`, `desktop/lib/` | The `oninix-*` commands |
| `desktop/themes/` | Palettes and templates, rendered at build time |
| `docs/` | Screenshots and the one-page site |

`nix flake check` builds the demo system and runs the repository checks. `nix build .#nixosConfigurations.demo.config.system.build.vm` gives you a VM to poke at.

## Licenses

MIT for my code. Palettes, fonts and the rest keep their own licenses, see [NOTICE](NOTICE).

---

[Back to top](#top) · [Documentation](docs/README.md) · [ForgeBraid](https://github.com/ilyakubryakov/forgebraid) · [Fleetwright](https://github.com/ilyakubryakov/fleetwright)
