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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'desktop/lib'))

def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module

sc = load('oninix_charge', ROOT / 'desktop/lib/oninix_charge.py')
helper = load('oninix_charge_helper', ROOT / 'nix/scripts/oninix-charge-helper.py')

HP_CHOICES = 'Maximize Battery Health Management;Let HP Manage My Battery Health;Minimize Battery Health Management'

def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)

class Tree(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.attrs = self.root / 'fw'
        self.ps = self.root / 'ps'
        self.net = self.root / 'net'
        self.state = self.root / 'state'
        self.patches = [
            patch.object(sc, 'ATTRIBUTES', self.attrs), patch.object(sc, 'POWER_SUPPLY', self.ps),
            patch.object(sc, 'NET', self.net), patch.object(sc, 'STATE_DIR', self.state),
            patch.object(sc, 'BACKLIGHT', self.root / 'bl'), patch.object(sc, 'EPP', self.root / 'epp'),
            patch.object(sc, 'FRAMEWORK_TOOL', self.root / 'no-framework-tool'),
            patch.object(helper, 'ATTRIBUTES', str(self.attrs)), patch.object(helper, 'POWER_SUPPLY', str(self.ps)),
            patch.object(helper, 'NET', str(self.net)),
            patch.object(helper, 'FRAMEWORK_TOOL', str(self.root / 'no-framework-tool')),
        ]
        for p in self.patches:
            p.start()
        self.battery(percent=70, status='Discharging', energy=40_000_000, power=6_000_000, ac=0)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def battery(self, percent, status, energy, power, ac):
        bat = self.ps / 'BAT0'
        for name, value in {'type': 'Battery', 'capacity': percent, 'status': status, 'energy_now': energy,
                            'energy_full': 52_827_000, 'energy_full_design': 62_010_000,
                            'power_now': power, 'voltage_now': 12_877_000, 'cycle_count': 80}.items():
            put(bat / name, '%s\n' % value)
        put(self.ps / 'AC' / 'type', 'Mains\n')
        put(self.ps / 'AC' / 'online', '%d\n' % ac)

    def hp(self, value='Let HP Manage My Battery Health', admin='0', pending='0'):
        base = self.attrs / 'hp-bioscfg'
        attr = base / 'attributes' / 'Battery Health Manager'
        put(attr / 'current_value', value + '\n')
        put(attr / 'possible_values', HP_CHOICES + '\n')
        put(base / 'attributes' / 'pending_reboot', pending + '\n')
        for name, role, enabled in (('Setup Password', 'bios-admin', admin), ('Power-On Password', 'power-on', '1'),
                                    ('SPM', 'enhanced-bios-auth', '0')):
            put(base / 'authentication' / name / 'role', role + '\n')
            put(base / 'authentication' / name / 'is_enabled', enabled + '\n')
        return attr

class HelperTest(Tree):
    def run_helper(self, *argv):
        out, err = [], []
        with patch('sys.stdout.write', out.append), patch('sys.stderr.write', err.append):
            code = helper.main(list(argv))
        return code, ''.join(out), ''.join(err)

    def test_set_mode_writes_only_known_value(self):
        attr = self.hp()
        code, out, _ = self.run_helper('set-mode', 'Maximize Battery Health Management')
        self.assertEqual(code, 0)
        self.assertEqual((attr / 'current_value').read_text().strip(), 'Maximize Battery Health Management')
        result = json.loads(out)
        self.assertEqual(result['previous'], 'Let HP Manage My Battery Health')
        self.assertFalse(result['pending_reboot'])
        code, _, err = self.run_helper('set-mode', 'Disable')
        self.assertEqual(code, 2)
        self.assertIn('not one of', err)

    def test_set_mode_refused_with_admin_password(self):
        attr = self.hp(admin='1')
        code, _, err = self.run_helper('set-mode', 'Maximize Battery Health Management')
        self.assertEqual(code, 2)
        self.assertIn('password', err)
        self.assertEqual((attr / 'current_value').read_text().strip(), 'Let HP Manage My Battery Health')

    def test_power_on_password_does_not_block(self):
        self.hp()
        self.assertEqual(self.run_helper('set-mode', 'Minimize Battery Health Management')[0], 0)

    def test_pending_reboot_reported(self):
        self.hp(pending='1')
        code, out, _ = self.run_helper('set-mode', 'Maximize Battery Health Management')
        self.assertTrue(json.loads(out)['pending_reboot'])

    def test_threshold_range_and_write(self):
        put(self.ps / 'BAT0' / 'charge_control_end_threshold', '')
        for bad in ('59', '101', '80; rm', '-1', 'abc'):
            self.assertEqual(self.run_helper('set-threshold', bad)[0], 2, bad)
        self.assertEqual(self.run_helper('set-threshold', '80')[0], 0)
        self.assertEqual((self.ps / 'BAT0' / 'charge_control_end_threshold').read_text(), '80')

    def test_threshold_absent(self):
        self.assertEqual(self.run_helper('set-threshold', '80')[0], 2)

    def test_framework_tool_gets_only_a_validated_limit(self):
        tool = self.root / 'framework_tool'
        put(tool, '#!/bin/sh\n')
        tool.chmod(0o755)
        calls = []
        with patch.object(helper, 'FRAMEWORK_TOOL', str(tool)), patch.object(
                helper.subprocess, 'run',
                lambda argv, **kw: calls.append(argv) or subprocess.CompletedProcess(argv, 0, '', '')):
            for bad in ('59', '101', '80 --flash', '8O', ''):
                self.assertEqual(self.run_helper('set-threshold', bad)[0], 2, bad)
            code, out, _ = self.run_helper('set-threshold', '085')
        self.assertEqual(code, 0)
        self.assertEqual(calls, [[str(tool), '--charge-limit', '85']])
        self.assertEqual(json.loads(out)['backend'], 'framework_tool')

    def test_get_threshold_is_read_only(self):
        tool = self.root / 'framework_tool'
        put(tool, '#!/bin/sh\n')
        tool.chmod(0o755)
        calls = []
        with patch.object(helper, 'FRAMEWORK_TOOL', str(tool)), patch.object(
                helper.subprocess, 'run',
                lambda argv, **kw: calls.append(argv) or subprocess.CompletedProcess(argv, 0, 'Charge limit: 80%\n', '')):
            code, out, _ = self.run_helper('get-threshold')
            self.assertEqual(self.run_helper('get-threshold', '90')[0], 2)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['value'], 80)
        self.assertEqual(calls, [[str(tool), '--charge-limit']])
        put(self.ps / 'BAT0' / 'charge_control_end_threshold', '85\n')
        self.assertEqual(json.loads(self.run_helper('get-threshold')[1])['value'], 85)

    def test_wifi_uses_iw_per_interface(self):
        (self.net / 'wlp0s20f3' / 'wireless').mkdir(parents=True)
        (self.net / 'eth0').mkdir(parents=True)
        calls = []
        with patch.object(helper, 'IW', '/fake/iw'), patch.object(
                helper.subprocess, 'run',
                lambda argv, **kw: calls.append(argv) or subprocess.CompletedProcess(argv, 0, '', '')):
            code, out, _ = self.run_helper('wifi-powersave', 'off')
        self.assertEqual(code, 0)
        self.assertEqual(calls, [['/fake/iw', 'dev', 'wlp0s20f3', 'set', 'power_save', 'off']])
        self.assertEqual(self.run_helper('wifi-powersave', 'maybe')[0], 2)

    def test_usage(self):
        self.assertEqual(self.run_helper()[0], 2)
        self.assertEqual(self.run_helper('set-mode')[0], 2)

