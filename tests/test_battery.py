import importlib.machinery
import importlib.util
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'desktop/lib'))
import oninix_power as sp
import oninix_charge as sc

SCRIPT = REPO / 'desktop/bin/oninix-battery'
SPEC = importlib.util.spec_from_loader('oninix_battery', importlib.machinery.SourceFileLoader(
    'oninix_battery', str(SCRIPT)))
cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)

class UsageTest(unittest.TestCase):
    def test_usage_for_help_no_action_and_unknown_action(self):
        for arguments, status in ((['--help'], 0), ([], 2), (['unknown'], 2)):
            with self.subTest(arguments=arguments):
                result = subprocess.run([sys.executable, SCRIPT, *arguments], text=True, capture_output=True)
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertIn('status|history|sleep-report|limit|measure|idle|gate|daemon', result.stdout)
                self.assertEqual(result.stderr, '')

def prop(kind, value):
    return {'type': kind, 'data': value}

BAT_PROPS = {'Type': prop('u', 2), 'PowerSupply': prop('b', True), 'IsPresent': prop('b', True),
             'Percentage': prop('d', 64.0), 'State': prop('u', 2), 'Energy': prop('d', 33.8),
             'EnergyFull': prop('d', 52.827), 'EnergyFullDesign': prop('d', 62.01), 'EnergyRate': prop('d', 7.4),
             'TimeToEmpty': prop('x', 16400), 'TimeToFull': prop('x', 0), 'Capacity': prop('d', 85.19),
             'ChargeCycles': prop('i', 80)}

def fake_busctl(on_battery=True, devices=None, props=None):
    devices = devices if devices is not None else ['/org/freedesktop/UPower/devices/battery_BAT0',
                                                   '/org/freedesktop/UPower/devices/line_power_AC']

    def run(args, timeout=4):
        if args[:1] != ['busctl']:
            return None
        if 'EnumerateDevices' in args:
            return json.dumps({'type': 'ao', 'data': [devices]})
        if 'GetAll' in args and args[-1] == 'org.freedesktop.UPower':
            return json.dumps({'type': 'a{sv}', 'data': [{'OnBattery': prop('b', on_battery)}]})
        if 'GetAll' in args and 'battery_BAT0' in ' '.join(args):
            return json.dumps({'type': 'a{sv}', 'data': [props or BAT_PROPS]})
        return None
    return run

class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.paths = sp.Paths(state=self.root / 'state', runtime=self.root / 'run', sysfs=self.root / 'sys')
        for p in (patch.object(sc, 'STATE_DIR', self.root / 'charge'), patch.object(sc, 'ATTRIBUTES', self.root / 'fw'),
                  patch.object(sc, 'POWER_SUPPLY', self.root / 'ps'), patch.object(sc, 'NET', self.root / 'net'),
                  patch.object(sc, 'FRAMEWORK_TOOL', self.root / 'no-tool'),
                  patch.dict(os.environ, {'ONINIX_CHARGE_DRY_RUN': '1'})):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

