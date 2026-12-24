import ast
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

HYPR = Path(__file__).resolve().parents[2] / 'desktop/hypr'

class LockTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = {
            **os.environ,
            'HOME': str(self.temp),
            'XDG_STATE_HOME': str(self.temp / 'state'),
            'XDG_RUNTIME_DIR': str(self.temp),
            'PATH': f'{self.temp}:{os.environ["PATH"]}',
            'ONINIX_MUSIC_VISUALIZER': '0',
        }

        self.tool('systemd-run', 'exit 1')

    def test_lock_runs_outside_idle_unit(self):
        self.tool('systemd-run', 'echo "$@"')
        self.tool('hyprlock', 'exit 47')
        line = subprocess.check_output(['sh', HYPR / 'scripts/lock.sh'], env=self.env, text=True)
        self.assertIn('--property=PartOf=graphical-session.target', line)
        self.assertTrue(line.strip().endswith('/lock.sh --worker'))

    def tool(self, name, content):
        path = self.temp / name
        path.write_text(f'#!/bin/sh\nset -eu\n{content}\n')
        path.chmod(0o755)
        return path

    def test_capture_keeps_recognized_text_out_of_notification_options(self):
        self.tool('slurp', 'printf "%s" "0,0 1x1"')
        self.tool('grim', 'printf "%s" image')
        self.tool('wl-copy', 'cat > "$HOME/clipboard"')
        self.tool('notify-send', 'printf "%s\\n" "$@"')
        for mode, reader, title in [('text', 'tesseract', 'Text copied'), ('qr', 'zbarimg', 'QR copied')]:
            with self.subTest(mode=mode):
                self.tool(reader, 'cat >/dev/null; printf "%s" "--wait"')
                out = subprocess.check_output(['sh', HYPR / 'scripts/capture.sh', mode], env=self.env, text=True)
                self.assertEqual(out.splitlines(), ['-a', 'Capture', '--', title])
                self.assertEqual((self.temp / 'clipboard').read_text(), '--wait')

    def test_omasnap_modes_route_without_touching_the_desktop(self):
        self.tool('omasnap', 'echo "$*|$ONINIX_SHOT_SAVE|$ONINIX_SHOT_POINTER|$ONINIX_SHOT_BACKDROP|$OMASNAP_SCREENSHOT_DIR"')
        self.tool('systemctl', 'exit 3')
        config = self.temp / 'state/oninix/capture.conf'
        config.parent.mkdir(parents=True)
        config.write_text('pointer=yes\nbackdrop=yes\n')
        for mode, args in [('region', ''), ('screen', '--capture-fullscreen'), ('instant', '--capture-fullscreen --copy')]:
            env = dict(self.env, ONINIX_CAPTURE_BACKEND='omasnap')
            out = subprocess.check_output(['sh', HYPR / 'scripts/shot.sh', mode, 'save'], env=env, text=True)
            self.assertEqual(out.strip(), f'{args}|1|1|1|{self.temp}/Pictures/Screenshots')

    def test_capture_colour_opens_picker_overlay_before_hyprpicker(self):
        log = self.temp / 'calls'
        self.tool('hyprpicker', f'printf "hyprpicker %s\\n" "$*" >> "{log}"')
        self.tool('oninix-shell', f'printf "shell %s\\n" "$*" >> "{log}"')
        subprocess.run(['sh', HYPR / 'scripts/capture.sh', 'colour'], env=self.env, check=True)
        self.assertEqual(log.read_text().splitlines(), ['shell ipc call colorPicker open'])
        log.unlink()
        self.tool('oninix-shell', f'printf "shell %s\\n" "$*" >> "{log}"; exit 1')
        subprocess.run(['sh', HYPR / 'scripts/capture.sh', 'colour'], env=self.env, check=True)
        self.assertEqual(log.read_text().splitlines(), ['shell ipc call colorPicker open', 'hyprpicker -a -f hex'])

    def test_shot_copies_immediately_and_hands_the_preview_to_the_shell(self):
        runtime = self.temp / 'run'
        runtime.mkdir(mode=0o700)
        clip = self.temp / 'clip.png'
        ipc = self.temp / 'ipc.args'
        monitors = '[{"name":"DP-3","x":0,"y":0,"width":2560,"height":1440,"scale":1.0,"focused":true,"activeWorkspace":{"id":1}}]'
        self.tool('systemctl', 'exit 3')
        self.tool('hyprctl', f'case "$*" in *monitors*) printf \'%s\' \'{monitors}\' ;; *) printf "[]" ;; esac')
        self.tool('slurp', 'printf "10,20 300x200"')
        self.tool('grim', 'for a in "$@"; do last="$a"; done; printf "SHOT_BYTES" > "$last"')
        self.tool('wl-copy', f'cat > "{clip}"')
        self.tool('oninix-desktop', 'exit 0')
        self.tool('oninix-notify', 'exit 0')
        self.tool('oninix-shell', f'printf "%s\\n" "$@" > "{ipc}"; echo ok')
        env = dict(self.env, XDG_RUNTIME_DIR=str(runtime), ONINIX_CAPTURE_BACKEND='grim')
        subprocess.run(['sh', HYPR / 'scripts/shot.sh', 'region'], env=env, check=True)
        self.assertEqual(clip.read_bytes(), b'SHOT_BYTES')
        args = ipc.read_text().split('\n')
        self.assertEqual(args[:5], ['ipc', 'call', '--', 'screenshotPreview', 'show'])
        preview = Path(args[5])
        self.assertEqual(preview.parent, runtime / 'oninix-shot-preview')
        self.assertTrue(preview.is_file())
        self.assertEqual(preview.stat().st_mode & 0o777, 0o600)
        self.assertEqual(args[6:8], ['', 'DP-3'])
        self.assertFalse((self.temp / 'Pictures').exists())

    def test_satty_config_is_portable_and_exits_through_the_clipboard(self):
        text = (HYPR.parent / 'satty/config.toml').read_text()
        self.assertIn('actions-on-enter = ["save-to-clipboard", "exit"]', text)
        self.assertIn('output-filename = "~/Pictures/Screenshots/', text)
        self.assertNotIn('#', text)

    def test_unlock_and_resume_enable_all_displays(self):
        self.tool('hypridle', 'cat "$2"')
        for power in ('0', '1'):
            env = dict(self.env, ONINIX_LAPTOP='1', ONINIX_LAPTOP_POWER=power)
            config = subprocess.check_output(['sh', HYPR / 'scripts/idle.sh'], env=env, text=True)
            for hook in ('on_unlock_cmd', 'after_sleep_cmd'):
                self.assertIn(f'{hook} = hyprctl eval \'hl.dispatch(hl.dsp.dpms({{ action = "enable" }}))\'', config)
            self.assertEqual('oninix-battery idle' in config, power == '1')

    def test_lock_marker_and_generated_configuration(self):
        self.tool('hyprctl', 'echo false')
        self.tool('oninix-theme', 'exit 1')
        self.tool('hyprlock', '''
test "$(cat "$XDG_RUNTIME_DIR/oninix-desktop/locked")" = 1
cat "$2"
exit 3
''')
        done = subprocess.run(['sh', HYPR / 'scripts/lock.sh'], env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 3, done.stderr)
        self.assertIn('source = ', done.stdout)
        self.assertIn('/hyprlock-metrics.conf', done.stdout)
        self.assertNotIn('$lock_levels = ', done.stdout)
        self.assertNotIn('/lock-viz.conf', done.stdout)
        self.assertEqual((self.temp / 'oninix-desktop/locked').read_text(), '0')
        self.assertFalse(list(self.temp.glob('oninix-hyprlock.*.*')))

    def test_duplicate_lock_request_returns_without_starting_hyprlock(self):
        self.tool('pidof', 'exit 0')
        self.tool('hyprlock', 'exit 47')
        lock = self.temp / 'oninix-hyprlock.lock'
        result = subprocess.run(
            ['flock', str(lock), 'sh', HYPR / 'scripts/lock.sh'],
            env=self.env, capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(result.returncode, 0)
        self.assertFalse((self.temp / 'oninix-desktop/locked').exists())

    def test_lost_lock_restarts_and_does_not_clear_a_locked_marker(self):
        self.tool('hyprctl', 'echo true')
        self.tool('oninix-theme', 'exit 1')
        self.tool('sleep', 'exit 0')
        self.tool('hyprlock', 'echo tried >> "$HOME/attempts"; exit 3')
        done = subprocess.run(['sh', HYPR / 'scripts/lock.sh'], env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 3, done.stderr)
        self.assertEqual((self.temp / 'attempts').read_text().splitlines(), ['tried'] * 3)
        self.assertEqual((self.temp / 'oninix-desktop/locked').read_text(), '1')

    def test_idle_ignores_hidden_inhibitors_but_respects_visible_fullscreen_and_game_mode(self):
        self.tool('systemctl', 'exit 3')
        self.tool('systemd-inhibit', 'echo "[]"')
        self.tool('hyprctl', 'case "$*" in *monitors*) cat "$HOME/monitors" ;; *) cat "$HOME/clients" ;; esac')
        (self.temp / 'monitors').write_text('[{"activeWorkspace":{"id":1}}]')
        def check(expected):
            result = subprocess.run(['python3', HYPR / 'scripts/idle-lock-guard'], env=self.env)
            self.assertEqual(result.returncode, expected)
        self.assertNotIn('idle_inhibit = "fullscreen"', (HYPR / 'rules.lua').read_text())
        for ws, fullscreen, inhibit, expected in [
            (1, 1, False, 0), (1, 2, False, 1), (1, 0, True, 1),
            (2, 2, True, 0), (2, 0, True, 0)
        ]:
            (self.temp / 'clients').write_text(json.dumps([
                {'workspace': {'id': ws}, 'fullscreen': fullscreen, 'inhibitingIdle': inhibit}]))
            check(expected)
        (self.temp / 'oninix-desktop').mkdir()
        (self.temp / 'oninix-desktop/mode.json').write_text('{"name":"game"}')
        check(1)

    def test_spectrum_uses_only_valid_ranges_and_is_blank_in_silence(self):
        loader = importlib.machinery.SourceFileLoader('lock_viz', str(HYPR / 'scripts/lock-viz'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        viz = importlib.util.module_from_spec(spec)
        loader.exec_module(viz)
        self.assertEqual(viz.line(['0', '2', '', '?']), '')
        self.assertEqual(viz.line(['0', '50', '999', '']), '\u00a0▄█')

class ShortcutTests(unittest.TestCase):
    def test_curated_shortcut_descriptions_match_registered_binds(self):
        harness = """
local function dispatcher()
    return setmetatable({}, { __index = dispatcher, __call = function() end })
end
hl = {
    dsp = dispatcher(),
    window_rule = function() end,
    bind = function(_, _, opts) if opts.description then print(opts.description) end end,
}
io.open = function() return {close = function() end} end
package.loaded.outputs = {has_tv_role = function() return true end}
package.loaded.prefs = {lines = function() return {} end}
for _, file in ipairs({"binds", "dictation", "spirit"}) do dofile(file .. ".lua") end
"""
        bindings = set(subprocess.check_output(
            ['lua', '-'], cwd=HYPR, input=harness, text=True,
            env={**os.environ, 'ONINIX_LAPTOP': '1', 'ONINIX_MUSIC_VISUALIZER': '1'},
        ).splitlines())
        bar = HYPR.parent / 'quickshell/bar'
        quick_keys = (bar / 'QuickKeys.qml').read_text()
        items = {item for array in re.findall(r'items:\s*(\[[^\]]+\])', quick_keys) for item in json.loads(array)}
        self.assertTrue(items)
        tiles = set(re.findall(r'\bbind:\s*"([^"]+)"', (bar / 'ToolsPanel.qml').read_text()))
        self.assertTrue(tiles)
        for description in sorted(items | tiles):
            with self.subTest(description=description):
                if description.endswith(':'):
                    self.assertTrue(any(bind.startswith(description + ' ') for bind in bindings))
                else:
                    self.assertIn(description, bindings)
        cheat = ast.parse((HYPR.parent / 'bin/oninix-cheatsheet-helper').read_text())
        tables = {target.id: node.value for node in cheat.body if isinstance(node, ast.Assign)
                  for target in node.targets if isinstance(target, ast.Name)}
        for name in ('HYPR_LABELS', 'HYPR_APP_LABELS'):
            with self.subTest(table=name):
                self.assertEqual(set(ast.literal_eval(tables[name])) - bindings, set())

class IconThemeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        spec = importlib.util.spec_from_file_location('oninix_icons', HYPR.parent / 'themes/icons.py')
        self.icons = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.icons)
        self.icons.STATE = self.root / 'state'

    def test_retrosmart_family_has_light_and_dark_variants(self):
        self.icons.select('retrosmart')
        self.assertEqual(self.icons.family(), 'retrosmart')
        self.assertEqual(self.icons.variant('retrosmart', False), 'retrosmart-icon-theme')
        self.assertEqual(self.icons.variant('retrosmart', True), 'retrosmart-icon-theme-dark')

    def test_user_root_inherits_system_index_theme(self):
        user_root, sys_root = self.root / 'user', self.root / 'sys'
        (sys_root / 'hicolor/512x512/apps').mkdir(parents=True)
        (sys_root / 'hicolor/index.theme').write_text(
            '[Icon Theme]\nDirectories=512x512/apps\n[512x512/apps]\nSize=512\nType=Fixed\n'
        )
        (sys_root / 'hicolor/512x512/apps/custom-app.png').write_bytes(b'sys')
        user_icon = user_root / 'hicolor/512x512/apps/custom-app.png'
        user_icon.parent.mkdir(parents=True)
        user_icon.write_bytes(b'user')
        user_only = user_root / 'hicolor/512x512/apps/demo-tool.png'
        user_only.write_bytes(b'demo')
        self.icons.ROOTS = [user_root, sys_root]
        self.icons.theme_dirs.cache_clear()
        self.icons.lookup.cache_clear()
        self.assertEqual(self.icons.resolve('custom-app', 'missing'), user_icon.as_uri())
        self.assertEqual(self.icons.resolve('demo-tool', 'missing'), user_only.as_uri())

if __name__ == '__main__':
    unittest.main()
