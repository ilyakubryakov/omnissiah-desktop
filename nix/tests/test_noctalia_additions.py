import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'desktop/lib'))

from oninix_desktop import modes as desktop_modes
from oninix_desktop import network as desktop_network
from oninix_desktop import settings as desktop_settings
import oninix_store

def load_script(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

picker = load_script('oninix_color_picker', ROOT / 'desktop/bin/oninix-color-picker')
backdrop = load_script('oninix_shot_backdrop', ROOT / 'desktop/bin/oninix-shot-backdrop')

def _rel_lum(hex_color):
    s = hex_color.removeprefix('#')
    rgb = [int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

def _contrast(a, b):
    la, lb = _rel_lum(a), _rel_lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)

class NoctaliaAdditionsTest(unittest.TestCase):
    def test_idle_inhibitors_filters_delay_sleep_includes_block_weak_and_shortens_what(self):
        systemd_rows = [
            {'who': 'NetworkManager', 'what': 'sleep', 'why': 'Delay hook', 'mode': 'delay'},
            {'who': 'Google Chrome', 'what': 'shutdown', 'why': 'Browser state', 'mode': 'delay'},
            {'who': 'OniNix', 'what': 'handle-power-key:handle-lid-switch:idle', 'why': 'Keep-awake', 'mode': 'block'},
            {'who': 'Game mode', 'what': 'sleep:idle', 'why': 'Playing', 'mode': 'block'},
            {'who': 'WeakLock', 'what': 'sleep', 'why': 'Transfer', 'mode': 'block-weak'},
        ]
        hypr_clients = [
            {'class': 'mpv', 'title': 'Movie.mkv', 'workspace': {'id': 1}, 'inhibitingIdle': True},
            {'class': 'hidden', 'workspace': {'id': 2}, 'inhibitingIdle': True},
            {'class': 'max', 'workspace': {'id': 1}, 'fullscreen': 1},
            {'class': 'game', 'workspace': {'id': 1}, 'fullscreen': 2},
            {'class': 'kitty', 'title': 'shell', 'inhibitingIdle': False},
        ]

        def fake_run(argv, **_kw):
            if argv[0] == 'systemd-inhibit':
                return json.dumps(systemd_rows).encode()
            if 'monitors' in argv:
                return b'[{"activeWorkspace":{"id":1}}]'
            return json.dumps(hypr_clients).encode()

        with patch.object(desktop_settings, 'run', side_effect=fake_run):
            items = desktop_settings.idle_inhibitors()
        by_who = {i['who']: i for i in items}
        self.assertEqual(set(by_who), {'Game mode', 'game', 'mpv', 'OniNix', 'WeakLock'})
        self.assertEqual(by_who['OniNix']['what'], 'idle')
        self.assertEqual(by_who['Game mode']['what'], 'sleep:idle')
        self.assertEqual(by_who['WeakLock']['mode'], 'block-weak')

    def test_wifi_priority_prefers_active_profile_and_validates(self):
        def fake_run(argv, **_kw):
            if argv[:4] == ['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE']:
                return b'wlan0:wifi:connected\n'
            if argv[:4] == ['nmcli', '-t', '-f', 'WIFI']:
                return b'enabled\n'
            if argv[:5] == ['nmcli', '-t', '-f', 'UUID,TYPE,DEVICE', 'connection']:
                return b'2222-uuid:802-11-wireless:wlan0\n'
            if argv[:4] == ['nmcli', '-t', '-f', 'UUID,TYPE,AUTOCONNECT-PRIORITY']:
                return b'1111-uuid:802-11-wireless:10\n2222-uuid:802-11-wireless:50\n'
            if argv[:4] == ['nmcli', '-g', '802-11-wireless.ssid', 'connection']:
                return b'Demo\\:Wi-Fi\n'
            if argv[:4] == ['nmcli', '-t', '-f', 'IN-USE,SSID,SIGNAL,SECURITY']:
                return b'*:Demo\\:Wi-Fi:82:WPA2\n :Guest:40:--\n'
            if argv[:4] == ['nmcli', '-t', '-f', 'UUID,TYPE']:
                return b'1111-uuid:802-11-wireless\n2222-uuid:802-11-wireless\n'
            return b''

        with patch.object(desktop_network, 'run', side_effect=fake_run) as run_mock:
            data = desktop_network.wifi()
            self.assertEqual(data['networks'][0]['ssid'], 'Demo:Wi-Fi')
            self.assertEqual(data['networks'][0]['known'], '2222-uuid')
            self.assertEqual(data['networks'][0]['priority'], 50)
            self.assertIsNone(data['networks'][1]['priority'])
            desktop_network.wifi_priority('2222-uuid', 80)
            self.assertEqual(
                run_mock.call_args.args[0],
                ['nmcli', 'connection', 'modify', 'uuid', '2222-uuid', 'connection.autoconnect-priority', '80'],
            )
            with self.assertRaises(ValueError):
                desktop_network.wifi_priority('2222-uuid', 1000)
            with self.assertRaises(ValueError):
                desktop_network.wifi_priority('2222-uuid', True)
            with self.assertRaises(ValueError):
                desktop_network.wifi_priority('missing-uuid', 10)

    def test_notification_store_caps_oversized_fields_and_drops_oversized_action_keys(self):
        with tempfile.TemporaryDirectory() as d:
            store = oninix_store.Store(Path(d) / 'desktop.sqlite3')
            try:
                epoch = store.begin_epoch('test-owner')
                actions = {'ok_key': 'L' * 200, 'x' * 80: 'drop-me'}
                for i in range(25):
                    actions[f'k{i}'] = f'v{i}'
                row = store.arrive(epoch, 1, {
                    'app_name': 'A' * 500,
                    'summary': 'S' * 1000,
                    'body': 'B' * 50000,
                    'category': 'C' * 500,
                    'desktop_entry': 'D' * 500,
                    'app_icon': 'I' * 500,
                    'actions': actions,
                }, 'normal')
                self.assertEqual(len(row['app_name']), 256)
                self.assertEqual(len(row['summary']), 512)
                self.assertEqual(len(row['body']), 16384)
                self.assertEqual(len(row['actions']), 16)
                self.assertNotIn('x' * 80, row['actions'])
                self.assertEqual(len(row['actions']['ok_key']), 128)
                self.assertTrue(store.action(epoch, 1, 'z' * 200))
                ev = store.db.execute("SELECT attrs FROM notification_event WHERE kind = 'action'").fetchone()
                self.assertEqual(json.loads(ev['attrs']), {'key': '<oversized>', 'oversized': True})
            finally:
                store.close()

    def test_color_picker_helpers_sample_file_and_safe_cleanup(self):
        from PIL import Image
        self.assertEqual(picker.format_rgb(18, 255, 0), '#12FF00 18 255 0')
        self.assertEqual(picker.parse_sample_line('DP-3 120 45\n'), ('DP-3', 120, 45))
        self.assertIsNone(picker.parse_sample_line('../bad 1 2'))
        self.assertIsNone(picker.parse_sample_line('DP-3 notint 2'))
        with tempfile.TemporaryDirectory() as rt:
            with patch.dict(os.environ, {'XDG_RUNTIME_DIR': rt}):
                good = Path(rt) / 'oninix-color-picker-abc123'
                other = Path(rt) / 'other-dir'
                good.mkdir()
                other.mkdir()
                Image.new('RGB', (4, 4), (0x12, 0x34, 0x56)).save(good / 'DP-3.png')
                self.assertEqual(picker.sample_pixel_file(good, 'DP-3', 2, 2), '#123456')
                self.assertEqual(picker.sample_pixel_file(other, 'DP-3', 0, 0), '')
                self.assertTrue(picker.safe_cleanup_dir(good))
                self.assertFalse(good.exists())
                self.assertFalse(picker.safe_cleanup_dir(other))
                self.assertTrue(other.exists())

    def test_color_picker_rejects_symlinked_and_foreign_capture_dirs(self):
        import time
        with tempfile.TemporaryDirectory() as rt, tempfile.TemporaryDirectory() as outside:
            with patch.dict(os.environ, {'XDG_RUNTIME_DIR': rt}):
                victim = Path(outside) / 'keep'
                victim.mkdir()
                (victim / 'file').write_text('x')
                link = Path(rt) / 'oninix-color-picker-link'
                link.symlink_to(victim, target_is_directory=True)
                self.assertFalse(picker.is_valid_capture_dir(link))
                self.assertFalse(picker.safe_cleanup_dir(link))
                old = time.time() - picker.STALE_SECONDS - 60
                os.utime(link, (old, old), follow_symlinks=False)
                os.utime(victim, (old, old))
                picker.purge_stale_dirs()
                self.assertTrue((victim / 'file').exists())

                own = Path(rt) / 'oninix-color-picker-own'
                own.mkdir()
                self.assertTrue(picker.is_valid_capture_dir(own))
                with patch.object(picker.os, 'getuid', return_value=os.getuid() + 1):
                    self.assertFalse(picker.is_valid_capture_dir(own))
                    self.assertFalse(picker.safe_cleanup_dir(own))
                    os.utime(own, (old, old))
                    picker.purge_stale_dirs()
                self.assertTrue(own.exists())
                picker.purge_stale_dirs()
                self.assertFalse(own.exists())

    def test_color_picker_symlink_before_dotdot_uses_one_validated_path(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as rt, tempfile.TemporaryDirectory() as outside:
            with patch.dict(os.environ, {'XDG_RUNTIME_DIR': rt}):
                (Path(outside) / 'sub').mkdir()
                victim = Path(outside) / 'oninix-color-picker-x'
                victim.mkdir()
                (victim / 'file').write_text('keep')
                decoy = Path(rt) / 'oninix-color-picker-x'
                decoy.mkdir()
                hop = Path(rt) / 'hop'
                hop.symlink_to(Path(outside) / 'sub', target_is_directory=True)
                target = f'{hop}/../oninix-color-picker-x'
                self.assertFalse(picker.is_valid_capture_dir(target))
                self.assertFalse(picker.safe_cleanup_dir(target))
                self.assertTrue((victim / 'file').exists())
                self.assertTrue(decoy.exists())

                (Path(rt) / 'inner').mkdir()
                inner_hop = Path(rt) / 'inner-hop'
                inner_hop.symlink_to(Path(rt) / 'inner', target_is_directory=True)
                inside = f'{inner_hop}/../oninix-color-picker-x'
                self.assertEqual(picker.validated_capture_dir(inside), Path(os.path.realpath(rt)) / 'oninix-color-picker-x')
                Image.new('RGB', (2, 2), (1, 2, 3)).save(decoy / 'DP-1.png')
                self.assertEqual(picker.sample_pixel_file(inside, 'DP-1', 0, 0), '#010203')
                self.assertTrue(picker.safe_cleanup_dir(inside))
                self.assertFalse(decoy.exists())
                self.assertTrue((victim / 'file').exists())
                self.assertFalse(picker.is_valid_capture_dir(f'{rt}/oninix-color-picker-x/..'))

    def test_color_picker_runtime_dir_fallback(self):
        env = {k: v for k, v in os.environ.items() if k != 'XDG_RUNTIME_DIR'}
        with patch.dict(os.environ, env, clear=True):
            user_run = Path(f'/run/user/{os.getuid()}')
            try:
                info = user_run.lstat()
                usable = info.st_uid == os.getuid() and user_run.is_dir() and not user_run.is_symlink()
            except OSError:
                usable = False
            self.assertEqual(picker.runtime_dir(), user_run if usable else Path(tempfile.gettempdir()))
            with patch.object(picker.os, 'getuid', return_value=987654):
                self.assertEqual(picker.runtime_dir(), Path(tempfile.gettempdir()))
        with patch.dict(os.environ, {'XDG_RUNTIME_DIR': '/custom/run'}):
            self.assertEqual(picker.runtime_dir(), Path('/custom/run'))

    def test_screenshot_backdrop_preserves_private_permissions(self):
        from PIL import Image
        lotus = ROOT / 'desktop/themes/kanagawa-lotus/out/quickshell-colors.json'
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / 'shot.png'
            Image.new('RGB', (40, 30), (30, 80, 140)).save(src)
            for mode, expected in ((0o600, 0o600), (0o640, 0o600), (0o644, 0o644), (0o664, 0o664), (0o755, 0o644)):
                with self.subTest(mode=oct(mode)):
                    src.chmod(mode)
                    dst = Path(d) / f'framed-{mode:o}.png'
                    backdrop.frame_screenshot(src, dst, palette_path=lotus)
                    self.assertEqual(dst.stat().st_mode & 0o777, expected)
            src.chmod(0o600)
            backdrop.frame_screenshot(src, src, palette_path=lotus)
            self.assertEqual(src.stat().st_mode & 0o777, 0o600)

    def test_screenshot_backdrop_parses_generated_palette_and_creates_framed_png(self):
        from PIL import Image
        lotus = ROOT / 'desktop/themes/kanagawa-lotus/out/quickshell-colors.json'
        bg, surface, accent, border = backdrop.load_palette(lotus)
        self.assertEqual(bg, (246, 245, 241))
        self.assertNotEqual(bg, (36, 36, 36))
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / 'shot.png'
            dst = Path(d) / 'framed.png'
            Image.new('RGB', (200, 120), (30, 80, 140)).save(src)
            backdrop.frame_screenshot(src, dst, palette_path=lotus)
            self.assertEqual(dst.stat().st_mode & 0o777, 0o644)
            with Image.open(dst) as out:
                self.assertGreater(out.width, 200)
                self.assertGreater(out.height, 120)
                self.assertGreater(out.getpixel((0, 0))[0], 180)

    def test_nightlight_override_in_settings_and_game_mode_restore(self):
        with tempfile.TemporaryDirectory() as d:
            theme_dir = Path(d) / 'theme'
            theme_dir.mkdir()
            (theme_dir / 'nightlight-override').write_text('3200\n')
            with patch.object(desktop_settings, 'STATE_HOME', Path(d)):
                nl = desktop_settings.nightlight_settings()
            self.assertEqual(nl['override'], 3200)
            calls = []
            with patch.object(desktop_modes, 'run', side_effect=lambda argv, **_kw: calls.append(argv) or b''):
                desktop_modes.apply_nightlight(False, None, False)
                desktop_modes.apply_nightlight(True, 3200, False)
                desktop_modes.apply_nightlight(True, 3200, True)
            self.assertEqual(calls[0][-2:], ['--nightlight', 'off'])
            self.assertEqual(calls[1][-2:], ['--nightlight', 'off'])
            self.assertEqual(calls[2][-2:], ['--nightlight-override', '3200'])
            self.assertEqual(calls[3][-2:], ['--nightlight', 'on'])
            self.assertEqual(calls[4][-2:], ['--nightlight-override', '3200'])

    def _install_luciole(self, config_home: Path, current: Path):
        script = (ROOT / 'desktop/bin/oninix-theme').read_text()
        functions = ''.join(re.search(rf'^{name}\(\) [({{].*?^[)}}]$', script, re.M | re.S)[0] + '\n'
                            for name in ('luciole_user_owned', 'install_luciole'))
        subprocess.run(['bash', '-c', functions + 'install_luciole'], check=True,
                       env=dict(os.environ, XDG_CONFIG_HOME=str(config_home), CURRENT_LINK=str(current)))

    def test_luciole_install_preserves_user_palette_and_updates_managed_one(self):
        self.assertEqual((ROOT / 'desktop/themes/templates/luciole.tpl').read_text().splitlines()[0], '# theme: oninix')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            current = root / 'current'
            current.mkdir()
            rendered = '# GENERATED by `theme` from themes/x/colors.toml - do not edit.\n# theme: oninix\n[colors]\nprimary = "#112233"\n'
            (current / 'luciole-colors.toml').write_text(rendered)
            target = root / 'config/luciole/colors.toml'

            self._install_luciole(root / 'config', current)
            self.assertEqual(target.read_text(), rendered)

            target.write_text('# theme: oninix\n[colors]\nprimary = "#000000"\n')
            self._install_luciole(root / 'config', current)
            self.assertEqual(target.read_text(), rendered)

            target.write_text('# GENERATED by `theme` from themes/old/colors.toml - do not edit.\n[colors]\n')
            self._install_luciole(root / 'config', current)
            self.assertEqual(target.read_text(), rendered)

            target.write_text('')
            self._install_luciole(root / 'config', current)
            self.assertEqual(target.read_text(), rendered)

            own = '[colors]\nprimary = "#abcdef"\n'
            target.write_text(own)
            self._install_luciole(root / 'config', current)
            self.assertEqual(target.read_text(), own)

            target.unlink()
            elsewhere = root / 'elsewhere.toml'
            elsewhere.write_text(own)
            target.symlink_to(elsewhere)
            self._install_luciole(root / 'config', current)
            self.assertFalse(target.is_symlink())
            self.assertEqual(target.read_text(), rendered)
            self.assertEqual(elsewhere.read_text(), own)

    def test_luciole_rendered_palettes_are_valid_toml_and_meet_wcag_contrast(self):
        files = sorted((ROOT / 'desktop/themes').glob('*/out/luciole-colors.toml'))
        palettes = sorted((ROOT / 'desktop/themes').glob('*/colors.toml'))
        self.assertTrue(palettes)
        self.assertEqual({p.parent.parent for p in files}, {p.parent for p in palettes})
        for path in files:
            data = tomllib.loads(path.read_text(encoding='utf-8'))
            self.assertIn('colors', data, path)
            c = data['colors']
            self.assertEqual(len(c), 28, path)
            for role, val in c.items():
                self.assertRegex(val, r'^#[0-9a-fA-F]{6}$', f'{path}:{role}')
            for fg, bg in (
                ('on_primary', 'primary'),
                ('on_secondary', 'secondary'),
                ('on_tertiary', 'tertiary'),
                ('on_error', 'error'),
                ('on_error_container', 'error_container'),
                ('on_surface', 'surface'),
                ('on_surface', 'surface_container'),
            ):
                ratio = _contrast(c[fg], c[bg])
                self.assertGreaterEqual(ratio, 4.5, f'{path.parent.parent.name} {fg}/{bg} = {ratio:.2f}')

if __name__ == '__main__':
    unittest.main()