class Readers(Temp):
    def test_upower_battery(self):
        with patch.object(sp, 'run', fake_busctl()):
            b = sp.read_upower()
        self.assertEqual(b['percent'], 64.0)
        self.assertEqual(b['state'], 'discharging')
        self.assertEqual(b['full_wh'], 52.83)
        self.assertEqual(b['design_wh'], 62.01)
        self.assertEqual(b['health_pct'], 85.2)
        self.assertEqual(b['cycles'], 80)
        self.assertEqual(b['time_to_empty_s'], 16400)
        self.assertIsNone(b['time_to_full_s'])
        self.assertTrue(b['on_battery'])

    def test_upower_without_battery_falls_back(self):
        with patch.object(sp, 'run', fake_busctl(devices=['/org/freedesktop/UPower/devices/line_power_AC'])):
            self.assertIsNone(sp.read_upower())
            self.assertIsNone(sp.read_battery(self.paths))

    def write_supply(self, name, **files):
        d = self.paths.sysfs / name
        d.mkdir(parents=True)
        for key, value in files.items():
            (d / key).write_text(str(value) + '\n')

    def test_sysfs_fallback(self):
        self.write_supply('AC', type='Mains', online=0)
        self.write_supply('hidpp_battery_0', type='Battery', scope='Device', capacity=50)
        self.write_supply('BAT0', type='Battery', status='Discharging', capacity=64, energy_now=33800000,
                          energy_full=52827000, energy_full_design=62010000, power_now=7400000, cycle_count=80)
        with patch.object(sp, 'run', lambda *a, **k: None):
            b = sp.read_battery(self.paths)
        self.assertEqual(b['source'], 'sysfs')
        self.assertEqual(b['percent'], 64.0)
        self.assertTrue(b['on_battery'])
        self.assertEqual(b['health_pct'], 85.2)
        self.assertAlmostEqual(b['time_to_empty_s'], int(33.8 / 7.4 * 3600), delta=1)
        self.assertFalse(sp.on_ac_now(self.paths))

    def test_sysfs_not_charging_on_ac(self):
        self.write_supply('AC', type='Mains', online=1)
        self.write_supply('BAT0', type='Battery', status='Not charging', capacity=80, energy_now=42000000,
                          energy_full=52827000, energy_full_design=62010000, power_now=0)
        b = sp.read_sysfs(self.paths)
        self.assertEqual(b['state'], 'pending-charge')
        self.assertFalse(b['on_battery'])
        self.assertTrue(sp.on_ac_now(self.paths))

    def test_usb_c_charger_counts_as_ac(self):
        self.write_supply('ucsi-source-psy-USBC000:001', type='USB', online=1)
        self.write_supply('hidpp_battery_0', type='Battery', scope='Device', capacity=50)
        self.write_supply('BAT0', type='Battery', status='Not charging', capacity=80, energy_now=42000000,
                          energy_full=52827000, energy_full_design=62010000, power_now=0)
        self.assertFalse(sp.read_sysfs(self.paths)['on_battery'])
        self.assertTrue(sp.on_ac_now(self.paths))

    def test_peripheral_usb_supply_is_not_the_charger(self):
        self.write_supply('AC', type='Mains', online=0)
        self.write_supply('phone', type='USB', scope='Device', online=1)
        self.write_supply('BAT0', type='Battery', status='Discharging', capacity=60, energy_now=30000000,
                          energy_full=52827000, energy_full_design=62010000, power_now=6000000)
        self.assertTrue(sp.read_sysfs(self.paths)['on_battery'])

    def test_usb_pd_online_2_is_ac(self):
        self.write_supply('ucsi', type='USB', online=2)
        self.write_supply('BAT0', type='Battery', status='Charging', capacity=50, energy_now=26000000,
                          energy_full=52827000, energy_full_design=62010000, power_now=30000000)
        self.assertFalse(sp.read_sysfs(self.paths)['on_battery'])

    def test_brightness_and_blur_parsing(self):
        with patch.object(sp, 'run', lambda args, timeout=4: 'intel_backlight,backlight,9600,50%,19200\n'):
            self.assertEqual(sp.get_brightness(), 50)
        with patch.object(sp, 'run', lambda args, timeout=4: '{"option": "decoration:blur:enabled", "bool": true, "set": true }'):
            self.assertTrue(sp.get_blur())
        with patch.object(sp, 'run', lambda args, timeout=4: None):
            self.assertIsNone(sp.get_brightness())
            self.assertIsNone(sp.get_blur())

    def test_screen_on_from_monitors_or_note(self):
        with patch.object(sp, 'run', lambda args, timeout=4: json.dumps([{'name': 'eDP-1', 'dpmsStatus': False}])):
            self.assertFalse(sp.screen_on(self.paths))
        self.paths.runtime.mkdir(parents=True)
        self.paths.screen.write_text('off')
        with patch.object(sp, 'run', lambda args, timeout=4: None):
            self.assertFalse(sp.screen_on(self.paths))

    def test_audio_streams(self):
        dump = [{'info': {'state': 'running', 'props': {'media.class': 'Stream/Input/Audio'}}},
                {'info': {'state': 'idle', 'props': {'media.class': 'Stream/Output/Audio'}}},
                {'info': None}, 'junk']
        with patch.object(sp, 'run', lambda args, timeout=4: json.dumps(dump)):
            self.assertEqual(sp.audio_streams_running(), (True, False))

    def test_charge_limit_from_oninix_charge(self):
        self.assertFalse(sp.charge_limit()['supported'])
        with patch.object(sc, 'read', lambda: {'supported': True, 'kind': 'bios-mode', 'value': 'x', 'limit': 80}):
            self.assertEqual(sp.charge_limit()['limit'], 80)

        def broken():
            raise OSError('boom')
        with patch.object(sc, 'read', broken):
            self.assertEqual(sp.charge_limit()['reason'], 'boom')

    def test_wifi_wanted(self):
        self.assertTrue(sp.wifi_powersave_wanted(True, 'normal'))
        self.assertFalse(sp.wifi_powersave_wanted(True, 'call'))
        self.assertFalse(sp.wifi_powersave_wanted(False, 'normal'))

