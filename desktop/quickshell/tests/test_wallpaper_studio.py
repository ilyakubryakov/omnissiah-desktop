"""Offline fixtures only. Do not send images or read the user profile."""
import io
import json
import os
from pathlib import Path
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'lib'))
from oninix_desktop import wallpaper_studio as studio


class WallpaperStudio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, HOME=tmp.name, XDG_STATE_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.colors = dict(background='#333344', foreground='#eeeeee', accent='#ffaa88')
        palette = self.root/'theme/current/quickshell-colors.json'
        palette.parent.mkdir(parents=True)
        palette.write_text('// GENERATED\n' + json.dumps(dict(self.colors, shadow='ignored')))
        self.screen = dict(name='DP-1', width=256, height=108, focused=True)
        self.req = dict(op='generate', prompt='Quiet lake', colors=self.colors, output=self.screen)

    def call(self, **args):
        with patch.object(studio, 'screens', return_value=[self.screen]):
            return studio.request(io.BytesIO(json.dumps({**self.req, **args}).encode()))

    def test_native_size_and_rotation(self):
        monitors = [dict(name='HDMI-1', width=1920, height=1080, scale=1.5),
                    dict(name='eDP-1', width=3200, height=2000, scale=2, transform=1, focused=True)]
        with patch.object(subprocess, 'run') as run:
            run.return_value.stdout = json.dumps(monitors)
            self.assertEqual(studio.screens()[0], dict(name='eDP-1', width=2000, height=3200, focused=True))
        self.assertEqual(studio.palette(), self.colors)

    def test_preflight_refusals(self):
        with patch.object(studio, 'generate') as generate:
            for args in [dict(colors={}), dict(output={}), dict(prompt=' '), dict(prompt='a'*501),
                         dict(folder='file://server/path'), dict(refs=[{}]), dict(folder=self.root.as_uri())]:
                with self.assertRaises(ValueError):
                    self.call(**args)
            generate.assert_not_called()

    @unittest.skipUnless(shutil.which('magick'), 'ImageMagick required')
    def test_references_and_output(self):
        source = self.root/'photos'
        source.mkdir()
        image = source/'a.png'
        subprocess.run(['magick', '-size', '40x20', 'xc:navy', '-set', 'comment', 'private metadata', str(image)], check=True)
        for name in ['b.png', 'c.png', 'd.png', '.hidden.png']:
            shutil.copyfile(image, source/name)
        (source/'0.png').symlink_to(image)
        thumbs = studio.references(source.as_uri())
        self.assertEqual([x[0] for x in thumbs], ['a.png', 'b.png', 'c.png'])
        self.assertNotIn(b'private metadata', thumbs[0][1])
        refs = self.call(op='references', folder=source.as_uri())['refs']
        with patch.object(studio, 'generate', return_value=image) as generate:
            for opts in [{}, dict(folder=source.as_uri(), refs=refs)]:
                result = self.call(**opts)
                prompt, images, _ = generate.call_args.args
                self.assertIn('Quiet lake', prompt)
                self.assertIn('#ffaa88', prompt)
                self.assertIn('256x108', prompt)
                self.assertNotIn(str(source), prompt)
                self.assertEqual(len(images), 3 if opts else 0)
                data = Path(result['path']).read_bytes()
                self.assertEqual(struct.unpack('>II', data[16:24]), (256, 108))
            self.assertEqual(len(list((self.root/'Pictures').rglob('*.png'))), 2)
            (source/'b.png').unlink()
            with self.assertRaisesRegex(ValueError, 'changed'):
                self.call(folder=source.as_uri(), refs=refs)
            self.assertEqual(generate.call_count, 2)

    def test_cli_isolation_and_reference_arguments(self):
        codex = self.root/'codex'
        codex.write_text(f"""#!{sys.executable}
import os, sys
from pathlib import Path
if sys.argv[1:] == ['login', 'status']:
    print('Logged in using ChatGPT')
    sys.exit(0)
assert 'OPENAI_API_KEY' not in os.environ
assert '--ignore-user-config' in sys.argv and '--ephemeral' in sys.argv
assert sys.argv[-2:] == ['--', '-']
assert sys.stdin.read() == 'example prompt'
ref = Path(sys.argv[sys.argv.index('--image') + 1])
assert ref.read_bytes() == b'thumbnail'
assert not ref.is_symlink() and ref.name == 'reference-0.png'
out = Path(os.environ['CODEX_HOME'])/'generated_images'/'id'/'generated.png'
out.parent.mkdir(parents=True)
out.write_bytes(b'result')
""")
        codex.chmod(0o700)
        auth = self.root/'profile'
        auth.mkdir()
        (auth/'auth.json').touch()
        sandbox = self.root/'sample'
        sandbox.mkdir()
        with patch.dict(os.environ, PATH=str(self.root), CODEX_HOME=str(auth), OPENAI_API_KEY='fixture'):
            result = studio.generate('example prompt', [('photo.png', b'thumbnail')], sandbox)
        self.assertEqual(result.read_bytes(), b'result')

    def test_cancel_during_reference_read_stops_before_generation(self):
        previous = signal.getsignal(signal.SIGTERM)
        def interrupt(_):
            self.assertTrue(callable(signal.getsignal(signal.SIGTERM)))
            signal.raise_signal(signal.SIGTERM)
        with patch.object(studio, 'references', side_effect=interrupt), \
                patch.object(studio, 'generate') as generate, self.assertRaises(SystemExit):
            self.call(folder='file:///fixture')
        generate.assert_not_called()
        self.assertIs(signal.getsignal(signal.SIGTERM), previous)
        self.assertFalse((self.root/'Pictures').exists())

    def test_late_cancel_reports_the_published_file(self):
        previous = signal.getsignal(signal.SIGTERM)
        link = os.link
        def completed(src, dst):
            link(src, dst)
            self.assertEqual(signal.getsignal(signal.SIGTERM), signal.SIG_IGN)
            signal.raise_signal(signal.SIGTERM)
        output = io.StringIO()
        with patch.object(studio, 'screens', return_value=[self.screen]), \
                patch.object(studio, 'generate'), patch.object(studio, 'raster', return_value=b'png'), \
                patch.object(os, 'link', side_effect=completed):
            studio.request(io.BytesIO(json.dumps(self.req).encode()), output)
        self.assertEqual(Path(json.loads(output.getvalue())['path']).read_bytes(), b'png')
        self.assertIs(signal.getsignal(signal.SIGTERM), previous)

    @unittest.skipUnless(shutil.which('quickshell'), 'Quickshell required')
    def test_refresh_folder_and_late_cancel_offscreen(self):
        shell = shutil.which('quickshell')
        helper = self.root/'.local/bin/oninix-desktop'
        helper.parent.mkdir(parents=True)
        helper.write_text(f"#!{sys.executable}\n" + """import json, signal, sys, time
from pathlib import Path
if sys.argv[1:] != ['wallpaper-studio']:
    print('{}')
    sys.exit(0)
req = json.load(sys.stdin)
if req['op'] == 'info':
    counter = Path.home()/'refresh'
    n = int(counter.read_text()) + 1 if counter.exists() else 0
    counter.write_text(str(n))
    if n == 0:
        time.sleep(0.25)
    names = [['DP', 'HDMI'], ['DP', 'HDMI'], ['HDMI', 'DP'], ['DP'], ['DP', 'HDMI']][min(4, n)]
    outputs = [dict(name=name, width=3200 if name == 'HDMI' else 1920, height=1080) for name in names]
    print(json.dumps(dict(outputs=outputs, colors=dict(accent='#123456' if n else '#ffffff'), installed=True)))
elif req['op'] == 'references':
    if req['folder'] != 'file:///fixture':
        print(json.dumps(dict(error='Unreadable folder')))
        sys.exit(1)
    print(json.dumps(dict(refs=[dict(name='fixture.png')])))
elif req['op'] == 'generate':
    assert req['output']['name'] == 'HDMI'
    assert req['refs'][0]['name'] == 'fixture.png'
    if req['prompt'] == 'first':
        print(json.dumps(dict(path='/first.png', directory='file:///fixture')))
        sys.exit(0)
    if req['prompt'] == 'retry':
        print(json.dumps(dict(error='No image')))
        sys.exit(1)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    (Path.home()/'committed').touch()
    time.sleep(0.35)
    print(json.dumps(dict(path='/fixture.png', directory='file:///fixture')), flush=True)
    Path(__file__).chmod(0o600)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.raise_signal(signal.SIGTERM)
""")
        helper.chmod(0o700)
        source = self.root/'quickshell'
        shutil.copytree(Path(__file__).resolve().parents[1], source, ignore=shutil.ignore_patterns("tests", "assets"))
        fixture = source/'studio.qml'
        fixture.write_text("""import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import "bar"

ShellRoot {
    FloatingWindow {
        implicitWidth: 680; implicitHeight: 640
        WallpaperStudio { id: studio; slot: "shared"; width: 660 }
        FileView { id: saved; path: Quickshell.env("HOME") + "/committed"; printErrors: false
                   watchChanges: true; onFileChanged: reload() }
        TestCase {
            when: true
            function test_studio() {
                tryVerify(() => studio.busy && !studio.outputs.length)
                DesktopData.appearance = Object.assign({}, DesktopData.appearance, {schedule:{palette:"other"}})
                verify(studio.refreshQueued)
                tryVerify(() => !studio.busy && studio.outputs.length === 2)
                compare(studio.colors.accent, "#123456")
                const display = findChild(studio, "wallpaperDisplay")
                display.currentIndex = 1
                findChild(studio, "wallpaperPrompt").text = "fixture"
                compare(studio.screen.name, "HDMI")
                studio.start({op:"info"})
                studio.start({op:"references", folder:"file:///fixture"})
                tryVerify(() => !studio.busy)
                compare(display.currentIndex, 0)
                compare(studio.screen.name, "HDMI")
                compare(studio.folder, "file:///fixture")
                compare(studio.refs.length, 1)
                studio.start({op:"info"})
                tryVerify(() => !studio.busy)
                compare(studio.missingOutput, "HDMI")
                verify(!studio.ready)
                studio.start({op:"info"})
                tryVerify(() => studio.ready)
                compare(studio.screen.width, 3200)
                studio.start({op:"references", folder:"file:///fixture"})
                studio.start({op:"references", folder:"file:///unreadable"})
                compare(studio.folder, "")
                compare(studio.refs.length, 0)
                studio.start({op:"info"})
                tryVerify(() => !studio.busy)
                compare(studio.referenceError, "Unreadable folder")
                verify(!studio.ready)
                studio.generate()
                verify(!studio.busy)
                studio.clearReferences()
                verify(studio.ready)
                studio.start({op:"references", folder:"file:///fixture"})
                tryVerify(() => studio.ready && studio.refs.length === 1)
                const prompt = findChild(studio, "wallpaperPrompt")
                prompt.text = "first"
                studio.generate()
                tryVerify(() => !studio.busy)
                compare(studio.result.path, "/first.png")
                prompt.text = "retry"
                studio.generate()
                studio.start({op:"info"})
                tryVerify(() => !studio.busy)
                compare(studio.generationError, "No image")
                compare(studio.result.path, "/first.png")
                prompt.text = "cancel"
                studio.generate()
                tryVerify(() => { saved.reload(); return saved.loaded }, 1500)
                studio.start({op:"info"})
                verify(studio.refreshQueued)
                studio.cancel()
                verify(!studio.refreshQueued)
                tryVerify(() => !studio.busy)
                verify(studio.refreshRequired && !studio.ready)
                compare(studio.lateDirectory, "file:///fixture")
                compare(studio.result.path, "/first.png")
                // The fixture removed its execute bit. Quickshell emits no exit on failed start.
                studio.start({op:"info"})
                tryVerify(() => !studio.busy, 3000)
                verify(!!studio.error && !studio.ready)
                console.log("STUDIO_OK")
            }
            function cleanupTestCase() { Qt.callLater(Qt.quit) }
        }
    }
}
""")
        runtime = self.root/'run'
        runtime.mkdir(mode=0o700)
        bus = f'unix:path={runtime}/absent'
        env = dict(HOME=str(self.root), PATH=str(helper.parent), LANG='C.UTF-8', XDG_RUNTIME_DIR=str(runtime),
                   XDG_STATE_HOME=str(self.root), QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                   DBUS_SESSION_BUS_ADDRESS=bus, DBUS_SYSTEM_BUS_ADDRESS=bus, PIPEWIRE_RUNTIME_DIR=str(runtime))
        result = subprocess.run([shell, '--no-color', '-p', str(fixture)], env=env, text=True,
                                capture_output=True, timeout=10)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn('STUDIO_OK', output)
        self.assertEqual((self.root/'refresh').read_text(), '6')
        self.assertNotRegex(output, r'Binding loop|TypeError|ReferenceError|FAIL!')

    def test_cancel_does_not_save(self):
        with patch.object(studio, 'generate', side_effect=SystemExit(143)), self.assertRaises(SystemExit):
            self.call()
        self.assertFalse((self.root/'Pictures').exists())


if __name__ == '__main__':
    unittest.main()
