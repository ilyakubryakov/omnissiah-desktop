import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

DESKTOP = Path(__file__).resolve().parents[1] / 'desktop'
sys.path.insert(0, str(DESKTOP / 'lib'))

import oninix_commands
from oninix_desktop import appearance, mobile, network, share_link
from oninix_store import protected, verification_code

def tool(name):
    loader = importlib.machinery.SourceFileLoader(name, str(DESKTOP / 'bin' / name))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module

class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), XDG_RUNTIME_DIR=str(self.home),
                                     XDG_STATE_HOME=str(self.home / 'state'), XDG_CONFIG_HOME=str(self.home / 'config'),
                                     ONINIX_PROJECTS=str(self.home / 'Projects')))

    def test_offline_scrub_without_lock(self):
        from oninix_store import Store
        path = self.home / 'standalone.sqlite'
        Store(path).close()
        lock = self.home / 'standalone.sqlite.recovery.lock'
        lock.unlink(missing_ok=True)
        for option in ('--count', '--scrub'):
            subprocess.run([sys.executable, DESKTOP / 'bin/oninix-notification-privacy', '--db', path, option],
                           check=True, capture_output=True)
            self.assertEqual(lock.exists(), option == '--scrub')

    def test_studio_roundtrip_render_and_tamper(self):
        source = self.home / 'picture.png'
        Image.new('RGB', (480, 320), 'darkorange').save(source)
        palette = tool('oninix-palette')
        preview = palette.request(dict(op='preview', mode='dark', path=str(source), blur=1))
        self.assertGreaterEqual(preview['contrast'], 4.5)
        request = dict(op='save', mode='dark', colors=preview['colors'], title='Autumn')
        name = palette.request(request)['id']
        self.assertEqual(palette.request(request)['id'], name)
        self.assertEqual(palette.studio.load(name)[0], 'Autumn')
        subprocess.run([sys.executable, DESKTOP / 'themes/render.py', 'local', name], check=True)
        self.assertTrue((self.home / 'state/theme/studio' / name / 'out/kitty.conf').is_file())
        self.assertFalse((self.home / 'state/theme/current').exists())
        wallpapers = [sys.executable, DESKTOP / 'themes/wallpapers.py', 'path', name]
        with patch.dict(os.environ, XDG_CACHE_HOME=str(self.home / 'cache')):
            fallback = Path(subprocess.check_output(wallpapers, text=True).strip())
            with Image.open(fallback) as image:
                self.assertEqual(bytes(image.getpixel((0, 0))).hex(), preview['colors']['background'][1:].lower())
            settings = self.home / 'state/theme/wallpapers.json'
            settings.write_text(json.dumps(dict(mode='variant', dark=str(source))))
            self.assertEqual(subprocess.check_output(wallpapers, text=True).strip(), str(source))
        (self.home / 'state/theme/name').write_text(name)
        with self.assertRaisesRegex(ValueError, 'Apply another'):
            appearance.delete_palette(name)
        palette_path = palette.studio.directory() / (name[7:] + '.toml')
        palette_path.write_text(palette_path.read_text() + ' ')
        with self.assertRaisesRegex(ValueError, 'modified'):
            palette.studio.load(name)

    def test_palette_does_not_open_stale_or_replaced_results(self):
        documents = self.home / 'Documents'
        documents.mkdir()
        visible = documents / 'Notes.txt'
        visible.write_text('Note')
        (documents / 'Notes.key').touch()
        (documents / 'Notes.desktop').touch()
        (documents / 'Notes-credentials.txt').touch()
        launcher = tool('oninix-launcher')
        session = oninix_commands.Session(launcher)
        query = {'serial': 10, 'op': 'query', 'kind': 'files', 'text': 'Notes'}
        reply = session.dispatch(query)
        self.assertEqual([r['title'] for r in reply['rows']], ['Notes.txt'])
        request = {'serial': 10, 'op': 'open', 'index': 0}
        with patch.object(launcher, 'launch') as launch:
            with self.assertRaises(ValueError):
                session.dispatch(dict(request, serial=9))
            visible.unlink()
            visible.symlink_to(self.home / 'other')
            with self.assertRaises(ValueError):
                session.dispatch(request)
            replacement = self.home / 'replacement'
            replacement.mkdir()
            (replacement / visible.name).touch()
            documents.rename(self.home / 'old')
            documents.symlink_to(replacement)
            with self.assertRaises(ValueError):
                session.dispatch(request)
            launch.assert_not_called()

    @patch.dict(os.environ, ONINIX_LAPTOP='1')
    def test_laptop_without_monitor_roles_prefers_external_and_keeps_panel_on_undock(self):
        display = tool('oninix-display')
        config = display.configparser.ConfigParser()
        config['tv'] = dict(output='DP-1')
        saved = display.configparser.ConfigParser()
        for panel in ('eDP-1', 'LVDS-1'):
            live = [dict(name=name, width=1920, height=1080, scale=1, refreshRate=60, x=0, y=0,
                         availableModes=['1920x1080@60.00Hz']) for name in (panel, 'DP-1', 'DP-2', 'DP-4', 'DP-3')]
            live[2]['mirrorOf'] = panel
            saved['primary'] = dict(display=panel)
            self.assertEqual(display.primary_output(config, live, saved), 'DP-3')
            self.assertEqual(display.primary_output(config, live[:3], saved), panel)
            saved['primary'] = dict(display='DP-4')
            self.assertEqual(display.primary_output(config, live, saved), 'DP-4')
            with patch.object(display, 'roles', return_value=display.configparser.ConfigParser()), \
                    patch.object(display, 'monitors', return_value=list(reversed(live))), \
                    patch.object(display, 'apply_layout') as apply:
                display.apply_preset('laptop-only')
                self.assertEqual(apply.call_args.args[0]['primary'], panel)
            live[0]['disabled'] = True
            with patch.object(display, '_lid_closed', return_value=True):
                entries = display.current_combo_entries(live, {'DP-1': 'tv'}, saved, config)
                self.assertEqual(entries[panel]['disabled'], 'false')
        self.assertEqual(display.primary_output(config, live[3:], display.configparser.ConfigParser()), 'DP-4')

    def test_display_rejects_unsupported_hdr_and_invalid_saturation(self):
        display = tool('oninix-display')
        live = [dict(name='DP-1', width=1920, height=1080, scale=1, availableModes=['1920x1080@60.00Hz'])]
        entry = dict(key='DP-1', mode='1920x1080@60', position='0x0', cm='edid', sdrsaturation=1.1)
        with patch.object(display, 'roles', return_value=display.configparser.ConfigParser()), \
                patch.object(display, 'hdr_capable', return_value=False):
            def check(**changes):
                return display.checked(dict(primary='DP-1', displays=[dict(entry, **changes)]), live)
            self.assertEqual(check()[0]['DP-1']['cm'], 'edid')
            for invalid in [dict(hdr=True), dict(hdr='no'), dict(sdrsaturation=2), dict(enabled=False)]:
                with self.assertRaises(ValueError):
                    check(**invalid)

    def test_wifi_security_change_does_not_launch_a_connection(self):
        state = dict(device='wlan0', networks=[dict(ssid='Demo', security='--', known=None, active=False)])
        with patch.object(network, 'wifi', return_value=state), patch.object(network, 'run') as command:
            with self.assertRaisesRegex(ValueError, 'security changed'):
                network.wifi_connect('Demo', 'example', '', 'password')
            command.assert_not_called()

    def test_vpn_import_rejects_links_and_non_local_sources(self):
        vpn = tool('oninix-vpn-import')
        origin = self.home / 'wg0.conf'
        origin.write_text('example')
        link = self.home / 'wg1.conf'
        link.symlink_to(origin)
        self.assertEqual(vpn.source_file(dict(kind='wireguard', url=origin.as_uri()))[1], origin)
        for url in (link.as_uri(), 'file://example.invalid/foo.conf', 'https://example.invalid/foo.conf'):
            with self.assertRaises(vpn.ImportFailure):
                vpn.source_file(dict(kind='wireguard', url=url))

    def test_paired_device_is_rechecked_before_send(self):
        request = dict(action='link', id='abc', name='Phone', kind='Phone', url='https://example.org')
        row = dict(id='abc', name='Changed', kind='Phone', online=True)
        with patch.object(mobile, 'pairing_ids', return_value=['abc']), patch.object(mobile, 'device', return_value=row), \
                patch.object(mobile.common, 'run') as command:
            result = mobile.request(json.dumps(request))
            self.assertIn('changed', result['error'])
            command.assert_not_called()
        for url in ('https://user@example.org', 'https://example.org/?token=value', 'https://example.org/#session=value'):
            self.assertFalse(share_link.valid(url))

    def test_verification_code_is_transient_and_ambiguous_values_are_refused(self):
        self.assertEqual(verification_code('Verification code 123-456'), '123456')
        self.assertEqual(protected('Sign in', '123 456'), ('Sign in', '[REDACTED]'))
        self.assertEqual(verification_code('Code 123456 or 456789'), '')