def sample(t, percent, ac=False, screen=True, state=None, event=None):
    s = {'t': t, 'percent': percent, 'energy_wh': percent / 2, 'rate_w': 5.0, 'ac': ac, 'screen_on': screen,
         'state': state or ('charging' if ac else 'discharging')}
    if event:
        s['event'] = event
    return s

class History(Temp):
    def test_buckets_screen_and_usage(self):
        now = sp._hour_start(time.time()) + 1800
        h0 = sp._hour_start(now)
        samples = [sample(h0 - 3600, 90), sample(h0 - 3300, 88), sample(h0 - 3000, 86, screen=False),
                   sample(h0 - 600, 84, screen=False, event='suspend'),
                   sample(h0 + 600, 80, event='resume'), sample(h0 + 900, 79),
                   sample(h0 + 1200, 79, ac=True), sample(h0 + 1500, 82, ac=True)]
        h = sp.history(samples, now)
        last, prev = h['history'][-1], h['history'][-2]
        self.assertEqual(len(h['history']), 24)
        self.assertEqual(last['hour'], h0)
        self.assertEqual(prev['screen_on_s'], 600)
        self.assertEqual(prev['used_pct'], 6)
        self.assertEqual(prev['percent_end'], 84)
        self.assertEqual(last['used_pct'], 5)
        self.assertEqual(last['screen_on_s'], 900)
        self.assertTrue(last['charging'])
        self.assertFalse(prev['charging'])
        self.assertEqual(h['used_24h_pct'], 11)
        self.assertEqual(h['screen_on_24h_s'], 1500)

    def test_autumn_dst_hours_stay_distinct(self):
        old = os.environ.get('TZ')
        os.environ['TZ'] = 'Europe/Berlin'
        time.tzset()
        try:
            change = 1792890000
            self.assertEqual(sp._hour_start(change + 1800), change)
            self.assertEqual(sp._hour_start(change - 1800), change - 3600)
            now = change + 6 * 3600 + 60
            samples = [sample(t, 90, screen=True) for t in range(now - 26 * 3600, now, 300)]
            h = sp.history(samples, now)
            starts = [b['hour'] for b in h['history']]
            self.assertEqual([b - a for a, b in zip(starts, starts[1:])], [3600] * 23)
            labels = [b['label'] for b in h['history']]
            self.assertEqual(labels.count('02'), 2)
            self.assertEqual(h['screen_on_24h_s'], 23 * 3600 + 60 - 300)
        finally:
            if old is None:
                os.environ.pop('TZ', None)
            else:
                os.environ['TZ'] = old
            time.tzset()

    def test_append_rotates_old_lines(self):
        now = 2_000_000_000
        path = self.paths.samples
        sp.append_sample(path, sample(now - sp.KEEP_S - 7200, 50))
        sp.append_sample(path, sample(now - 100, 60))
        sp.append_sample(path, sample(now, 61))
        lines = path.read_text().splitlines()
        self.assertEqual([json.loads(l)['percent'] for l in lines], [60, 61])
        self.assertEqual(len(sp.load_samples(path, now)), 2)

