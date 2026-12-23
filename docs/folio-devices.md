# Paired folders and camera import in Folio

Choose either feature on each computer. Create `~/.config/oninix/folio-devices.json` in your own account, or use `$XDG_CONFIG_HOME/oninix/folio-devices.json` if set. Use a regular file owned by you and set permissions to 0600. The plugin rejects symlinks, including Home Manager links to the Nix store, as well as hard-linked files. Replace the sample values with your own paths and omit any feature you do not use.

```json
{
  "folders": [
    {
      "name": "Shared files",
      "mount": "~/Shared Files",
      "source": "demo@device.example.test:/shared"
    }
  ],
  "camera": {
    "source": "/run/media/demo/CARD/DCIM",
    "destination": "~/Pictures/Imports"
  }
}
```

Use absolute paths or `~/`, with no symlinks or trailing slash. Press F5 in Folio to refresh. Missing or invalid settings hide both features. Invalid settings produce a diagnostic on Folio’s standard error. The refresh reads only the settings file.

## Paired folders

Set up SSHFS separately with a verified host key and a dedicated account limited to the intended folder. Prefer a read-only mount. Keep the [trusted device](trusted-devices.md) command key separate. Never put credentials in this file.

Mount the folder yourself before opening its **Paired Folders** row. The plugin checks the exact mount point, filesystem type (`fuse.sshfs`) and source shown in the Linux mount table. This check can catch an accidental mismatch. Authentication and access control belong to SSH and the mount owner. A shortcut cannot protect against a malicious mount or a change after Folio receives the path.

To remove the shortcut, delete its entry and refresh. Unmount separately and revoke SSH access on the peer when ending the pairing. Existing open folders and sessions are independent of this setting.

## Camera media

Use an already accessible card or local folder. Create a separate destination you own, writable only by you, on a filesystem that supports directory sync and either hard links or atomic rename without replacement. Select 1 to 256 photos or videos under the source in Folio, then right-click and choose **Import Camera Media**. Folio can show the action elsewhere for images or videos, but the importer rejects files outside the source.

Supported extensions are JPG, JPEG, HEIC, PNG, DNG, MOV, MP4 and M4V. Select regular files with distinct names. Import duplicate names in separate batches. Copies keep the source modification time to the precision supported by the destination. Folio opens a new batch folder after copying. Originals stay in place.

If a copy or disk sync fails, the error identifies the batch folder and reports the number of copies. Keep the originals and verify completed files in that folder before retrying. If Folio closes during import, check the most recent `Import-…` folder for finished copies and hidden partial files. Each retry creates a new batch.

Remove the camera entry to disable import. No camera discovery, capture or automatic mounting runs in the plugin.