class LibTest(Tree):
    def fake_helper(self, attr=None, pending=False):
        calls = []

        def run(argv, **kw):
            calls.append(argv)
            self.assertEqual(argv[:2], sc.HELPER)
            out, err = [], []
            if attr is not None and pending:
                put(self.attrs / 'hp-bioscfg' / 'attributes' / 'pending_reboot', '1\n')
            with patch('sys.stdout.write', out.append), patch('sys.stderr.write', err.append):
                code = helper.main(argv[2:])
            return subprocess.CompletedProcess(argv, code, ''.join(out), ''.join(err))
        return calls, run

    def with_helper(self, run):
        return [patch.object(sc.subprocess, 'run', run),
                patch.object(sc, 'Path', lambda p: Path(p) if p != sc.HELPER[-1] else Path(__file__))]

    def test_hp_read(self):
        self.hp(value='Maximize Battery Health Management')
        info = sc.read()
        self.assertEqual((info['kind'], info['backend'], info['limit'], info['limited']),
                         ('bios-mode', 'hp-bioscfg', 80, True))
        self.assertTrue(info['writable'] and info['once'])

    def test_hp_password_blocks_writes(self):
        self.hp(admin='1')
        info = sc.read()
        self.assertFalse(info['writable'])
        self.assertFalse(info['once'])
        with self.assertRaises(sc.ChargeError):
            sc.set_limit(True, dry_run=True)

    def test_nothing_supported(self):
        info = sc.read()
        self.assertFalse(info['supported'])
        with self.assertRaises(sc.ChargeError):
            sc.set_limit(True)

    def test_dry_run_returns_command(self):
        self.hp()
        with patch.dict(os.environ, {'ONINIX_CHARGE_DRY_RUN': '1'}):
            result = sc.set_limit(True)
        self.assertEqual(result['command'], sc.HELPER + ['set-mode', 'Maximize Battery Health Management'])
        self.assertEqual(sc.wifi_powersave(True, dry_run=True)['command'], sc.HELPER + ['wifi-powersave', 'on'])

    def test_threshold_backend(self):
        put(self.ps / 'BAT0' / 'charge_control_end_threshold', '100\n')
        info = sc.read()
        self.assertEqual((info['kind'], info['limit'], info['limited']), ('threshold', 100, False))
        self.assertEqual(sc.set_limit(True, dry_run=True)['command'][-2:], ['set-threshold', '80'])
        with self.assertRaises(sc.ChargeError):
            sc.set('threshold', 30, dry_run=True)

    def test_hp_top_up_cycle(self):
        attr = self.hp(value='Maximize Battery Health Management')
        self.battery(percent=79, status='Not charging', energy=41_000_000, power=0, ac=1)
        calls, run = self.fake_helper()
        patches = self.with_helper(run)
        for p in patches:
            p.start()
        try:
            started = sc.top_up_start(now=1000)
            self.assertTrue(started['ok'])
            self.assertEqual((attr / 'current_value').read_text().strip(), 'Minimize Battery Health Management')
            self.assertEqual(sc.read()['top_up']['restore'], 'Maximize Battery Health Management')
            self.battery(percent=90, status='Charging', energy=47_000_000, power=20_000_000, ac=1)
            self.assertTrue(sc.top_up_tick(now=2000)['active'])
            self.battery(percent=100, status='Full', energy=52_800_000, power=0, ac=1)
            done = sc.top_up_tick(now=3000)
            self.assertEqual((done['restored'], done['reason']), ('Maximize Battery Health Management', 'full'))
            self.assertEqual((attr / 'current_value').read_text().strip(), 'Maximize Battery Health Management')
            self.assertIsNone(sc.read()['top_up'])
            self.assertIsNone(sc.top_up_tick(now=4000))
        finally:
            for p in patches:
                p.stop()
        self.assertEqual([c[2] for c in calls], ['set-mode', 'set-mode'])

    def test_top_up_unplugged_and_expired(self):
        self.hp(value='Maximize Battery Health Management')
        _, run = self.fake_helper()
        patches = self.with_helper(run)
        for p in patches:
            p.start()
        try:
            sc.top_up_start(now=0)
            self.assertTrue(sc.top_up_tick({'percent': 60, 'status': 'Discharging', 'ac': False}, now=10)['active'])
            self.assertEqual(sc.top_up_tick({'percent': 60, 'ac': False}, now=sc.TOP_UP_HOURS * 3600)['reason'],
                             'expired')
            sc.top_up_start(now=0)
            sc.top_up_tick({'percent': 70, 'status': 'Charging', 'ac': True}, now=10)
            self.assertEqual(sc.top_up_tick({'percent': 75, 'ac': False}, now=20)['reason'], 'unplugged')
        finally:
            for p in patches:
                p.stop()

    def test_top_up_saves_restore_record_before_the_write(self):
        attr = self.hp(value='Maximize Battery Health Management')
        calls, run = self.fake_helper()
        seen = []

        def spy(argv, **kw):
            seen.append(json.loads(sc._state_file().read_text()).get('top_up'))
            return run(argv, **kw)
        patches = self.with_helper(spy)
        for p in patches:
            p.start()
        try:
            sc.top_up_start(now=0)
        finally:
            for p in patches:
                p.stop()
        self.assertEqual(seen[0]['restore'], 'Maximize Battery Health Management')
        self.assertEqual(seen[0]['wrote'], 'Minimize Battery Health Management')
        self.assertEqual((attr / 'current_value').read_text().strip(), 'Minimize Battery Health Management')

    def test_top_up_failed_write_leaves_no_record(self):
        self.hp(value='Maximize Battery Health Management')

        def refuse(argv, **kw):
            return subprocess.CompletedProcess(argv, 2, '', '{"error": "Not authorized"}')
        patches = self.with_helper(refuse)
        for p in patches:
            p.start()
        try:
            with self.assertRaises(sc.ChargeError):
                sc.top_up_start(now=0)
        finally:
            for p in patches:
                p.stop()
        self.assertIsNone(sc.read()['top_up'])

    def test_top_up_end_keeps_a_limit_the_owner_changed(self):
        attr = self.hp(value='Maximize Battery Health Management')
        calls, run = self.fake_helper()
        patches = self.with_helper(run)
        for p in patches:
            p.start()
        try:
            sc.top_up_start(now=0)
            put(attr / 'current_value', 'Let HP Manage My Battery Health\n')
            done = sc.top_up_tick({'percent': 100, 'status': 'Full', 'ac': True}, now=10)
        finally:
            for p in patches:
                p.stop()
        self.assertEqual((done['restored'], done['reason']), (None, 'changed'))
        self.assertEqual((attr / 'current_value').read_text().strip(), 'Let HP Manage My Battery Health')
        self.assertIsNone(sc.read()['top_up'])
        self.assertEqual(len(calls), 1)

    def test_set_limit_failure_keeps_the_top_up_restore(self):
        self.hp(value='Maximize Battery Health Management')
        _, run = self.fake_helper()
        patches = self.with_helper(run)
        for p in patches:
            p.start()
        try:
            sc.top_up_start(now=0)
        finally:
            for p in patches:
                p.stop()

        def refuse(argv, **kw):
            return subprocess.CompletedProcess(argv, 2, '', '{"error": "Not authorized"}')
        patches = self.with_helper(refuse)
        for p in patches:
            p.start()
        try:
            with self.assertRaises(sc.ChargeError):
                sc.set_limit(True)
        finally:
            for p in patches:
                p.stop()
        self.assertEqual(sc.read()['top_up']['restore'], 'Maximize Battery Health Management')
        _, run = self.fake_helper()
        patches = self.with_helper(run)
        for p in patches:
            p.start()
        try:
            sc.set_limit(False)
        finally:
            for p in patches:
                p.stop()
        self.assertIsNone(sc.read()['top_up'])

    def test_usb_pd_charger_is_ac(self):
        put(self.ps / 'AC' / 'type', 'Mains\n')
        put(self.ps / 'AC' / 'online', '0\n')
        put(self.ps / 'ucsi' / 'type', 'USB\n')
        put(self.ps / 'ucsi' / 'online', '1\n')
        self.assertTrue(sc.ac_online())
        put(self.ps / 'ucsi' / 'online', '2\n')
        self.assertTrue(sc.ac_online())
        put(self.ps / 'ucsi' / 'scope', 'Device\n')
        self.assertFalse(sc.ac_online())

    def test_failed_rollback_keeps_the_record(self):
        attr = self.hp(value='Maximize Battery Health Management')
        _, run = self.fake_helper(attr=True, pending=True)
        writes = []

        def flaky(argv, **kw):
            writes.append(argv[-1])
            if len(writes) == 2:
                return subprocess.CompletedProcess(argv, 2, '', '{"error": "Not authorized"}')
            return run(argv, **kw)
        patches = self.with_helper(flaky)
        for p in patches:
            p.start()
        try:
            with self.assertRaises(sc.ChargeError) as raised:
                sc.top_up_start(now=0)
        finally:
            for p in patches:
                p.stop()
        self.assertIn('retried', str(raised.exception))
        top = sc.read()['top_up']
        self.assertEqual(top['restore'], 'Maximize Battery Health Management')

    def test_lock_serialises_start_and_tick(self):
        self.hp(value='Maximize Battery Health Management')
        import multiprocessing
        seen = []
        _, run = self.fake_helper()

        def blocking(argv, **kw):
            ctx = multiprocessing.get_context('fork')
            q = ctx.Queue()

            def probe(q):
                import fcntl as f
                with open(sc.STATE_DIR / 'charge.lock', 'w') as h:
                    try:
                        f.flock(h, f.LOCK_EX | f.LOCK_NB)
                        q.put('free')
                    except BlockingIOError:
                        q.put('held')
            proc = ctx.Process(target=probe, args=(q,))
            proc.start()
            proc.join(10)
            seen.append(q.get(timeout=5))
            return run(argv, **kw)
        patches = self.with_helper(blocking)
        for p in patches:
            p.start()
        try:
            sc.top_up_start(now=0)
        finally:
            for p in patches:
                p.stop()
        self.assertEqual(seen, ['held'])

    def test_unknown_framework_value_never_written(self):
        tool = self.root / 'framework_tool'
        put(tool, '')
        calls = []
        with patch.object(sc, 'FRAMEWORK_TOOL', tool), \
                patch.object(sc, '_helper', lambda args, dry_run=None: calls.append(args) or (
                    {'ok': True, 'value': None} if args == ['get-threshold'] else {'ok': True})):
            info = sc.read()
            self.assertEqual((info['backend'], info['value'], info['once']), ('framework_tool', None, False))
            with self.assertRaises(sc.ChargeError):
                sc.top_up_start(now=0)
            sc._save_state({'top_up': {'kind': 'threshold', 'restore': 80, 'wrote': 100, 'deadline': 10 ** 12}})
            done = sc.top_up_tick({'percent': 100, 'status': 'Full', 'ac': True}, now=1)
        self.assertEqual((done['reason'], done['restored']), ('unknown', None))
        self.assertIsNone(sc.read()['top_up'])
        self.assertEqual([c for c in calls if c[0] != 'get-threshold'], [])

    def test_framework_value_read_through_helper(self):
        tool = self.root / 'framework_tool'
        put(tool, '')
        with patch.object(sc, 'FRAMEWORK_TOOL', tool), \
                patch.object(sc, '_helper', lambda args, dry_run=None: {'ok': True, 'value': 80}):
            info = sc.read()
        self.assertEqual((info['value'], info['limited'], info['once']), (80, True, True))

    def test_top_up_undone_when_firmware_needs_reboot(self):
        attr = self.hp(value='Maximize Battery Health Management')
        _, run = self.fake_helper(attr=True, pending=True)
        patches = self.with_helper(run)
        for p in patches:
            p.start()
        try:
            with self.assertRaises(sc.ChargeError):
                sc.top_up_start(now=0)
        finally:
            for p in patches:
                p.stop()
        self.assertEqual((attr / 'current_value').read_text().strip(), 'Maximize Battery Health Management')
        info = sc.read()
        self.assertFalse(info['once'])
        self.assertIsNone(info['top_up'])

    def test_battery_reading_and_charge_units(self):
        bat = sc.battery()
        self.assertEqual((bat['percent'], bat['energy_wh'], bat['power_w'], bat['ac']), (70, 40.0, 6.0, False))
        for name in ('energy_now', 'energy_full', 'energy_full_design', 'power_now'):
            (self.ps / 'BAT0' / name).unlink()
        put(self.ps / 'BAT0' / 'charge_now', '3000000\n')
        put(self.ps / 'BAT0' / 'current_now', '500000\n')
        put(self.ps / 'BAT0' / 'voltage_now', '15000000\n')
        bat = sc.battery()
        self.assertEqual((bat['energy_wh'], bat['power_w']), (45.0, 7.5))

    def test_measure_appends_record(self):
        clock = [0.0]
        energy = [40_000_000]

        def sleep(seconds):
            clock[0] += seconds
            energy[0] -= int(6_000_000 * seconds / 3600)
            self.battery(percent=70, status='Discharging', energy=energy[0], power=6_000_000, ac=0)
        out = self.root / 'm.jsonl'
        with patch.object(sc, 'context', lambda: {'profile': 'power-saver', 'brightness': 40}):
            record = sc.measure(10, scenario='idle', sleep=sleep, clock=lambda: clock[0], out=out)
        self.assertAlmostEqual(record['watts'], 6.0, delta=0.05)
        self.assertEqual((record['watts_reported'], record['scenario'], record['profile']), (6.0, 'idle', 'power-saver'))
        self.assertEqual(json.loads(out.read_text().splitlines()[-1])['minutes'], 10.0)

    def test_measure_refuses_on_ac(self):
        self.battery(percent=100, status='Not charging', energy=52_000_000, power=0, ac=1)
        with self.assertRaises(sc.ChargeError):
            sc.measure(1, sleep=lambda s: None)

if __name__ == '__main__':
    unittest.main()