class Sleep(Temp):
    def test_sleep_record_and_report(self):
        sp.sleep_begin(self.paths, {'energy_wh': 40.0, 'percent': 75.0, 'on_battery': True}, 1000)
        r = sp.sleep_end(self.paths, {'energy_wh': 38.0, 'percent': 71.0, 'on_battery': True}, 1000 + 8 * 3600)
        self.assertEqual(r['used_wh'], 2.0)
        self.assertEqual(r['wh_per_h'], 0.25)
        self.assertEqual(r['pct_per_h'], 0.5)
        self.assertFalse(r['ac'])
        self.assertFalse(self.paths.sleep_pending.exists())
        sp.sleep_begin(self.paths, {'energy_wh': 30.0, 'percent': 60.0, 'on_battery': True}, 50000)
        sp.sleep_end(self.paths, {'energy_wh': 45.0, 'percent': 85.0, 'on_battery': False}, 60000)
        report = sp.sleep_report(self.paths)
        self.assertEqual(len(report['records']), 2)
        self.assertEqual(report['summary'], {'sleeps': 1, 'hours': 8.0, 'wh_per_h': 0.25, 'pct_per_h': 0.5})
        self.assertIsNone(sp.sleep_end(self.paths, {'energy_wh': 1, 'percent': 1, 'on_battery': True}, 70000))

class FakeActs:
    def __init__(self, profile='balanced', brightness=80, blur=True):
        self.profile, self.brightness, self.blur, self.calls = profile, brightness, blur, []

    def get_profile(self):
        return self.profile

    def set_profile(self, name):
        self.calls.append(('profile', name))
        self.profile = name
        return True

    def get_brightness(self):
        return self.brightness

    def set_brightness(self, value):
        self.calls.append(('brightness', value))
        self.brightness = value
        return True

    def get_blur(self):
        return self.blur

    def set_blur(self, value):
        self.calls.append(('blur', value))
        self.blur = value
        return True

class PolicyTests(Temp):
    def policy(self, acts):
        return sp.Policy(self.paths, acts, now=lambda: 1234)

    def test_unplug_and_plug_back(self):
        acts = FakeActs(profile='performance', brightness=80)
        p = self.policy(acts)
        p.reconcile(False, 'normal', 'start')
        self.assertEqual(acts.calls, [])
        live = p.reconcile(True, 'normal')
        self.assertEqual((acts.profile, acts.brightness, acts.blur), ('power-saver', 50, False))
        self.assertTrue(live['policy_active'])
        self.assertEqual(live['since'], 1234)
        acts.brightness = 35
        p.reconcile(False, 'normal')
        self.assertEqual((acts.profile, acts.brightness, acts.blur), ('performance', 80, True))
        acts.brightness = 90
        p = self.policy(acts)
        p.reconcile(True, 'normal')
        self.assertEqual(acts.brightness, 35)
        p.reconcile(False, 'normal')
        self.assertEqual(acts.brightness, 90)

    def test_call_mode_wins_and_manual_profile_kept(self):
        acts = FakeActs()
        p = self.policy(acts)
        p.reconcile(False, 'normal', 'start')
        live = p.reconcile(True, 'call')
        self.assertEqual(acts.profile, 'balanced')
        self.assertTrue(live['call'])
        p.reconcile(True, 'normal', 'mode')
        self.assertEqual(acts.profile, 'power-saver')
        acts.profile = 'performance'
        self.assertTrue(p.profile_changed('normal')['manual_profile'])
        p.reconcile(True, 'call', 'mode')
        p.reconcile(True, 'normal', 'mode')
        self.assertEqual(acts.profile, 'performance')
        p.reconcile(False, 'normal')
        self.assertEqual(acts.profile, 'balanced')
        p.reconcile(True, 'normal')
        self.assertEqual(acts.profile, 'power-saver')

    def test_missed_profile_signal_counts_as_manual(self):
        acts = FakeActs()
        p = self.policy(acts)
        p.reconcile(True, 'normal', 'start')
        acts.profile = 'performance'
        p = self.policy(acts)
        live = p.reconcile(True, 'normal', 'start')
        self.assertEqual(acts.profile, 'performance')
        self.assertTrue(live['manual_profile'])

    def test_restart_on_battery_reapplies_blur_off(self):
        acts = FakeActs()
        p = self.policy(acts)
        p.reconcile(True, 'normal', 'start')
        acts.blur = True
        acts.calls.clear()
        self.policy(acts).reconcile(True, 'normal', 'start')
        self.assertEqual(acts.calls, [('blur', False)])

    def test_blur_off_before_unplug_stays_off(self):
        acts = FakeActs(blur=False)
        p = self.policy(acts)
        p.reconcile(False, 'normal', 'start')
        p.reconcile(True, 'normal')
        p.reconcile(False, 'normal')
        self.assertNotIn(('blur', True), acts.calls)

    def test_suspend_blockers(self):
        self.assertEqual(sp.suspend_blockers(self.paths, True, 'normal', (False, False)), [])
        self.assertEqual(sp.suspend_blockers(self.paths, True, 'call', (True, True)),
                         ['call mode', 'microphone in use', 'audio playing'])
        self.assertEqual(sp.suspend_blockers(self.paths, False, 'normal', (False, False)), ['on AC'])

