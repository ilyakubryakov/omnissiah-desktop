"""No mounted media or network required."""
import errno
import io
import json
import os
from pathlib import Path
import runpy
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1] / "nix/pkgs/folio-plugins/oninix-files"
run = runpy.run_path(str(PLUGIN / "run"))["run"]


class FolioDevices(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        env = patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"))
        env.start()
        self.addCleanup(env.stop)
        self.config = home / ".config/oninix/folio-devices.json"
        self.config.parent.mkdir(parents=True)
        self.card = home / "Card/DCIM"
        self.dest = home / "Pictures"
        self.mount = home / "Shared Files"
        self.source = "demo@device.example.test:/shared"
        self.folder = {"name": "Shared", "mount": "~/Shared Files", "source": self.source}
        self.camera = {"source": str(self.card), "destination": "~/Pictures"}

    def configure(self, **config):
        self.config.write_text(json.dumps(config))
        self.config.chmod(0o600)

    def test_opt_in_and_revoke(self):
        self.assertEqual(run(["list"]), {"items": [], "actions": []})
        self.assertIn("error", run(["import", "/example.jpg"]))
        self.configure(folders=[self.folder], camera=self.camera)
        result = run(["list"])
        self.assertEqual(result["actions"], ["import-media"])
        self.assertFalse(any(path.exists() for path in (self.mount, self.card, self.dest)))
        item = result["items"][0]
        self.assertEqual(item["open"]["run"], ["./run", "browse", item["id"]])
        self.folder["source"] = "demo@other.example.test:/shared"
        self.configure(folders=[self.folder])
        self.assertIn("error", run(["browse", item["id"]]))
        self.assertEqual(run(["list"])["actions"], [])
        self.config.unlink()
        self.assertEqual(run(["list"]), {"items": [], "actions": []})

    @patch.object(sys, "stderr", new_callable=io.StringIO)
    def test_invalid_config(self, errors):
        for text in ("{", "x" * 32769, '["folder"]', '{"camera":true}'):
            self.config.write_text(text)
            self.assertEqual(run(["list"]), {"items": [], "actions": []})
        self.configure(camera=self.camera)
        self.config.chmod(0o666)
        self.assertEqual(run(["list"])["actions"], [])
        other = self.config.rename(self.config.with_suffix(".other"))
        other.chmod(0o600)
        self.config.symlink_to(other)
        self.assertEqual(run(["list"])["actions"], [])
        self.config.unlink()
        os.mkfifo(self.config)
        self.assertEqual(run(["list"])["actions"], [])
        self.assertIn("folio-devices.json", errors.getvalue())
        self.assertNotIn(str(self.config.parent), errors.getvalue())

    def test_only_exact_existing_mount(self):
        self.configure(folders=[self.folder])
        args = run(["list"])["items"][0]["open"]["run"][1:]
        self.mount.mkdir()
        mount = str(self.mount).replace(" ", r"\040")
        row = f"31 20 0:44 / {mount} ro - fuse.sshfs {self.source} ro\n"
        for info in ("", row * 2, row.replace("sshfs", "other"), row.replace("demo", "wrong"),
                     row.replace(" / ", " /sub "), row.replace("fuse.sshfs", "autofs")):
            with patch.object(Path, "read_text", return_value=info):
                self.assertIn("error", run(args))
        with patch.object(Path, "read_text", side_effect=[row, "mnt_id:\t32\n"]):
            self.assertIn("error", run(args))
        with patch.object(Path, "read_text", side_effect=[row, "mnt_id:\t31\n"]):
            self.assertEqual(run(args), {"path": str(self.mount)})

    def set_camera(self):
        self.configure(camera=self.camera)
        self.card.mkdir(parents=True)
        self.dest.mkdir(mode=0o700)
        photo = self.card / "frame 01.JPG"
        photo.write_bytes(b"fixture")
        return photo

    def test_selected_copies_only_and_no_overwrite(self):
        photo = self.set_camera()
        clip = self.card / "video.MP4"
        clip.write_bytes(b"clip")
        (self.card / "skip.jpg").write_bytes(b"skip")
        result = Path(run(["import", str(photo), str(clip)])["path"])
        self.assertEqual(sorted(p.name for p in result.iterdir()), [photo.name, clip.name])
        self.assertEqual((result / clip.name).read_bytes(), clip.read_bytes())
        self.assertEqual((result / photo.name).stat().st_mode & 0o777, 0o600)
        photo.write_bytes(b"new")
        second = run(["import", str(photo)])
        self.assertNotEqual(second["path"], str(result))
        self.assertEqual((result / photo.name).read_bytes(), b"fixture")

    def test_invalid_selection_before_copy(self):
        photo = self.set_camera()
        outside = self.card.parent / "outside.jpg"
        outside.write_bytes(b"outside")
        (self.card / "link.jpg").symlink_to(outside)
        (self.card / "escape").symlink_to(outside.parent)
        (self.card / "unsafe.txt").write_bytes(b"text")
        os.mkfifo(self.card / "pipe.mp4")
        for item in ("../outside.jpg", "escape/outside.jpg", "link.jpg", "pipe.mp4", "unsafe.txt",
                     str(outside), photo.name):
            self.assertIn("error", run(["import", str(photo), str(self.card / item)]))
        self.assertFalse(list(self.dest.iterdir()))
        self.camera["destination"] = str(self.card / "subfolder")
        self.configure(camera=self.camera)
        self.assertEqual(run(["list"])["actions"], [])

    def test_existing_file_survives_collision(self):
        photo = self.set_camera()
        original_link = os.link

        def collide(src, name, **kwargs):
            fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=kwargs["dst_dir_fd"])
            with os.fdopen(fd, "wb") as existing:
                existing.write(b"keep")
            original_link(src, name, **kwargs)

        with patch.object(os, "link", side_effect=collide):
            self.assertIn("error", run(["import", str(photo)]))
        self.assertEqual(next(self.dest.rglob(photo.name)).read_bytes(), b"keep")

    def test_name_and_count_messages(self):
        photo = self.set_camera()
        dup = self.card / "other" / photo.name
        dup.parent.mkdir()
        dup.write_bytes(b"other")
        self.assertIn("same name", run(["import", str(photo), str(dup)])["error"])
        self.assertIn("256", run(["import"] + [str(photo)] * 257)["error"])
        self.assertFalse(list(self.dest.iterdir()))

    def test_no_hard_links_and_mtime(self):
        photo = self.set_camera()
        os.utime(photo, (1500000000, 1500000000))
        with patch.object(os, "link", side_effect=OSError(errno.EOPNOTSUPP, "no links")):
            result = Path(run(["import", str(photo)])["path"])
        copied = result / photo.name
        self.assertEqual(copied.stat().st_mtime_ns, photo.stat().st_mtime_ns)
        self.assertEqual(copied.read_bytes(), photo.read_bytes())
        self.assertEqual(list(result.iterdir()), [copied])

    def test_no_hard_links_and_collision(self):
        photo = self.set_camera()

        def collide(src, name, **kwargs):
            fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=kwargs["dst_dir_fd"])
            with os.fdopen(fd, "wb") as existing:
                existing.write(b"preserved")
            raise OSError(errno.EPERM, "no links")

        with patch.object(os, "link", side_effect=collide):
            result = run(["import", str(photo)])
        self.assertIn("already in use", result["error"])
        self.assertEqual(next(self.dest.rglob(photo.name)).read_bytes(), b"preserved")

    def test_partial_batch_synced_and_recoverable(self):
        photo = self.set_camera()
        clip = self.card / "clip.mp4"
        clip.write_bytes(b"video")
        synced = []
        link, sync = os.link, os.fsync

        def fail_second(src, name, **kwargs):
            if name == clip.name:
                raise OSError(errno.ENOSPC, "disk full")
            link(src, name, **kwargs)

        def record_sync(fd):
            info = os.fstat(fd)
            if stat.S_ISDIR(info.st_mode):
                synced.append(info.st_ino)
            sync(fd)

        with patch.object(os, "link", side_effect=fail_second), patch.object(os, "fsync", side_effect=record_sync):
            result = run(["import", str(photo), str(clip)])
        folder, = self.dest.iterdir()
        self.assertIn("1 of 2", result["error"])
        self.assertIn(folder.name, result["error"])
        self.assertEqual(synced, [folder.stat().st_ino, self.dest.stat().st_ino])
        self.assertEqual(list(folder.iterdir()), [folder / photo.name])
        self.assertEqual((folder / photo.name).read_bytes(), b"fixture")
        self.assertEqual(clip.read_bytes(), b"video")
        retry = run(["import", str(clip)])
        self.assertNotEqual(retry["path"], str(folder))
        self.assertEqual((folder / photo.name).read_bytes(), b"fixture")

    def test_directory_sync_error_keeps_completed_copy(self):
        photo = self.set_camera()
        with patch.object(os, "fsync", side_effect=[None, None, OSError(errno.EIO, "sync")]):
            result = run(["import", str(photo)])
        self.assertIn("sync failed", result["error"])
        folder, = self.dest.iterdir()
        self.assertIn(folder.name, result["error"])
        self.assertEqual((folder / photo.name).read_bytes(), photo.read_bytes())

    def test_symlink_destination(self):
        photo = self.set_camera()
        self.dest.rmdir()
        self.dest.symlink_to(self.card)
        self.assertIn("error", run(["import", str(photo)]))
        self.assertEqual(list(self.card.iterdir()), [photo])

    def test_changed_media_never_published(self):
        photo = self.set_camera()
        with patch.dict(run.__globals__, snapshot=lambda f, seq=iter([(7, 1, 1), (7, 1, 2)]): next(seq)):
            self.assertIn("error", run(["import", str(photo)]))
        self.assertFalse(any(p.is_file() for p in self.dest.rglob("*")))
        self.assertEqual(photo.read_bytes(), b"fixture")

    def test_manifest(self):
        manifest = json.loads((PLUGIN / "manifest.json").read_text())
        self.assertEqual(manifest["poll"]["command"], ["./run", "list"])
        self.assertEqual(manifest["actions"][0]["command"], ["./run", "import"])
        self.assertEqual(manifest["actions"][0]["id"], "import-media")


if __name__ == "__main__":
    unittest.main()
