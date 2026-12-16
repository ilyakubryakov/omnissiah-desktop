import os
from pathlib import Path
import stat
import subprocess
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[2]
EDIT_SCRIPT = REPO / 'desktop/bin/oninix-shot-edit'
SHOT_SCRIPT = REPO / 'desktop/hypr/scripts/shot.sh'
SATTY_CONF = REPO / 'desktop/satty/config.toml'
PNG_MAGIC = b'\x89PNG\r\n\x1a\n'


def png(payload: bytes) -> bytes:
    return PNG_MAGIC + payload


def sh_png(payload: str) -> str:
    return "printf '\\211PNG\\r\\n\\032\\n" + payload + "'"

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
                + sh_png('STROKE1') + ' | sh -c "$copy_cmd"\n'
                + sh_png('STROKE2') + ' | sh -c "$copy_cmd"\n'
                + sh_png('FINAL_EDITED_PNG') + ' | sh -c "$copy_cmd"\n'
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
            self.assertEqual(wl_data.read_bytes(), png(b'FINAL_EDITED_PNG'))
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
                + '( (sleep 0.15; ' + sh_png('ASYNC_FINAL') + ') | sh -c "$copy_cmd" ) &\n'
                'exit 0\n',
            )
            self._make_stub(stubs, 'wl-copy', f'cat > "{wl_data}"\n')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--', str(src)], env=env, check=True)

            self.assertTrue(src.exists())
            self.assertEqual(wl_data.read_bytes(), png(b'ASYNC_FINAL'))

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
                + sh_png('SWAPPY_FALLBACK') + ' > "$out"\n',
            )
            self._make_stub(stubs, 'wl-copy', f'cat > "{wl_data}"\n')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--', str(src)], env=env, check=True)

            self.assertEqual(wl_data.read_bytes(), png(b'SWAPPY_FALLBACK'))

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
                + sh_png('ANNOTATED') + ' | sh -c "$copy_cmd"\n',
            )
            self._make_stub(stubs, 'wl-copy', f'cat > "{wl_data}"\n')

            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--saved', str(saved), '--', str(src)], env=env, check=True)

            argv = argv_log.read_text().splitlines()
            output = argv[argv.index('--output-filename') + 1]
            self.assertNotEqual(output, str(saved))
            self.assertTrue(output.endswith('/saved.png'))
            self.assertNotIn('%', output)
            self.assertEqual(argv[argv.index('--actions-on-enter') + 1], 'save-to-clipboard,exit')
            self.assertEqual(argv[argv.index('--actions-on-escape') + 1], 'exit')
            self.assertEqual(wl_data.read_bytes(), png(b'ANNOTATED'))
            self.assertEqual(saved.read_bytes(), png(b'ANNOTATED'))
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
            src.write_bytes(png(b'ORIG_EXACT'))
            wl_log = root / 'wl-copy.log'

            self._make_stub(
                stubs,
                'satty',
                'copy_cmd=""\n'
                'while [ "$#" -gt 0 ]; do\n'
                '  if [ "$1" = "--copy-command" ]; then copy_cmd="$2"; shift 2; continue; fi\n'
                '  shift\n'
                'done\n'
                + sh_png('ORIG_EXACT') + ' | sh -c "$copy_cmd"\n',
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
            self._make_stub(stubs, 'oninix-shell', f'printf "%s\\n" "$@" > "{ipc_log}"; echo ok')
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

    def _satty_stub(self, stubs: Path, body: str) -> None:
        self._make_stub(
            stubs,
            'satty',
            'copy_cmd=""\n'
            'out=""\n'
            'while [ "$#" -gt 0 ]; do\n'
            '  case "$1" in\n'
            '    --copy-command) copy_cmd="$2"; shift 2; continue ;;\n'
            '    --output-filename) out="$2"; shift 2; continue ;;\n'
            '  esac\n'
            '  shift\n'
            'done\n' + body,
        )

    def test_text_copy_does_not_corrupt_saved_or_staged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            stubs = root / 'bin'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            stubs.mkdir()
            src = runtime / 'input.png'
            src.write_bytes(png(b'ORIG'))
            saved = home / 'Pictures/Screenshots/shot.png'
            saved.parent.mkdir(parents=True)
            saved.write_bytes(png(b'ORIG'))
            wl_log = root / 'wl-copy.log'
            self._make_stub(stubs, 'wl-copy', f'printf "%s|" "$*" >> "{wl_log}"\ncat >> "{wl_log}"\necho >> "{wl_log}"\n')
            self._satty_stub(stubs,
                             sh_png('EDITED') + ' | sh -c "$copy_cmd"\n'
                             'printf "/home/user/Pictures/shot.png" | sh -c "$copy_cmd"\n')
            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--saved', str(saved), '--', str(src)], env=env, check=True)

            self.assertEqual(saved.read_bytes(), png(b'EDITED'))
            lines = wl_log.read_text().splitlines()
            self.assertEqual(lines, ['|/home/user/Pictures/shot.png'])

    def test_text_only_copy_keeps_saved_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            stubs = root / 'bin'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            stubs.mkdir()
            src = runtime / 'input.png'
            src.write_bytes(png(b'ORIG'))
            saved = home / 'Pictures/Screenshots/shot.png'
            saved.parent.mkdir(parents=True)
            saved.write_bytes(png(b'ORIG'))
            shelf_log = root / 'shelf.log'
            self._make_stub(stubs, 'wl-copy', 'cat >/dev/null\n')
            self._make_stub(stubs, 'oninix-desktop', f'echo "$*" >> "{shelf_log}"\n')
            self._satty_stub(stubs, 'printf "not a png" | sh -c "$copy_cmd"\n')
            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--saved', str(saved), '--', str(src)], env=env, check=True)

            self.assertEqual(saved.read_bytes(), png(b'ORIG'))
            self.assertFalse(shelf_log.exists())

    def test_two_saves_in_same_second_get_distinct_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run'
            stubs = root / 'bin'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            stubs.mkdir()
            src = runtime / 'input.png'
            src.write_bytes(png(b'ORIG'))
            self._make_stub(stubs, 'date', 'printf "2026-01-02 03.04.05\\n"')
            self._make_stub(stubs, 'wl-copy', 'cat >/dev/null\n')
            counter = root / 'counter'
            self._satty_stub(stubs,
                             f'n=$(cat "{counter}" 2>/dev/null || echo 0); n=$((n + 1)); echo "$n" > "{counter}"\n'
                             'case "$out" in *%*) exit 3 ;; esac\n'
                             + sh_png('SAVED') + ' > "$out"\n'
                             'printf "%s" "$n" >> "$out"\n')
            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            for _ in range(2):
                subprocess.run([str(EDIT_SCRIPT), '--', str(src)], env=env, check=True)

            shots = home / 'Pictures/Screenshots'
            first = shots / 'Screenshot 2026-01-02 03.04.05.png'
            second = shots / 'Screenshot 2026-01-02 03.04.05 (2).png'
            self.assertEqual(first.read_bytes(), png(b'SAVED1'))
            self.assertEqual(second.read_bytes(), png(b'SAVED2'))
            self.assertEqual(sorted(p.name for p in shots.iterdir()), sorted([first.name, second.name]))
            self.assertEqual(list(runtime.glob('oninix-shot-edit.*')), [])

    def test_copy_command_works_with_spaces_in_runtime_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            runtime = root / 'run time dir'
            stubs = root / 'bin'
            home.mkdir()
            runtime.mkdir(mode=0o700)
            stubs.mkdir()
            src = runtime / 'input.png'
            src.write_bytes(png(b'ORIG'))
            wl_data = root / 'wl-copy.png'
            self._make_stub(stubs, 'wl-copy', f'cat > "{wl_data}"\n')
            self._satty_stub(stubs, sh_png('SPACED') + ' | sh -c "$copy_cmd"\n')
            env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                       PATH=f"{stubs}:{os.environ['PATH']}")
            subprocess.run([str(EDIT_SCRIPT), '--', str(src)], env=env, check=True)

            self.assertEqual(wl_data.read_bytes(), png(b'SPACED'))
            self.assertEqual(list(runtime.glob('oninix-shot-edit.*')), [])

    def _run_shot_region(self, root: Path, monitors_json: str, geometry: str, shell_reply: str):
        home = root / 'home'
        runtime = root / 'run'
        stubs = root / 'bin'
        home.mkdir()
        runtime.mkdir(mode=0o700)
        stubs.mkdir()
        ipc_log = root / 'ipc.args'
        notify_log = root / 'notify.args'
        self._make_stub(stubs, 'hyprctl', f'case "$*" in *monitors*) printf \'%s\' \'{monitors_json}\';; *) printf "[]";; esac')
        self._make_stub(stubs, 'slurp', f'printf "{geometry}"')
        self._make_stub(stubs, 'grim', 'for a in "$@"; do last="$a"; done; printf "SHOT_BYTES" > "$last"')
        self._make_stub(stubs, 'wl-copy', 'cat >/dev/null')
        self._make_stub(stubs, 'oninix-desktop', 'exit 0')
        self._make_stub(stubs, 'oninix-notify', f'printf "%s\\n" "$@" > "{notify_log}.tmp"; mv "{notify_log}.tmp" "{notify_log}"')
        self._make_stub(stubs, 'oninix-shell', f'printf "%s\\n" "$@" > "{ipc_log}"; echo {shell_reply}')
        self._make_stub(stubs, 'systemctl', 'exit 1')
        env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime),
                   PATH=f"{stubs}:{os.environ['PATH']}")
        subprocess.run(['sh', str(SHOT_SCRIPT), 'region'], env=env, check=True)
        return ipc_log.read_text().splitlines(), notify_log

    def test_shot_sh_falls_back_to_notification_when_preview_rejects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            monitors = '[{"name":"DP-3","x":0,"y":0,"width":2560,"height":1440,"scale":1.0,"transform":0,"focused":true,"activeWorkspace":{"id":1}}]'
            _, notify_log = self._run_shot_region(root, monitors, '10,20 300x200', 'err')
            for _ in range(100):
                if notify_log.exists():
                    break
                time.sleep(0.05)
            self.assertIn('Screenshot copied', notify_log.read_text().splitlines())

    def test_shot_sh_accounts_for_rotated_monitor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            monitors = ('[{"name":"DP-1","x":0,"y":0,"width":2560,"height":1440,"scale":1.0,"transform":0,"focused":true,"activeWorkspace":{"id":1}},'
                        '{"name":"DP-2","x":2560,"y":0,"width":2560,"height":1440,"scale":1.0,"transform":1,"focused":false,"activeWorkspace":{"id":2}}]')
            args, _ = self._run_shot_region(root, monitors, '2700,2000 100x100', 'ok')
            self.assertEqual(args[6], 'DP-2')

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