class Cli(Temp):
    def test_idle_screen_off_only_on_battery(self):
        calls = []
        with patch.object(cli.sp, 'on_ac_now', lambda paths: True), \
                patch.object(cli.sp, 'run', lambda args, timeout=4: calls.append(args) or 'ok'):
            cli.idle(self.paths, 'screen-off')
            cli.idle(self.paths, 'screen-on')
            cli.idle(self.paths, 'suspend')
        self.assertEqual(calls, [])
        with patch.object(cli.sp, 'on_ac_now', lambda paths: False), \
                patch.object(cli.sp, 'run', lambda args, timeout=4: calls.append(args) or 'ok'):
            cli.idle(self.paths, 'screen-off')
            self.assertEqual(self.paths.screen.read_text(), 'off')
            cli.idle(self.paths, 'screen-on')
            self.assertEqual(self.paths.screen.read_text(), 'on')
        self.assertIn('disable', calls[0][-1])
        self.assertIn('enable', calls[1][-1])

    def test_ac_suspend_respects_playback_and_music(self):
        for playback, mode, expected in [(True, 'normal', 1), (False, 'music', 1), (False, 'normal', 0)]:
            with patch.object(cli, 'idle_audio', return_value=(False, playback)), \
                    patch.object(cli.sp, 'desktop_mode', return_value=mode), \
                    patch.object(cli.sp, 'screen_recording', return_value=False):
                self.assertEqual(cli.idle(self.paths, 'suspend-check'), expected)

    def test_idle_suspend_postponed_or_done(self):
        calls = []
        fake = lambda args, timeout=4: calls.append(args) or ''
        with patch.object(cli.sp, 'on_ac_now', lambda paths: False), patch.object(cli.sp, 'run', fake), \
                patch.object(cli.sp, 'audio_streams_running', lambda: (True, False)), \
                patch('sys.stderr'):
            cli.idle(self.paths, 'suspend')
        self.assertEqual(calls[0][0], 'systemd-run')
        self.assertTrue(any(a.startswith('--unit=oninix-idle-suspend-retry-') for a in calls[0]))
        calls.clear()
        with patch.object(cli.sp, 'on_ac_now', lambda paths: False), patch.object(cli.sp, 'run', fake), \
                patch.object(cli.sp, 'audio_streams_running', lambda: (False, False)), patch.object(cli, 'idle_guard_blocks', return_value=False):
            cli.idle(self.paths, 'suspend')
        self.assertEqual(calls, [['systemctl', 'suspend']])

    def test_resume_while_retry_is_created_cancels_it(self):
        calls = []

        def fake(args, timeout=4):
            calls.append(args)
            if args[0] == 'systemd-run':
                cli.idle(self.paths, 'resume')
            return ''
        with patch.object(cli.sp, 'on_ac_now', lambda paths: False), patch.object(cli.sp, 'run', fake), \
                patch.object(cli.sp, 'audio_streams_running', lambda: (True, False)), patch('sys.stderr'):
            cli.idle(self.paths, 'suspend')
        unit = next(a for a in calls[0] if a.startswith('--unit=')).split('=', 1)[1]
        self.assertEqual(calls[-1], ['systemctl', '--user', 'stop', unit + '.timer'])
        self.assertIn('--gen', calls[0])

    def test_stale_retry_never_suspends(self):
        calls = []
        fake = lambda args, timeout=4: calls.append(args) or ''
        with patch.object(cli.sp, 'on_ac_now', lambda paths: False), patch.object(cli.sp, 'run', fake), \
                patch.object(cli.sp, 'audio_streams_running', lambda: (False, False)), patch.object(cli, 'idle_guard_blocks', return_value=False):
            cli.bump_idle_generation(self.paths)
            cli.idle(self.paths, 'suspend', gen=0)
            self.assertEqual(calls, [])
            cli.note_screen(self.paths, 'on')
            cli.idle(self.paths, 'suspend', gen=1, screen_was_off=True)
            self.assertEqual(calls, [])
            cli.note_screen(self.paths, 'off')
            cli.idle(self.paths, 'suspend', gen=1, screen_was_off=True)
        self.assertEqual(calls, [['systemctl', 'suspend']])

    def test_activity_during_checks_cancels_the_suspend(self):
        calls = []

        def slow_streams():
            cli.idle(self.paths, 'resume')
            return (False, False)
        fake = lambda args, timeout=4: calls.append(args) or ''
        with patch.object(cli.sp, 'on_ac_now', lambda paths: False), patch.object(cli.sp, 'run', fake), \
                patch.object(cli.sp, 'audio_streams_running', slow_streams):
            cli.idle(self.paths, 'suspend')
            cli.idle(self.paths, 'suspend', gen=cli.idle_generation(self.paths) - 1)
        self.assertNotIn(['systemctl', 'suspend'], calls)

    def test_main_parses_retry_arguments(self):
        seen = []
        with patch.object(cli, 'idle', lambda *a: seen.append(a[1:]) or 0):
            cli.main(['idle', 'suspend', '--gen', '3', '--screen-off'])
            cli.main(['idle', 'resume'])
        self.assertEqual(seen, [('suspend', 3, True), ('resume', None, False)])

    def test_status_contract(self):
        now = time.time()
        sp.append_sample(self.paths.samples, sample(int(now) - 300, 70))
        sp.append_sample(self.paths.samples, sample(int(now), 69))
        sp.write_json(self.paths.live, {'policy_active': True, 'manual_profile': False, 'call': False})
        battery = {'percent': 69.0, 'state': 'discharging', 'energy_wh': 36.4, 'full_wh': 52.83, 'design_wh': 62.01,
                   'health_pct': 85.2, 'cycles': 80, 'rate_w': 6.1, 'time_to_empty_s': 21000,
                   'time_to_full_s': None, 'on_battery': True}
        with patch.object(cli.sp, 'read_battery', lambda paths: battery), \
                patch.object(cli.sp, 'get_profile', lambda: 'power-saver'):
            s = cli.status(self.paths, now)
        for key in ('percent', 'state', 'energy_wh', 'full_wh', 'design_wh', 'health_pct', 'cycles', 'rate_w',
                    'time_to_empty_s', 'time_to_full_s', 'on_battery', 'profile', 'policy_active', 'charge_limit',
                    'history', 'screen_on_24h_s', 'used_24h_pct'):
            self.assertIn(key, s)
        self.assertTrue(s['policy_active'])
        self.assertEqual(s['charge_limit']['supported'], False)
        self.assertEqual(len(s['history']), 24)
        self.assertEqual(s['used_24h_pct'], 1)
        json.dumps(s)

    def run_cli(self, args):
        with patch('builtins.print') as out:
            code = cli.main(args)
        return code, json.loads(out.call_args[0][0])

    def test_limit_commands(self):
        code, out = self.run_cli(['limit', 'status'])
        self.assertEqual((code, out['supported']), (0, False))
        code, out = self.run_cli(['limit', 'on'])
        self.assertEqual(code, 2)
        self.assertIn('error', out)
        code, out = self.run_cli(['limit', 'bogus'])
        self.assertEqual(code, 2)
        calls = []
        with patch.object(sc, 'set_limit', lambda on: calls.append(on) or {'ok': True, 'dry_run': True}), \
                patch.object(sc, 'top_up_start', lambda: {'ok': True}), \
                patch.object(sc, 'top_up_cancel', lambda: {'ok': False, 'error': 'busy'}):
            self.assertEqual(self.run_cli(['limit', 'off'])[0], 0)
            self.assertEqual(self.run_cli(['limit', 'once']), (0, {'ok': True}))
            self.assertEqual(self.run_cli(['limit', 'cancel'])[0], 2)
        self.assertEqual(calls, [False])

    def test_measure(self):
        got = {}

        def fake(minutes, scenario, note):
            got.update(minutes=minutes, scenario=scenario, note=note)
            return {'watts': 5.1}
        with patch.object(sc, 'measure', fake):
            code, out = self.run_cli(['measure', '--minutes', '5', '--scenario', 'idle', '--note', 'lid open'])
        self.assertEqual((code, out), (0, {'watts': 5.1}))
        self.assertEqual(got, {'minutes': 5.0, 'scenario': 'idle', 'note': 'lid open'})

        def on_ac(*a):
            raise sc.ChargeError('On AC power: unplug the charger to measure')
        with patch.object(sc, 'measure', on_ac):
            code, out = self.run_cli(['measure'])
        self.assertEqual(code, 2)
        self.assertIn('On AC', out['error'])
        self.assertEqual(self.run_cli(['measure', '--minutes'])[0], 2)

