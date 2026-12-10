import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'desktop/lib'))

import oninix_vram_guard as vg

def sample(gpu='ok', free=4000, loaded=False, err=False, locked=False):
    return vg.Sample(gpu, free, loaded, err, locked)

class VramGuardTests(unittest.TestCase):
    def test_parse_config_defaults_and_validation(self):
        cfg, err = vg.parse_config('{}')
        self.assertIsNone(err)
        self.assertEqual(cfg, vg.DEFAULTS)

        cfg, err = vg.parse_config(json.dumps({'evict_below_mib': 800, 'evict_now_below_mib': 200, 'enabled': False}))
        self.assertIsNone(err)
        self.assertEqual(cfg['evict_below_mib'], 800)
        self.assertFalse(cfg['enabled'])

        for bad in ('[]', '{"enabled": "yes"}', '{"evict_below_mib": 0}',
                    '{"evict_below_mib": 200, "evict_now_below_mib": 400}'):
            cfg, err = vg.parse_config(bad)
            self.assertIsNotNone(err)
            self.assertEqual(cfg, vg.DEFAULTS)

    def test_gentle_and_immediate_eviction_with_cooldown(self):
        state = vg.new_state()
        cfg = dict(vg.DEFAULTS)
        self.assertEqual(vg.step(state, sample(free=500, loaded=True), 10.0, cfg), [])
        self.assertEqual(vg.step(state, sample(free=500, loaded=True), 12.0, cfg), [])
        actions = vg.step(state, sample(free=500, loaded=True), 14.0, cfg)
        self.assertEqual([a[0] for a in actions], ['evict', 'notify'])
        self.assertEqual(vg.step(state, sample(free=100, loaded=True), 20.0, cfg), [])
        actions = vg.step(state, sample(free=100, loaded=True), 80.0, cfg)
        self.assertEqual([a[0] for a in actions], ['evict', 'notify'])

    def test_damaged_panel_recovery_respects_lock_and_rate_limit(self):
        state = vg.new_state()
        cfg = dict(vg.DEFAULTS, restarts_per_window=1, window_s=600)
        actions = vg.step(state, sample(free=2000, err=True, locked=True), 10.0, cfg)
        self.assertEqual(actions, [('log', 'panel graphics errors seen: panel marked damaged')])
        self.assertEqual(vg.step(state, sample(free=2000, locked=True), 12.0, cfg), [])
        self.assertEqual(vg.step(state, sample(free=2000, locked=True), 14.0, cfg), [])
        actions = vg.step(state, sample(free=2000, locked=False), 16.0, cfg)
        self.assertEqual(actions, [('restart_panel',)])

        vg.step(state, sample(free=2000, err=True), 20.0, cfg)
        vg.step(state, sample(free=2000), 22.0, cfg)
        actions = vg.step(state, sample(free=2000), 24.0, cfg)
        self.assertEqual(actions[0][0], 'notify')
        self.assertEqual(actions[0][1], 'critical')

    def test_unknown_gpu_never_triggers_eviction_or_restart(self):
        state = vg.new_state()
        cfg = dict(vg.DEFAULTS)
        for t in range(10):
            actions = vg.step(state, sample(gpu='error', free=None, loaded=True), float(t * 2), cfg)
            self.assertEqual(actions, [])

    def test_can_load_decisions(self):
        self.assertEqual(vg.can_load(2048, 1536, 'ok', 8000, False, True)[0], 1)
        self.assertEqual(vg.can_load(2048, 1536, 'ok', 1000, True, False)[0], 0)
        self.assertEqual(vg.can_load(2048, 1536, 'unknown', None, False, False)[0], 2)
        self.assertEqual(vg.can_load(2048, 1536, 'ok', 4000, False, False)[0], 0)
        self.assertEqual(vg.can_load(2048, 1536, 'ok', 3000, False, False)[0], 1)

    def test_ollama_query_and_unload(self):
        ps_payload = json.dumps({'models': [{'name': 'demo-model:latest', 'size_vram': 4096},
                                            {'name': 'cpu-only', 'size_vram': 0}]}).encode()
        calls = []

        def fake_http(url, data=None, timeout=0.5):
            calls.append((url, data))
            if url.endswith('/api/ps'):
                return ps_payload
            return b'{"done":true}'

        with patch.object(vg, '_http', side_effect=fake_http):
            self.assertEqual(vg.ollama_models(), ['demo-model:latest'])
            self.assertTrue(vg.model_loaded())
            summary = vg.unload_models()
        self.assertIn('ollama:demo-model:latest', summary)
        unload_calls = [c for c in calls if c[0].endswith('/api/generate')]
        self.assertEqual(len(unload_calls), 1)
        self.assertEqual(json.loads(unload_calls[0][1]), {'model': 'demo-model:latest', 'keep_alive': 0})

    def test_journal_watcher_and_runtime_flags(self):
        watcher = vg.JournalWatcher()
        watcher.record(json.dumps({'MESSAGE': 'Failed to create graphics context', '__MONOTONIC_TIMESTAMP': '15000000'}))
        self.assertFalse(watcher.take(20.0))
        watcher.record(json.dumps({'MESSAGE': 'eglSwapBuffers failed with 0x3003', '__MONOTONIC_TIMESTAMP': '25000000'}))
        self.assertTrue(watcher.take(20.0))
        self.assertFalse(watcher.take(20.0))

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, XDG_RUNTIME_DIR=tmp):
            d = Path(tmp) / 'oninix-desktop'
            d.mkdir()
            self.assertFalse(vg.is_locked())
            self.assertFalse(vg.game_mode_on())
            (d / 'locked').write_text('1\n')
            (d / 'mode.json').write_text(json.dumps({'name': 'game'}))
            self.assertTrue(vg.is_locked())
            self.assertTrue(vg.game_mode_on())

    def test_gpu_measure_prefers_relevant_gpus_and_rejects_unreadable_rows(self):
        gpu_out = vg.subprocess.CompletedProcess([], 0, 'GPU-A, 24576, 18000\nGPU-B, 8192, 220\n', '')
        comp_out = vg.subprocess.CompletedProcess(
            [], 0, 'GPU-A, /nix/store/abc-ollama/bin/ollama runner --model /var/lib/ollama/blobs/sha256-123 --port 42000\n', '')
        with patch.object(vg.subprocess, 'run', side_effect=[gpu_out, comp_out]):
            self.assertEqual(vg.gpu_measure(), ('ok', 18000))

        bad_out = vg.subprocess.CompletedProcess([], 0, 'GPU-A, 24576, [N/A]\nGPU-B, 8192, 4000\n', '')
        with patch.object(vg.subprocess, 'run', return_value=bad_out):
            self.assertEqual(vg.gpu_measure(), ('unknown', None))

if __name__ == '__main__':
    unittest.main()
