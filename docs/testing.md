# Testing OniNix

[OniNix](../README.md) / [Documentation](README.md) / Testing

Use a disposable VM with UEFI, Secure Boot off, internet and an empty virtual disk. Disconnect real disks and shared folders. [Try the ISO](../README.md#try-in-a-vm) before you install. Back up files separately before testing on hardware. Booting an older generation does not restore files in your home directory.

[Results](#results) · [Send a report](#send-a-useful-report) · [Recheck a result](#recheck-a-result)

## Results

For the [0.5.1 test summary](https://github.com/ilyakubryakov/oninix/releases/tag/v0.5.1), see the release notes. The older checks below apply only to the version shown.

A row covers one version, environment and task. **Tested** means the maintainers ran it, **Reported** means a user described it, **Untested** means there is no result yet. **Unsupported** is outside the stated requirements. An empty result means no attempt. Record failures and blocked attempts even when the next attempt succeeds.

### 0.5.2

#### ASCII boot artwork

The boot and sign-in captures use `86e5c4ba564fff228cae56bb75da7c7c47153b2c` (ISO SHA-256 `647e5e2e0cb842313535a27e74c5c51829e012aa45505256789aca2529a194cc`). We checked GRUB in disposable UEFI guests at 1920 × 1080 and 1024 × 768. During the live splash, pressing Esc showed the boot log without leftover graphics in the next captured frame (40 ms later).

We installed with disk encryption, removed the ISO and booted from the virtual disk. At the unlock prompt, Esc opened the log and a second press restored the same prompt pixel for pixel. The sign-in screen rejected a wrong password and accepted the next attempt. The logo stayed still throughout.

After adding a second generation, we selected the first in GRUB and signed in again. The running system matched the first generation while the system profile still pointed to the second. The full installation and upgrade matrix below covers the earlier build.

#### Earlier release candidate

Tested locally on 2026-12-24. The exact candidate is `ed037f2f03a28f5a6c74387732c774b235c9ca76`. The x86-64 ISO is 4,223,729,664 bytes. SHA-256 is `42689d3076b741e989c4a18381da0d345c41d64d068334caa795c8e0453b5506`. The three distribution parts passed their individual checksums and reassembled byte for byte. The local quick checks, release guard tests and pinned Nix flake checks passed. The separate desktop suite passed all 195 tests with the optional dependencies available.

#### Full OS

The automated driver used new QEMU/KVM guests with OVMF, six vCPUs, 12 GiB RAM and a 72 GiB virtio disk. It exercised the graphical installer's plan and apply backend with a synthetic account. Each row counts independent installations. The three interruption checkpoints belong to the same recovery run.

| Route | Result | What was checked |
| --- | --- | --- |
| Guided installation | Pass, 2/2 | No writes during offline refusal. Checked the EFI loader and firmware entry, removed the ISO, signed in and completed Welcome. |
| Upgrade from 0.5.1 | Pass, 2/2 | Booted the published 0.5.1 image, installed it, applied the local candidate and rebooted. After undo, selecting the original GRUB entry booted 0.5.1 with the newer system profile, configuration and home marker intact. |
| Prepared partitions | Pass, 1/1 | Installed with an existing EFI system partition. Verified the EFI marker, partition UUID and neighboring volume hash, then booted without repair. |
| Guided installation with EFI repair | Pass, 1/1 | Moved the EFI loader aside. Repair restored it and preserved the EFI marker and both filesystem IDs. The guest then booted from disk. |
| Prepared partitions with EFI repair and interrupted changes | Pass, 1/1 | Forced firmware registration failure, checked the instructions and retained mounts, then verified preservation and boot after repair. Interrupted changes after journal creation, a file write and profile switch. Recovered at each checkpoint. A second recovery made no changes. |

The upgrade source ISO had SHA-256 `8c7b936c04ac288affb5ea0ea140b7bdca9581b7bc637a10e0287002ea2ce8e8`. The upgrade fixture used a local copy of the candidate with a verified NAR hash. It did not download an unpublished update from GitHub. All seven runs included preview, decline, apply, the GNU Hello check and undo. The original settings and lock hashes were verified after undo.

A separate boot with no network adapter loaded the bundled titlebar plugin. The launcher opened Apps and Projects. After choosing between two similarly named repositories and backing out of the action list, the selection was preserved. The terminal opened in the selected directory. ForgeBraid detected the packaged Fleetwright runtime. The [gallery](gallery.md) shows development builds, including an earlier graphical installation with encryption, the Coding set, a rejected sign-in and a return to the desktop.

#### Optional desktop layer

Tested on prepared x86-64 guests with native Hyprland, imported Nix packages and SDDM automatic login. On every system both launcher shortcuts and direct CLI categories worked. There were no Hyprland configuration errors or panel restarts. Two removals left user settings and unrelated files in place.

| Guest | Hyprland | Result |
| --- | --- | --- |
| Ubuntu 26.10 | 0.56.2 | Pass. Recovered from a failed Nix step after installing SDDM and interrupted session registration. Preserved directory permissions. |
| Fedora 45 | 0.57.2 | Pass, including upgrade from 0.5.1. Preserved a replacement login link and refused a conflicting drop-in directory. A Qt locale warning did not change the result of the launcher command. |
| Arch Linux | 0.57.2 | Pass for registration, sign-in, both launcher routes and repeated removal. |

These results cover the named guest configurations only. The layer runs did not test manual password entry, a reboot after removal or a clean online dependency install on every distribution. No physical hardware, Windows or BitLocker dual boot, real camera or paired physical desktops were validated for this version. Virtual disk tests do not establish safe hardware compatibility.

### 0.5 and 0.5.1

| Date | Version | Environment | Task | Evidence | Result | Limits |
|---|---|---|---|---|---|---|
| 2026-12-21 | [0.5](https://github.com/ilyakubryakov/oninix/releases/tag/v0.5) | QEMU/KVM, OVMF, virtio, 72 GiB | Graphical install with encryption and Coding, remove ISO, sign in, complete Welcome | Tested | Pass | VM only, [installer](https://github.com/ilyakubryakov/oninix/blob/v0.5/docs/screenshots/installer-summary.png) and [Welcome](https://github.com/ilyakubryakov/oninix/blob/v0.5/docs/screenshots/welcome.png) |
| 2026-12-21 | 0.5 → 0.5.1 (3a6e5e4) | QEMU/KVM, OVMF, virtio, 72 GiB | First upgrade harness attempt | Tested | Blocked | Host process stopped before a complete result. Repeated under a dedicated runner. |
| 2026-12-21 | 0.5 → 0.5.1 (3a6e5e4) | QEMU/KVM, OVMF, virtio, 72 GiB | Install 0.5, sign in, update, reboot, preview, decline, apply and undo | Tested | Pass, 3/3 | Local pinned source. Settings and home marker survived. Undo restored the post-update lock and active system as generation 4. |
| 2026-12-21 | 0.5.1 (3a6e5e4) | Two upgrade VMs | Select generation 1 in GRUB after undo | Tested | Pass, 2/2 | Running system returned to 0.5. Profile remained on generation 4. Settings and lock did not change. |
| 2026-12-21 | 0.5.1 (3a6e5e4) | QEMU/KVM, OVMF, virtio, 72 GiB | Fresh install, remove ISO, sign in, finish Welcome, reboot, review and undo | Tested | Pass, 2/2 | Whole virtual disk, no encryption. Installer backend and Welcome commands. Undo restored the initial system as generation 3. |
| 2026-12-21 | 0.5.1 (3a6e5e4) | Same fresh VMs | Refuse offline install, retry online, replace a missing EFI loader and boot | Tested | Pass, 2/2 | No writes before refusal. Both filesystem IDs and a neighboring EFI file survived repair. |
| 2026-12-21 | 0.5.1 (3a6e5e4) | KVM, prepared GPT, shared ESP, 128 MiB neighbor | Offline refusal, interrupted firmware registration, boot repair, login and reboot | Tested | Pass, 1/1 | Whole disk hash unchanged at refusal. ESP ID, existing EFI marker and neighbor hash preserved through repair. Synthetic volumes only. |
| 2026-12-21 | 0.5.1 (3a6e5e4) | Same prepared VM | Stop worker after journal, configuration write and profile selection. Reboot after each interruption, recover twice. | Tested | Pass, 3/3 phases | Concurrent writer blocked. Both targets live, pending roots removed on recovery. Files and running system matched the baseline. No physical power cut. |
| 2026-12-21 | 0.5 | PC with Secure Boot enabled | Boot the ISO | Unsupported | | Turn Secure Boot off before booting this image |
| 2026-12-21 | 0.5 | Physical laptop | Sleep and resume after installation | Untested | | A desktop screenshot does not establish hardware support |

The local candidate was `3a6e5e4aafc3af82d021814127ddc7b92ac38fdd`. The two fresh runs used ISO SHA-256 `8c7b936c04ac288affb5ea0ea140b7bdca9581b7bc637a10e0287002ea2ce8e8`. The upgrade runs used the published 0.5 image with SHA-256 `9a2411e06832dd82d0a6567d3cd63fd2c67040f74eaf6ae7c9cc6d6b47e8a585`. These counts describe the completed VM series only. The driver evolved separately during these tests. The last upgrade and the prepared storage exercise ran with driver 6a50513. The final GRUB check also matched the booted system to the original generation.

## Send a useful report

[Open the test form](https://github.com/ilyakubryakov/oninix/issues/new?template=boot-report.yml). A short report is enough.

1. Give the version, VM or hardware, GPU, storage type and firmware mode.
2. Select a result for each step you tried. Leave the others at **Not tried**.
3. Give the last successful step, the first failure and what you expected. For an update include the starting version. Distinguish Spirit undo, recovery of an interrupted change and booting an older generation.

The form is public. Do not include full logs, identifiers, private paths or credentials.

## Recheck a result

Maintainers link the public issue to a **Reported** row, identify a responsible component and add a separate **Tested** row when they reproduce it. For a failure, record a workaround if known, the candidate revision and the result of repeating the same steps. Never replace the original observation with the retest. Count attempts per task. Voluntary reports cannot establish a success rate for all users.

## What to check in Machine Spirit

The [Spirit command](../desktop/bin/oninix-spirit) can ask an agent or take a complete file. Use synthetic data for these checks. Independent tests live in [test_agents.py](../nix/tests/test_agents.py) and [test_updates.py](../nix/tests/test_updates.py).

| Boundary | What crosses it | What a test should prove |
|---|---|---|
| User to CLI | Text, voice transcription or a file. Shell history and process arguments can expose a request. | A dictated request cannot issue another Spirit command. Preview and refusal leave the system alone. See SpiritHistoryTests and WorkerTests. |
| CLI to provider | An optional networked agent receives a prompt, a working copy and access to its login. It can refresh the login. Provider retention is outside the local history policy. | An unusable login or failed agent stops the operation. Only the expected proposal file is read back. Agent text cannot announce local activation. See SpiritAgySupport and SpiritHistoryTests. |
| Proposal to Nix | Nix expressions can affect the entire OS. Builds can put configuration and derived files in the Nix store. Keep secrets out of both. | A failed build never reaches approval. A preview grants no later approval. Inspect the new diff in a terminal. See WorkerTests and SpiritHistoryTests. |
| Approval to the privileged worker | The OS uses sudo and a systemd unit. The worker receives a staged proposal, digests, the generation and the reviewed target. | Missing terminal, stale configuration, concurrent changes and a different rebuilt target must stop the change. See WorkerTests and RecoveryMatrixTests. |
| Activation to recovery | A system journal, saved configuration and store roots allow recovery. User undo data is separate. | Verify files, active system and profile. Preserve manual edits. Test recovery twice. The Desktop Layer uses its own profile and journal. See RecoveryMatrixTests and LayerTests. |
| Completion to local history | The local events file records time, scope and action. On write it keeps up to 100 events within 30 days. Older history, undo data, shell logs and provider records are separate. | Inject a marker into the request and verify it is absent from events. A write failure must not prompt another activation. See SpiritHistoryTests. |

## Maintainer VM check

Run only on a trusted Linux test host with KVM, Nix flakes, QEMU, OVMF, Python 3.11+, at least 12 GiB free memory for the guest and access to the package cache. The test drives the English live desktop using the US keyboard. It uses the graphical installer's plan and apply backend, a private 9p share and a new 72 GiB sparse disk. Never supply an untrusted ISO or revision. This test is intentionally separate from untrusted pull request CI.

Run from the checkout containing the test driver. Supply the complete commit to test. Use a revision that contains the guest probes. The driver reports its own SHA-256 and copies the probes from the requested revision. Keep one VM running at a time. On systems without the default OVMF path, pass `--firmware DIR` with `edk2-x86_64-code.fd` and `edk2-i386-vars.fd`.

```bash
revision=$(git rev-parse HEAD)
tools/vm-check "$revision"
tools/vm-check "$revision" --repair
tools/vm-check "$revision" --prepared
tools/vm-check "$revision" --prepared --repair --interruptions
tools/vm-check "$revision" --previous "$old_iso" \
  --previous-version "$old_version" --previous-sha256 "$old_sha256"
```

On a fresh installation, one preflight runs without network access. The probe checks the refusal and the guest disk write counter. The default route then installs and boots with the original EFI loader. With `--repair` the probe instead moves the guest EFI executable aside, runs boot repair, checks both filesystem IDs and a neighboring file, and boots from disk.

The optional `--prepared` exercise uses an existing FAT32 ESP, an empty root partition and a neighboring volume. It hashes the disk before and after the offline refusal. Adding `--repair` makes the guest firmware variable store read-only during installation to provoke registration failure, checks the retained target, restores write access, detaches the target and runs repair. The neighboring volume must be byte-identical and the original ESP marker must survive. This does not test a real Windows installation.

With `--interruptions`, the guest imports the installed worker and injects process exits after journal creation, after the configuration write and after profile selection before activation. Each phase has a separate boot, store liveness check, recovery and second recovery. The third case reproduces the profile change with nix-env. These are controlled worker exits followed by orderly reboots. They do not simulate abrupt power loss, a crash within an activation script or a full garbage collection.

The previous image needs the same setup interface. Use the checksum verified when obtaining it. The upgrade fixture redirects only the guest's OniNix input to the pinned source and checks its NAR hash. Each run removes the ISO before login, checks the Welcome service and its completion marker, boots from disk again, then tests manual preview, decline, apply and undo with GNU Hello. The upgrade route also selects generation 1 in GRUB after undo. It assumes the standard GRUB menu and counts the retained generations before reboot. It checks that the original system runs while the system profile and configuration still refer to the newer one. Inspect the printed version, current system, generation and file hashes. The marker is a file in a synthetic home directory. A failed run exits nonzero. Use `--keep-failure` for local diagnosis only. The retained directory contains a VM disk and disposable login data. Do not share it.

Before promotion, repeat both routes twice for the same revision, check the GRUB result and run `nix flake check` on that commit. Validate prepared storage, interrupted recovery and physical devices separately. The test is not a GUI walkthrough or a hardware certification. Do not publish a different commit on the strength of these results.

---

[All guides](README.md) · [Desktop gallery](gallery.md)
