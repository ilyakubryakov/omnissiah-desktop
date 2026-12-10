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
import zipfile

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / 'desktop'
sys.path.insert(0, str(DESKTOP / 'lib'))

import oninix_dictation as dictation
import oninix_files as files_mod
import oninix_shelf as shelf

def load_bin(name):
    loader = importlib.machinery.SourceFileLoader(name.replace('-', '_'), str(DESKTOP / 'bin' / name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module

briefing = load_bin('oninix-briefing')
doctor_fix = load_bin('oninix-doctor-fix')

class ShelfUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = Path(self.tmp.name) / 'runtime'
        self.state = Path(self.tmp.name) / 'state'
        self.home = Path(self.tmp.name) / 'home'
        self.runtime.mkdir()
        self.state.mkdir()
        self.home.mkdir()
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.runtime),
                                     XDG_STATE_HOME=str(self.state), HOME=str(self.home),
                                     ONINIX_SHELF_NOTIFY='0'))

    def test_preview_zip_dedupe_and_sensitive_guards(self):
        src1 = self.home / 'notes.txt'
        src1.write_text('hello world\n')
        sub = self.home / 'sub'
        sub.mkdir()
        src2 = sub / 'notes.txt'
        src2.write_text('second copy\n')

        added = shelf.add_paths([str(src1), str(src2)])
        ids = [row['id'] for row in added]

        preview = shelf.preview_item(ids[0])['preview']
        self.assertEqual(preview['text'], 'hello world\n')
        self.assertFalse(preview['truncated'])
        self.assertIsNone(preview['blocked'])

        zipped = shelf.zip_items(ids, name='bundle')
        self.assertEqual(zipped['count'], 2)
        with zipfile.ZipFile(zipped['item']['path'], 'r') as zf:
            names = sorted(zf.namelist())
        self.assertEqual(names, ['notes (2).txt', 'notes.txt'])

        secret = shelf.add_text(b'api_key=demo-secret-value\n', name='secret.txt')
        self.assertTrue(secret['sensitive'])
        blocked_preview = shelf.preview_item(secret['id'])['preview']
        self.assertEqual(blocked_preview['blocked'], 'sensitive')
        self.assertIsNone(blocked_preview['text'])
        with self.assertRaises(shelf.NeedsConfirm):
            shelf.guard([{'sensitive': True}], 'send-agent', False)

    def test_downloads_watch_toggle(self):
        self.assertFalse(shelf.downloads_watch('status')['enabled'])
        self.assertTrue(shelf.downloads_watch('on')['enabled'])
        self.assertTrue(shelf.listing()['downloads_watch'])
        self.assertFalse(shelf.downloads_watch('off')['enabled'])
        self.assertFalse(shelf.listing()['downloads_watch'])

    def test_copy_path_marks_sensitive(self):
        secret = shelf.add_text(b'Bearer demo-token-123\n', name='tok.txt')
        with patch.object(shelf.subprocess, 'run') as run:
            result = shelf.copy_path([secret['id']])
        self.assertEqual(result['copied'], [secret['id']])
        self.assertIn('--sensitive', run.call_args.args[0])

    def test_optimize_forces_explicit_imagemagick_input_coder(self):
        src = self.home / 'sample.png'
        src.write_bytes(b'\x89PNG\r\n\x1a\nfake')
        added = shelf.add_paths([str(src)])
        item_id = added[0]['id']
        seen_cmd = []

        def fake_run(cmd, **kwargs):
            seen_cmd.extend(cmd)
            Path(cmd[-1]).write_bytes(b'\x89PNG\r\n\x1a\nopt')
            return subprocess.CompletedProcess(cmd, 0, b'', b'')

        with patch.object(shelf, 'tool', return_value='magick'), \
                patch.object(shelf, 'run', side_effect=fake_run), \
                patch.object(shelf, 'notify'):
            shelf.optimize(item_id, max_dim=1024)
        self.assertTrue(seen_cmd[1].startswith('png:'), seen_cmd)

class FilesDictationBriefingDoctorTests(unittest.TestCase):
    def test_locked_atomic_update_and_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'state.json'
            files_mod.locked_atomic_write(target, '{"count": 1}\n', mode=0o600)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            updated = files_mod.locked_atomic_update(target, lambda d: {'count': d['count'] + 1}, default={'count': 0})
            self.assertEqual(updated, {'count': 2})
            self.assertEqual(json.loads(target.read_text()), {'count': 2})

    def test_dictation_status_exposes_seq_and_boot(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(dictation, 'STATE', Path(tmp) / 'state'), \
                patch.object(dictation, 'RUNTIME', Path(tmp) / 'runtime'):
            dictation.STATE.mkdir()
            dictation.RUNTIME.mkdir()
            with patch.object(dictation.speech, 'devices', return_value=[]):
                manager = dictation.Dictation()
                snap = manager.status()
                self.assertIn('seq', snap)
                self.assertIn('boot', snap)
                self.assertEqual(snap['phase'], 'idle')

    def test_briefing_google_usage_parses_agy_json(self):
        payload = {
            'status': 'SUCCESS',
            'command': {'data': {'groups': [{
                'name': 'Gemini Models',
                'buckets': [
                    {'id': 'g-week', 'window': 'weekly', 'remaining_fraction': 0.8, 'reset_time': '2026-12-17T00:00:00Z'},
                    {'id': 'g-5h', 'window': '5h', 'remaining_fraction': 1.0, 'reset_time': None},
                ],
            }]}},
        }
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, XDG_CACHE_HOME=tmp), \
                patch.object(briefing.shutil, 'which', return_value='/usr/bin/agy'), \
                patch.object(briefing.subprocess, 'run',
                             return_value=subprocess.CompletedProcess([], 0, json.dumps(payload), '')):
            result = briefing.google_usage()
        self.assertEqual([w['id'] for w in result['windows']], ['g-5h', 'g-week'])
        self.assertTrue(result['windows'][0]['unused'])
        self.assertEqual(result['windows'][1]['usedPercent'], 20.0)

    def test_doctor_fix_single_shell_repairable_units(self):
        self.assertNotIn('oninix-wallpaper.service', doctor_fix.REPAIRABLE)
        self.assertIn('oninix-panel.service', doctor_fix.REPAIRABLE)
        self.assertIn('oninix-vram-guard.service', doctor_fix.REPAIRABLE)

if __name__ == '__main__':
    unittest.main()
