"""Offline fixtures only. Do not send images or read the user profile."""
import io
import json
import os
from pathlib import Path
import shutil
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

    def test_cancel_does_not_save(self):
        with patch.object(studio, 'generate', side_effect=SystemExit(143)), self.assertRaises(SystemExit):
            self.call()
        self.assertFalse((self.root/'Pictures').exists())


if __name__ == '__main__':
    unittest.main()