class DaemonEvents(Temp):
    def test_sleep_and_plug_signals(self):
        battery = {'percent': 80.0, 'state': 'discharging', 'energy_wh': 42.0, 'rate_w': 5.0, 'on_battery': True}
        acts = FakeActs()
        wifi_state = {'wlan0': False}
        wifi_calls, ticks = [], []

        def set_wifi(on, interface=None):
            wifi_calls.append(on)
            wifi_state['wlan0'] = on
            return {'ok': True, 'dry_run': True}
        with patch.object(cli.sp, 'read_battery', lambda paths: dict(battery)), \
                patch.object(cli.sp, 'screen_on', lambda paths: True), \
                patch.object(cli.sp, 'Actuators', lambda: acts), \
                patch.object(sc, 'wifi_powersave_state', lambda: dict(wifi_state)), \
                patch.object(sc, 'wifi_auto_context', lambda iface: {'tag': iface, 'be211': False}), patch.object(sc, 'wifi_powersave', set_wifi), \
                patch.object(sc, 'top_up_tick', lambda bat=None: ticks.append(1)), \
                patch('builtins.print'):
            d = cli.Daemon(self.paths)
            d.reconcile(battery, 'start')
            self.assertEqual(acts.profile, 'power-saver')
            self.assertTrue(sp.read_json(self.paths.live, {})['on_battery'])
            d.on_signal('login1', '/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (true,)')
            self.assertTrue(self.paths.sleep_pending.exists())
            battery['energy_wh'] = 41.0
            d.hold_delay_lock = lambda: None
            d.on_signal('login1', '/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (false,)')
            self.assertEqual(sp.sleep_report(self.paths)['records'][0]['used_wh'], 1.0)
            battery['on_battery'] = False
            d.on_signal('upower', "/org/freedesktop/UPower: org.freedesktop.DBus.Properties.PropertiesChanged "
                                  "('org.freedesktop.UPower', {'OnBattery': <false>}, @as [])")
            self.assertEqual(acts.profile, 'balanced')
            self.assertFalse(sp.read_json(self.paths.live, {})['on_battery'])
        self.assertEqual(wifi_calls, [True, False])
        self.assertEqual(len(ticks), 2)
        events = [json.loads(l).get('event') for l in self.paths.samples.read_text().splitlines()]
        self.assertEqual(events, ['suspend', 'resume', 'plug'])

    def test_call_mode_turns_wifi_power_save_off_and_failures_are_logged(self):
        battery = {'percent': 80.0, 'state': 'discharging', 'energy_wh': 42.0, 'rate_w': 5.0, 'on_battery': True}
        acts, calls = FakeActs(), []

        def broken(on, interface=None):
            calls.append(on)
            raise sc.ChargeError('oninix-charge-helper is not installed on this machine')
        with patch.object(cli.sp, 'read_battery', lambda paths: dict(battery)), \
                patch.object(cli.sp, 'screen_on', lambda paths: True), \
                patch.object(cli.sp, 'Actuators', lambda: acts), \
                patch.object(sc, 'wifi_powersave_state', lambda: {'wlan0': True}), \
                patch.object(sc, 'wifi_auto_context', lambda iface: {'tag': iface, 'be211': False}), patch.object(sc, 'wifi_powersave', broken), patch('sys.stderr'):
            d = cli.Daemon(self.paths)
            d.reconcile(battery, 'start')
            self.assertEqual(calls, [])
            sp.write_json(self.paths.mode, {'name': 'call'})
            d.on_files([(self.paths.mode.parent, 'mode.json')])
            self.assertEqual(calls, [False])
            self.assertTrue(sp.read_json(self.paths.live, {})['call'])
            self.assertEqual(acts.profile, 'balanced')

    def test_tick_catches_missed_plug_and_ticks_top_up(self):
        battery = {'percent': 80.0, 'state': 'discharging', 'energy_wh': 42.0, 'rate_w': 5.0, 'on_battery': True}
        acts, ticks = FakeActs(), []
        with patch.object(cli.sp, 'read_battery', lambda paths: dict(battery)), \
                patch.object(cli.sp, 'screen_on', lambda paths: True), \
                patch.object(cli.sp, 'Actuators', lambda: acts), \
                patch.object(sc, 'wifi_powersave_state', lambda: {}), \
                patch.object(sc, 'top_up_tick', lambda bat=None: ticks.append(1)):
            d = cli.Daemon(self.paths)
            d.reconcile(battery, 'start')
            d.tick()
            self.assertEqual(acts.profile, 'power-saver')
            battery['on_battery'] = False
            d.tick()
            self.assertEqual(acts.profile, 'balanced')
            self.assertFalse(sp.read_json(self.paths.live, {})['on_battery'])
        events = [json.loads(l).get('event') for l in self.paths.samples.read_text().splitlines()]
        self.assertEqual(events, [None, 'plug'])
        self.assertEqual(len(ticks), 2)

    def test_first_valid_reading_sets_up_the_policy(self):
        readings = [None, {'percent': 70.0, 'state': 'discharging', 'energy_wh': 37.0, 'rate_w': 6.0,
                           'on_battery': True}]
        acts = FakeActs()
        with patch.object(cli.sp, 'read_battery', lambda paths: readings[0]), \
                patch.object(cli.sp, 'screen_on', lambda paths: True), \
                patch.object(cli.sp, 'Actuators', lambda: acts), \
                patch.object(sc, 'wifi_powersave_state', lambda: {}), \
                patch.object(sc, 'top_up_tick', lambda bat=None: None):
            d = cli.Daemon(self.paths)
            d.reconcile(None, 'start')
            d.tick()
            self.assertIsNone(d.live)
            readings.pop(0)
            d.tick()
        self.assertTrue(d.live['on_battery'])
        self.assertEqual(acts.profile, 'power-saver')

    def test_no_reading_does_not_busy_loop(self):
        with patch.object(cli.sp, 'read_battery', lambda paths: None):
            d = cli.Daemon(self.paths)
            d.sample()
        self.assertGreater(d.next_sample, time.time() + sp.SAMPLE_EVERY_S - 5)

    def test_inotify_reads_names(self):
        ino = cli.Inotify()
        try:
            ino.watch(self.paths.runtime)
            (self.paths.runtime / 'screen').write_text('off')
            names = [n for _, n in ino.read()]
            self.assertIn('screen', names)
        finally:
            os.close(ino.fd)

if __name__ == '__main__':
    unittest.main()
