import importlib.machinery
import importlib.util
from pathlib import Path
import unittest
import json
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('oninix_audio', str(ROOT / 'desktop/bin/oninix-audio'))
spec = importlib.util.spec_from_loader(loader.name, loader)
audio = importlib.util.module_from_spec(spec)
loader.exec_module(audio)

class SystemSoundsTest(unittest.TestCase):
    def test_missing_metadata_is_unavailable_and_cannot_be_changed(self):
        with patch.object(audio, 'run', return_value='') as run:
            with self.assertRaisesRegex(ValueError, 'WirePlumber'):
                audio.system_sounds_status()
            with self.assertRaisesRegex(ValueError, 'WirePlumber'):
                audio.system_sounds(False)
        self.assertEqual([call.args for call in run.call_args_list],
                         [('pw-metadata', '-n', 'route-settings', '0')] * 2)

    def test_known_metadata_defaults_to_on_only_without_saved_entry(self):
        metadata = 'Found "route-settings" metadata 45\n'
        entry = f"update: id:0 key:'{audio.SYSTEM_SOUNDS_KEY}' value:'"
        for saved, expected in (('', True), (entry + '{"mute":true}' + "'\n", False),
                                (entry + '{"mute":false}' + "'\n", True)):
            with self.subTest(saved=saved), patch.object(audio, 'run', return_value=metadata + saved):
                self.assertEqual(audio.system_sounds_status(), {'on': expected})
        with patch.object(audio, 'run', return_value=metadata + entry + "invalid'\n"):
            with self.assertRaisesRegex(ValueError, 'invalid system sounds setting'):
                audio.system_sounds_status()

class ScarlettTest(unittest.TestCase):
    def setUp(self):
        card = patch.object(audio.Path, 'read_text', return_value=' 7 [Gen ]: USB-Audio - Scarlett 2i2 4th Gen\n')
        card.start()
        self.addCleanup(card.stop)
        self.calls = []

        def run(*args):
            self.calls.append(args)
            if args[3] == 'cset':
                return ''
            name = args[4]
            if 'Level' in name:
                return ' : values=1\n' if 'In 2' in name else ' : values=0\n'
            if 'Air' in name:
                return ' : values=2\n' if 'In 1' in name else ' : values=0\n'
            if 'Phantom' in name:
                return ' : values=on\n'
            if 'Safe' in name:
                return ' : values=off\n'
            return '; type=INTEGER,values=1,min=0,max=70,step=1\n : values=25\n'
        runner = patch.object(audio, 'run', side_effect=run)
        runner.start()
        self.addCleanup(runner.stop)

    def test_music_32_restores_baseline_and_keeps_manual_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'music.json'
            current={'clock.force-quantum':0}
            def quantum(value):current['clock.force-quantum']=value
            def read_music_state():
                if not path.exists():return {}
                with path.open() as f:return json.load(f)
            with patch.object(audio,'state_path',return_value=path), \
                 patch.object(audio,'settings',return_value=current), \
                 patch.object(audio,'run',return_value='[]'), \
                 patch.object(audio,'server_cookie',return_value=123), \
                 patch.object(audio,'read_state',side_effect=read_music_state), \
                 patch.object(audio,'music_quantum',return_value=32), \
                 patch.object(audio,'quantum',side_effect=quantum):
                audio.music(True)
                self.assertEqual(current['clock.force-quantum'],32)
                self.assertEqual(read_music_state()['base'],0)
                audio.music(False)
                self.assertEqual(current['clock.force-quantum'],0)
                audio.music(True)
                current['clock.force-quantum']=64
                audio.music(False)
                self.assertEqual(current['clock.force-quantum'],64)

    def test_music_buffer_preference_is_bounded_and_defaults_safely(self):
        for value,expected in [(32,32),(64,64),(128,128),(999,128),('32',128),(True,128)]:
            with patch.object(audio.Path,'read_text',return_value=json.dumps({'music_quantum':value})):
                self.assertEqual(audio.music_quantum(),expected)
        with patch.object(audio.Path,'read_text',return_value='broken'):
            self.assertEqual(audio.music_quantum(),128)

    def test_status_follows_card_index_without_writing(self):
        result = audio.scarlett()
        self.assertEqual([{k: g[k] for k in ('value', 'min', 'max')} for g in result['gains']], [{'value': 25, 'min': 0, 'max': 70}] * 2)
        self.assertTrue(all(c[:4] == ('amixer', '-c', '7', 'cget') for c in self.calls))

    def test_input_modes_are_reported_read_only(self):
        result = audio.scarlett()
        self.assertEqual([(g['inst'], g['air'], g['safe']) for g in result['gains']], [(False, 'Presence + Drive', False), (True, '', False)])
        self.assertTrue(result['phantom'])
        self.assertTrue(all(c[3] == 'cget' for c in self.calls))

    def test_invalid_channel_or_gain_never_writes(self):
        for channel, gain in ((0, 25), (3, 25), (1, -1), (2, 71)):
            with self.assertRaises(ValueError):
                audio.scarlett(channel, gain)
        self.assertEqual(self.calls, [])

    def test_write_only_touches_requested_input_gain(self):
        audio.scarlett(2, 30)
        self.assertEqual(self.calls[0], ('amixer', '-c', '7', 'cset', 'name=Line In 2 Gain Capture Volume', '30'))
        self.assertEqual(sum(c[3] == 'cset' for c in self.calls), 1)

    def test_disconnected_card_never_writes(self):
        with patch.object(audio.Path, 'read_text', return_value='0 [NVidia ]: HDA-Intel - HDA NVidia\n'):
            with self.assertRaisesRegex(ValueError, 'not connected'):
                audio.scarlett(1, 25)
        self.assertEqual(self.calls, [])

if __name__ == '__main__':
    unittest.main()
