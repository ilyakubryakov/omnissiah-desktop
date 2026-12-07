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
                self.assertEqual(out.splitlines(), ['-a', 'Capture', '--', title, '--wait'])
                self.assertEqual((self.temp / 'clipboard').read_text(), '--wait')

    def test_unlock_and_resume_enable_all_displays(self):
        self.tool('hypridle', 'cat "$2"')
        for power in ('0', '1'):
            env = dict(self.env, ONINIX_LAPTOP='1', ONINIX_LAPTOP_POWER=power)
            config = subprocess.check_output(['sh', HYPR / 'scripts/idle.sh'], env=env, text=True)
            for hook in ('on_unlock_cmd', 'after_sleep_cmd'):
                self.assertIn(f'{hook} = hyprctl eval \'hl.dispatch(hl.dsp.dpms({{ action = "enable" }}))\'', config)
            self.assertEqual('oninix-battery idle' in config, power == '1')

    def test_lock_marker_and_generated_configuration(self):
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
        self.tool('hyprlock', 'exit 47')
        lock = self.temp / 'oninix-hyprlock.lock'
        result = subprocess.run(
            ['flock', str(lock), 'sh', HYPR / 'scripts/lock.sh'],
            env=self.env, capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(result.returncode, 0)
        self.assertFalse((self.temp / 'oninix-desktop/locked').exists())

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


if __name__ == '__main__':
    unittest.main()
