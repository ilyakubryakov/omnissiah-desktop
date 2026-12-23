# Trusted devices

These two experimental switches apply to a full OniNix system. The desktop layer does not own SSH, host keys or Polkit. Both switches default to off. Use disposable installations to check your setup before relying on it. A device with input access can operate applications as your user. Enroll only devices you control.

## Pair on each device

1. Configure working Tailscale and OpenSSH separately. Use the regular OpenSSH server on TCP 22 over `tailscale0` with Tailscale IPv4. Restrict its reachability to your paired nodes. Keep Tailscale SSH interception off. This module does not open a port, change a firewall or join a network.
2. On each device, obtain its NixOS hostname, desktop login and the values of `Self.ID` and `Self.DNSName` from `tailscale status --json`. Remove the trailing dot. Verify the Ed25519 host public key from `/etc/ssh/ssh_host_ed25519_key.pub` on that device.
3. Use a distinct, dedicated Ed25519 client key on every device at `~/.ssh/oninix-devices`. The client runs non-interactively with the SSH agent disabled. Protect the file with mode 0600. Never reuse a normal shell key or authorize this key for a shell. Exchange only the public key in `~/.ssh/oninix-devices.pub`. Verify identities and keys directly on both devices.
4. Add the same device list to each machine's own NixOS settings. Replace all placeholder fields with verified values. Use the first two fields of each public key, without comments. Add a third record in exactly the same way. All listed peers have the permissions you enable on that device. The device names must match the corresponding NixOS hostnames.

```nix
{
  oninix.trustedDevices = {
    devices = {
      desk = {
        user = "demo";
        nodeId = "<desk node ID>";
        dns = "desk.example.test";
        hostKey = "ssh-ed25519 <desk host public key>";
        clientKey = "ssh-ed25519 <desk dedicated public key>";
      };
      mobile = {
        user = "demo";
        nodeId = "<mobile node ID>";
        dns = "mobile.example.test";
        hostKey = "ssh-ed25519 <mobile host public key>";
        clientKey = "ssh-ed25519 <mobile dedicated public key>";
      };
    };
    desktop = true;
    approvals = false;
  };
}
```

5. Check the configuration locally, activate it and sign in again. The module sets a forced command for each enrolled key. It checks the peer's Tailscale identity and address in addition to the pinned SSH keys. A reinstall or changed identity requires a fresh pairing.

To revoke access, press **Super+Ctrl+Esc** on the target to stop an active share immediately. Remove the peer from every remaining device and activate the change locally. If only one device remains, disable both switches. Changes to the active enrollment invalidate existing sessions. Revoke lost devices in your network as well. Rolling back a system can restore an older list of authorized keys.

## Remote desktop

Enable `desktop` on both devices. In **Control Station > Devices > Trusted devices**, choose a device, select a display by name and resolution, and press **Connect**. The keyboard shortcut is **Super+Alt+R**. The same action is available as `oninix-devices`. No screenshot is fetched during selection.

This controls an existing unlocked session. People near the target can see and interact with it. Unlock locally first. Hardware authentication must stay at the target. Stop sharing before handling passwords or authorizing requests. A missing capture protocol, blocked GPU encoder or missing stop indicator can prevent sharing. If H.264 fails, disconnect and choose Compatibility explicitly.

Sharing lasts up to five minutes. Stop from the target's countdown button, **Super+Ctrl+Esc** or `oninix-devices stop`. Closing the viewer, locking either screen, losing the connection or removing a target monitor also ends the session. Clipboard transfer is disabled. Other paired sessions and activation review are blocked during control.

## Review a single build

Enable `approvals` on both devices independently of desktop control. Both systems need the standard NixOS Polkit pkexec wrapper already enabled (`security.polkit.enablePkexecWrapper`). The feature never enables that wrapper itself and adds no password exemption. Build the target configuration on the target. Verify the resulting store path and inspect the change.

From the target, run `oninix-devices activate mobile boot "$(readlink -f result)"` to review on the paired device named `mobile`. Use `switch` for immediate activation. Only a prebuilt system matching the target hostname is accepted. Review the hostname, account, operation and full immutable path. Cancel if anything differs.

**Open Polkit terminal** opens a separate SSH connection back to the target. Only complete a request you initiated. Authenticate manually in that terminal. No credentials go through the review dialog or requesting process. Canceling, locking or ignoring a review never launches an automatic retry. A disconnection during activation can leave its result unknown. Check the target's current and boot generations before any new request.
