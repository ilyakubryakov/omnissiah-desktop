# Testing OniNix

[OniNix](../README.md) / [Documentation](README.md) / Testing

Use a disposable VM with UEFI, Secure Boot off, internet and an empty virtual disk. Disconnect real disks and shared folders. [Try the ISO](../README.md#try-in-a-vm) before you install. Back up files separately before testing on hardware. Booting an older generation does not restore files in your home directory.

[Results](#results) · [Send a report](#send-a-useful-report) · [Recheck a result](#recheck-a-result)

## Results

For the [0.5.1 test summary](https://github.com/ilyakubryakov/omnissiah-desktop/releases/tag/v0.5.1), see the release notes. The older checks below apply only to the version shown.

A row covers one version, environment and task. **Tested** means the maintainers ran it, **Reported** means a user described it, **Untested** means there is no result yet. **Unsupported** is outside the stated requirements. An empty result means no attempt. Record failures and blocked attempts even when the next attempt succeeds.

### [0.5](https://github.com/ilyakubryakov/omnissiah-desktop/releases/tag/v0.5) · 2026-12-21

| Environment | Task | Evidence and result | Limits |
| --- | --- | --- | --- |
| QEMU/KVM, OVMF, virtio, 72 GiB | Graphical install with encryption and Coding, remove ISO, sign in, complete Welcome | **Tested** · Pass · [Installer](screenshots/installer-summary.png) and [Welcome](screenshots/welcome.png) | VM only |
| PC with Secure Boot enabled | Boot the ISO | **Unsupported** | Turn Secure Boot off before booting this image |
| Physical laptop | Sleep and resume after installation | **Untested** | A desktop screenshot does not establish hardware support |

## Send a useful report

[Open the test form](https://github.com/ilyakubryakov/omnissiah-desktop/issues/new?template=boot-report.yml). A short report is enough.

1. Give the version, VM or hardware, GPU, storage type and firmware mode.
2. Select a result for each step you tried. Leave the others at **Not tried**.
3. Give the last successful step, the first failure and what you expected. For an update include the starting version. Distinguish Spirit undo, recovery of an interrupted change and booting an older generation.

The form is public. Do not include full logs, identifiers, private paths or credentials.

## Recheck a result

Maintainers link the public issue to a **Reported** row, identify a responsible component and add a separate **Tested** row when they reproduce it. For a failure, record a workaround if known, the candidate revision and the result of repeating the same steps. Never replace the original observation with the retest. Count attempts per task. Voluntary reports cannot establish a success rate for all users.

---

[All guides](README.md) · [Desktop gallery](gallery.md)
