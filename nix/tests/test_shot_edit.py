import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
EDIT_SCRIPT = REPO / 'desktop/bin/oninix-shot-edit'
SHOT_SCRIPT = REPO / 'desktop/hypr/scripts/shot.sh'
SATTY_CONF = REPO / 'desktop/satty/config.toml'

class ShotEditTest(unittest.TestCase):
    def _make_stub(self, directory: Path, name: str, body: str) -> Path:
        path = directory / name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o755)
        return path

    def test_satty_argv_and_auto_copy_stages_multiple_strokes_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            stubs = root / 'bin'
            preview_dir = runtime / 'oninix-shot-preview'
            home.mkdir()
            preview_dir.mkdir(parents=True, mode=0o700)
            stubs.mkdir()

            src = preview_dir / 'shot-abc123.png'
            src.write_bytes(b'RAW_PNG')

            wl_log = root / 'wl-copy.log'
            wl_data = root / 'wl-copy.png'
            shelf_log = root / 'shelf.log'
            argv_log = root / 'satty.argv'

            self._make_stub(
                stubs,
                'satty',
                f'printf "%s\\n" "$@" > "{argv_log}"\n'
                'copy_cmd=""\n'
                'while [ "$#" -gt 0 ]; do\n'
                '  if [ "$1" = "--copy-command" ]; then copy_cmd="$2"; shift 2; continue; fi\n'
                '  shift\n'
                'done\n'
                'printf "STROKE1" | "$copy_cmd"\n'
                'printf "STROKE2" | "$copy_cmd"\n'
                'printf "FINAL_EDITED_PNG" | "$copy_cmd"\n'
                'exit 0\n',
            )
            self._make_stub(stubs, 'wl-copy', f'echo "$*" >> "{wl_log}"\ncat > "{wl_data}"\n')
            self._make_stub(stubs, 'oninix-desktop', f'echo "$*" >> "{shelf_log}"\n')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--', str(src)], env=env, check=True)

            self.assertFalse(src.exists())

            argv = argv_log.read_text().splitlines()
            self.assertIn('--auto-copy', argv)
            self.assertIn('--disable-notifications', argv)
            self.assertEqual(argv[argv.index('--early-exit') + 1], 'save')
            self.assertEqual(argv[argv.index('--actions-on-enter') + 1], 'save-to-clipboard,exit')
            self.assertEqual(argv[argv.index('--actions-on-escape') + 1], 'exit')
            self.assertEqual(argv[argv.index('--resize') + 1], 'smart')

            self.assertEqual(wl_log.read_text().splitlines(), ['--type image/png'])
            self.assertEqual(wl_data.read_bytes(), b'FINAL_EDITED_PNG')
            self.assertEqual(len(shelf_log.read_text().splitlines()), 1)

    def test_flock_waits_for_async_copy_command_on_fast_satty_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            stubs = root / 'bin'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            stubs.mkdir()

            src = runtime / 'external.png'
            src.write_bytes(b'ORIG')
            wl_data = root / 'wl-copy.png'

            self._make_stub(
                stubs,
                'satty',
                'copy_cmd=""\n'
                'while [ "$#" -gt 0 ]; do\n'
                '  if [ "$1" = "--copy-command" ]; then copy_cmd="$2"; shift 2; continue; fi\n'
                '  shift\n'
                'done\n'
                '( (sleep 0.15; printf "ASYNC_FINAL") | "$copy_cmd" ) &\n'
                'exit 0\n',
            )
            self._make_stub(stubs, 'wl-copy', f'cat > "{wl_data}"\n')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--', str(src)], env=env, check=True)

            self.assertTrue(src.exists())
            self.assertEqual(wl_data.read_bytes(), b'ASYNC_FINAL')

    def test_satty_error_falls_back_to_swappy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            stubs = root / 'bin'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            stubs.mkdir()

            src = runtime / 'input.png'
            src.write_bytes(b'ORIG')
            wl_data = root / 'wl-copy.png'

            self._make_stub(stubs, 'satty', 'exit 2')
            self._make_stub(
                stubs,
                'swappy',
                'out=""\n'
                'while [ "$#" -gt 0 ]; do\n'
                '  if [ "$1" = "-o" ]; then out="$2"; shift 2; continue; fi\n'
                '  shift\n'
                'done\n'
                'printf "SWAPPY_FALLBACK" > "$out"\n',
            )
            self._make_stub(stubs, 'wl-copy', f'cat > "{wl_data}"\n')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--', str(src)], env=env, check=True)

            self.assertEqual(wl_data.read_bytes(), b'SWAPPY_FALLBACK')

    def test_satty_updates_saved_file_when_closed_after_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            stubs = root / 'bin'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            stubs.mkdir()

            src = runtime / 'input.png'
            src.write_bytes(b'ORIG')
            saved = home / 'Pictures/Screenshots/shot.png'
            saved.parent.mkdir(parents=True)
            saved.write_bytes(b'ORIG')

            wl_data = root / 'wl-copy.png'
            argv_log = root / 'satty.argv'
            self._make_stub(
                stubs,
                'satty',
                f'printf "%s\\n" "$@" > "{argv_log}"\n'
                'copy_cmd=""\n'
                'while [ "$#" -gt 0 ]; do\n'
                '  if [ "$1" = "--copy-command" ]; then copy_cmd="$2"; shift 2; continue; fi\n'
                '  shift\n'
                'done\n'
                'printf "ANNOTATED" | "$copy_cmd"\n',
            )
            self._make_stub(stubs, 'wl-copy', f'cat > "{wl_data}"\n')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--saved', str(saved), '--', str(src)], env=env, check=True)

            argv = argv_log.read_text().splitlines()
            self.assertEqual(argv[argv.index('--output-filename') + 1], str(saved))
            self.assertEqual(argv[argv.index('--actions-on-enter') + 1], 'save-to-clipboard,exit')
            self.assertEqual(argv[argv.index('--actions-on-escape') + 1], 'exit')
            self.assertEqual(wl_data.read_bytes(), b'ANNOTATED')
            self.assertEqual(saved.read_bytes(), b'ANNOTATED')
            self.assertEqual(stat.S_IMODE(saved.stat().st_mode), 0o644)

    def test_escape_without_edits_does_not_call_wl_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            stubs = root / 'bin'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            stubs.mkdir()

            src = runtime / 'input.png'
            src.write_bytes(b'ORIG')
            wl_log = root / 'wl-copy.log'

            self._make_stub(stubs, 'satty', 'exit 0')
            self._make_stub(stubs, 'wl-copy', f'echo called >> "{wl_log}"\ncat >/dev/null\n')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--', str(src)], env=env, check=True)

            self.assertFalse(wl_log.exists())

    def test_close_with_unchanged_bytes_does_not_duplicate_clipboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            stubs = root / 'bin'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            stubs.mkdir()

            src = runtime / 'input.png'
            src.write_bytes(b'ORIG_EXACT')
            wl_log = root / 'wl-copy.log'

            self._make_stub(
                stubs,
                'satty',
                'copy_cmd=""\n'
                'while [ "$#" -gt 0 ]; do\n'
                '  if [ "$1" = "--copy-command" ]; then copy_cmd="$2"; shift 2; continue; fi\n'
                '  shift\n'
                'done\n'
                'printf "ORIG_EXACT" | "$copy_cmd"\n',
            )
            self._make_stub(stubs, 'wl-copy', f'echo called >> "{wl_log}"\ncat >/dev/null\n')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--', str(src)], env=env, check=True)

            self.assertFalse(wl_log.exists())

    def test_save_only_writes_unique_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            src = runtime / 'input.png'
            src.write_bytes(b'PNGDATA')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime))
            out1 = Path(subprocess.check_output([str(EDIT_SCRIPT), '--save-only', '--', str(src)], env=env, text=True).strip())
            out2 = Path(subprocess.check_output([str(EDIT_SCRIPT), '--save-only', '--', str(src)], env=env, text=True).strip())
            self.assertTrue(out1.is_file())
            self.assertTrue(out2.is_file())
            self.assertNotEqual(out1, out2)
            self.assertEqual(out1.read_bytes(), b'PNGDATA')
            self.assertEqual(out2.read_bytes(), b'PNGDATA')

    def test_shot_sh_copies_immediately_and_calls_preview_ipc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            stubs = root / 'bin'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            stubs.mkdir()

            wl_data = root / 'wl-copy.png'
            ipc_log = root / 'ipc.args'
            monitors_json = '[{"name":"DP-3","x":0,"y":0,"width":2560,"height":1440,"scale":1.0,"focused":true,"activeWorkspace":{"id":1}}]'

            self._make_stub(stubs, 'hyprctl', f'case "$*" in *monitors*) printf \'%s\' \'{monitors_json}\';; *) printf "[]";; esac')
            self._make_stub(stubs, 'slurp', 'printf "10,20 300x200"')
            self._make_stub(stubs, 'grim', 'for a in "$@"; do last="$a"; done; printf "SHOT_BYTES" > "$last"')
            self._make_stub(stubs, 'wl-copy', f'cat > "{wl_data}"')
            self._make_stub(stubs, 'oninix-desktop', 'exit 0')
            self._make_stub(stubs, 'oninix-notify', 'exit 0')
            self._make_stub(stubs, 'oninix-shell', f'printf "%s\\n" "$@" > "{ipc_log}"; exit 0')
            self._make_stub(stubs, 'systemctl', 'exit 1')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run(['sh', str(SHOT_SCRIPT), 'region'], env=env, check=True)

            self.assertEqual(wl_data.read_bytes(), b'SHOT_BYTES')
            args = ipc_log.read_text().splitlines()
            self.assertEqual(args[:4], ['ipc', 'call', 'screenshotPreview', 'show'])
            preview_path = Path(args[4])
            self.assertTrue(preview_path.is_file())
            self.assertEqual(preview_path.parent, runtime / 'oninix-shot-preview')
            self.assertEqual(stat.S_IMODE(preview_path.stat().st_mode), 0o600)
            self.assertEqual(args[5], '')
            self.assertEqual(args[6], 'DP-3')

    def test_satty_config_exists_with_clipboard_exit_actions(self):
        text = SATTY_CONF.read_text()
        self.assertIn('actions-on-enter', text)
        self.assertIn('actions-on-escape', text)
        self.assertIn('save-to-clipboard', text)

    def test_satty_config_prefers_user_then_packaged_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            config_home = home / '.config'
            share = root / 'share with spaces'
            args = root / 'satty.args'
            src = root / 'input.png'
            src.write_bytes(b'ORIG')
            self._make_stub(root, 'satty', f'printf "%s\\n" "$@" > "{args}"')
            env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(config_home),
                       XDG_RUNTIME_DIR=str(root), ONINIX_SHARE=str(share), PATH=f"{root}:{os.environ['PATH']}")

            def edit():
                subprocess.run([EDIT_SCRIPT, '--', src], env=env, check=True)
                self.assertEqual(list(root.glob('oninix-shot-edit.*')), [])
                return args.read_text().splitlines()

            self.assertNotIn('--config', edit())
            paths = [share / 'satty/config.toml', config_home / 'satty/config.toml',
                     root / 'custom config/satty/config.toml']
            for path in paths:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('[general]\n')
                if path == paths[-1]:
                    env['XDG_CONFIG_HOME'] = str(path.parents[1])
                with self.subTest(path=path):
                    argv = edit()
                    self.assertEqual(argv[argv.index('--config') + 1], str(path))

if __name__ == '__main__':
    unittest.main()
