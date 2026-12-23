import importlib.machinery
import importlib.util
from datetime import timezone
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

DESKTOP = Path(__file__).resolve().parents[2] / 'desktop'
sys.path.insert(0, str(DESKTOP / 'lib'))

import oninix_calendar as calendar
import oninix_dictation as dictation
import oninix_health as health
import oninix_meetings as meetings
import oninix_notifications as notifications
import oninix_shell as shell

def load(name):
    loader = importlib.machinery.SourceFileLoader(name, str(DESKTOP / 'bin' / f'oninix-{name}'))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module

from oninix_desktop import cli, modes as desktop, network, settings

doctor, keywatch = map(load, ('doctor', 'keywatch'))
battery = load('battery')

class DictationLaunchTests(unittest.TestCase):
    def test_transient_service_has_the_same_memory_limits(self):
        script = DESKTOP / 'bin/oninix-dictation'
        with (
            patch.object(sys, 'argv', [str(script), 'status']),
            patch.object(sys, 'path', sys.path.copy()),
            patch.object(os, 'umask'),
            patch.object(dictation, 'rpc', side_effect=[OSError, {'ok': True}, {'ok': True}]),
            patch.object(subprocess, 'run', side_effect=[
                subprocess.CompletedProcess([], 1), subprocess.CompletedProcess([], 0),
            ]) as run,
            self.assertRaises(SystemExit) as stopped,
        ):
            runpy.run_path(str(script), run_name='__main__')
        self.assertEqual(stopped.exception.code, 0)
        start, transient = (call.args[0] for call in run.call_args_list)
        self.assertEqual(start, ['systemctl', '--user', 'start', 'oninix-dictation.service'])
        self.assertEqual(transient[:3], ['systemd-run', '--user', '--unit=oninix-dictation'])
        self.assertIn('--property=MemoryHigh=2G', transient)
        self.assertIn('--property=MemoryMax=4G', transient)

class GameModeTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=temp))
        self.path = desktop.runtime() / 'mode.json'
        self.light = {'nightlight': False, 'nightlight_scheduled': False, 'nightlight_override': None}

    def test_automatic_entry_and_manual_override(self):
        self.path.write_text('{"name":"work"}')
        with patch.multiple(desktop, audio_defaults=lambda: (dict(sink=None, source=None), {}),
                            modes=lambda: [], nightlight_state=lambda: self.light, set_dnd=Mock(),
                            run=Mock(), game_closed=Mock(), games_running=lambda: True), \
                patch.object(desktop.gaming, 'enter', return_value={}):
            desktop.game_started()
            state = desktop.read_json(self.path, {})
            self.assertEqual(state['name'], 'game')
            self.assertEqual(state['auto']['from'], 'work')
            desktop.profile('game')
            self.assertIsNone(desktop.auto_of(desktop.read_json(self.path, {})))

    def test_automatic_entry_requires_a_running_game(self):
        state = {'name': 'work', 'since': 10}
        for running in (False, None):
            with self.subTest(running=running):
                self.path.write_text(json.dumps(state))
                with patch.multiple(desktop, audio_defaults=lambda: (dict(sink=None, source=None), {}),
                                    modes=lambda: [], nightlight_state=lambda: self.light, set_dnd=Mock(),
                                    run=Mock(), game_closed=Mock()), \
                        patch.object(desktop, 'games_running', return_value=running), \
                        patch.object(desktop.gaming, 'enter', return_value={}) as enter:
                    desktop.game_started()
                    enter.assert_not_called()
                    desktop.run.assert_not_called()
                    desktop.game_closed.assert_not_called()
                    self.assertEqual(desktop.read_json(self.path, {}), state)

    def test_game_mode_restores_manual_warmth_and_schedule(self):
        for scheduled in (False, True):
            with (
                self.subTest(scheduled=scheduled),
                patch.multiple(desktop, audio_defaults=lambda: (dict(sink=None, source=None), {}),
                               modes=lambda: [], set_dnd=Mock(), run=Mock(),
                               update_notification_modes=Mock()),
                patch.object(desktop, 'nightlight_state', side_effect=[
                    dict(self.light, nightlight=True, nightlight_override=3200, nightlight_scheduled=scheduled),
                    self.light,
                ]),
                patch.object(desktop.gaming, 'enter', return_value={}),
                patch.object(desktop.gaming, 'leave'),
            ):
                desktop.profile('game')
                self.assertIsNone(desktop.read_json(self.path, {})['applied']['nightlight_override'])
                desktop.profile('normal')
                self.assertEqual(
                    [call.args[0][1:] for call in desktop.run.call_args_list if call.args[0][0] == 'oninix-theme-schedule'],
                    [['--nightlight', 'off'], ['--nightlight', 'on' if scheduled else 'off'],
                     ['--nightlight-override', '3200']],
                )

    def test_game_exit_restores_legacy_nightlight_snapshot(self):
        prior = dict(dnd=False, nightlight=True, audio_sink=None, audio_source=None)
        self.path.write_text(json.dumps({'name': 'game', 'base': prior,
                                         'applied': dict(prior, dnd=True, nightlight=False)}))
        with (patch.multiple(desktop, audio_defaults=lambda: (dict(sink=None, source=None), {}),
                             modes=lambda: ['do-not-disturb'], nightlight_state=lambda: self.light,
                             set_dnd=Mock(), run=Mock(), update_notification_modes=Mock()),
              patch.object(desktop.gaming, 'leave')):
            desktop.profile('normal')
            self.assertIn(['oninix-theme-schedule', '--nightlight', 'on'],
                          [call.args[0] for call in desktop.run.call_args_list])

    def test_call_offer_rechecks_session_and_game(self):
        self.path.write_text('{"name":"call","since":10}')
        with patch.object(desktop.oninix_notify, 'wait_action', return_value='default') as notify, \
                patch.object(desktop, 'profile') as profile, patch.object(desktop, 'game_closed') as closed:
            desktop.game_started()
        self.assertEqual(notify.call_args.kwargs['urgency'], 'critical')
        self.assertEqual(profile.call_args.args, ('game',))
        self.assertTrue(profile.call_args.kwargs['game_prompt'])
        self.assertTrue(profile.call_args.kwargs['expect']({'name': 'call', 'since': 10}))
        self.assertFalse(profile.call_args.kwargs['expect']({'name': 'call', 'since': 11}))
        closed.assert_called_once_with()

    def test_manual_game_exit_prompts_once_after_the_last_game(self):
        self.path.write_text('{"name":"game","since":10}')

        def notify_and_repeat_close(*args, **kwargs):
            desktop.game_closed()
            return None

        with patch.object(desktop, 'games_running', side_effect=[False] * 6), \
                patch.object(desktop.time, 'monotonic', side_effect=range(6)), \
                patch.object(desktop.time, 'sleep') as sleep, \
                patch.object(desktop.oninix_notify, 'wait_action', side_effect=notify_and_repeat_close) as notify, \
                patch.object(desktop, 'profile') as profile, patch.object(desktop, 'run'):
            desktop.game_closed()
        self.assertEqual(sleep.call_count, 5)
        notify.assert_called_once()
        self.assertEqual(notify.call_args.kwargs['actions'], {'default': 'Return to Normal'})
        profile.assert_not_called()

    def test_unreadable_window_list_restarts_quiet_window(self):
        state = {'name': 'game', 'auto': {'from': 'music', 'at': 1}}
        self.path.write_text(json.dumps(state))
        with patch.object(desktop, 'games_running', side_effect=[False, None] + [False] * 7), \
                patch.object(desktop.time, 'monotonic', side_effect=range(8)), \
                patch.object(desktop.time, 'sleep') as sleep, \
                patch.object(desktop, 'profile', side_effect=lambda name, expect: expect(state)) as profile:
            desktop.game_closed()
        self.assertEqual(sleep.call_count, 7)
        self.assertEqual(profile.call_args.args, ('music',))

class NoctaliaScriptTests(unittest.TestCase):
    def test_capture_backdrop_preference_persists(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(settings, 'ONINIX_STATE', Path(tmp) / 'oninix')):
            self.assertEqual(settings.capture_settings()['backdrop'], 'no')
            cli.action('capture-set', ['backdrop', 'yes'])
            self.assertEqual(settings.capture_settings()['backdrop'], 'yes')
            with self.assertRaises(ValueError):
                cli.action('capture-set', ['backdrop', 'sometimes'])
            self.assertEqual(settings.capture_settings()['backdrop'], 'yes')

    def test_sleep_summary_excludes_invalid_and_charging_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = battery.sp.Paths(state=tmp, runtime=tmp, sysfs=Path(tmp) / 'sys/class/power_supply')
            paths.sleep_log.parent.mkdir(parents=True)
            rows = [
                dict(start=5, hours=1, used_wh=0.4, ac=False),
                dict(start=6, hours=2, used_wh=2, used_pct=4, ac=False),
                dict(start=7, hours=1, used_wh=-2, used_pct=-3, ac=False),
                dict(start=8, hours=1, used_wh='?', ac=False),
                dict(start=9, hours=float('nan'), used_wh=1, ac=False),
                dict(start=10, hours=True, used_wh=1, ac=False),
                dict(start=11, hours=1, used_wh=1, ac=True),
                dict(start=12, hours=1, used_wh=1, wh_per_h=1),
                dict(start=13, hours=1, used_wh=10**400, ac=False),
                dict(hours=1, used_wh=1, ac=False),
            ]
            raw = b'\xff\n' + b''.join(json.dumps(r).encode() + b'\n' for r in rows)
            paths.sleep_log.write_bytes(raw)
            report = battery.sp.sleep_report(paths)
            self.assertEqual(report['summary'], dict(hours=3, sleeps=2, wh_per_h=0.8, pct_per_h=2.0))
            self.assertEqual([r['start'] for r in report['records']], [5, 6, 7, 11, 12])
            self.assertIsNone(battery.sp.standby_hours(report['records'][-1], {'energy_wh': 50}))
            self.assertEqual(paths.sleep_log.read_bytes(), raw)
            json.dumps(report, allow_nan=False)

    def test_matching_policy_releases_manual_override_without_an_extra_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = battery.sp.Paths(state=tmp, runtime=tmp)
            act = Mock()
            act.get_profile.return_value = 'balanced'
            act.get_brightness.return_value = None
            act.get_blur.return_value = False
            policy = battery.sp.Policy(paths, act)
            policy.user_prefs = {'battery_profile_pref': 'balanced'}
            policy.reconcile(True, 'normal', 'plug', 55)
            act.get_profile.return_value = 'power-saver'
            self.assertTrue(policy.profile_changed('normal')['manual_profile'])
            policy.user_prefs = {'battery_profile_pref': 'power-saver'}
            policy.reconcile(True, 'normal', 'policy', 54)
            self.assertFalse(policy.reconcile(True, 'normal', 'level', 53)['manual_profile'])
            act.set_profile.assert_not_called()
            policy.reconcile(True, 'call', 'mode', 53)
            act.set_profile.assert_called_once_with('balanced')

    def test_battery_ignores_invalid_login1_sleep_signals(self):
        daemon = Mock(paths=None)
        for line in (
            '/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleepWithMetadata (true,)',
            '/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (true, {})',
            '/other: org.freedesktop.login1.Manager.PrepareForSleep (true,)',
        ):
            battery.Daemon.on_signal(daemon, 'login1', line)
        daemon.sample.assert_not_called()
        daemon.release_delay_lock.assert_not_called()
        daemon.sample.return_value = None
        battery.Daemon.on_signal(daemon, 'login1',
                                 '/org/freedesktop/login1: org.freedesktop.login1.Manager.PrepareForSleep (true,)')
        daemon.sample.assert_called_once_with(event='suspend', screen=False)
        daemon.release_delay_lock.assert_called_once_with()

class DoctorTests(unittest.TestCase):
    def test_only_generic_tooling_crashes_are_filtered(self):
        def crash(exe, **fields):
            return {'COREDUMP_EXE': exe, '__REALTIME_TIMESTAMP': '1795000000000000', **fields}

        browser = crash('/nix/store/chromium/bin/.chromium-wrapped', COREDUMP_PID='7')
        headless = {**browser, 'COREDUMP_CMDLINE': '/chromium --headless=new'}
        interactive = {**browser, 'COREDUMP_CMDLINE': '/chromium "--profile-directory=work --headless"'}
        project = crash('/opt/demo/Projects/build/test')
        temporary = crash('/tmp/build/test')
        rows = [headless, interactive, project, temporary]
        self.assertEqual(health.tooling_crash(headless), 'headless browser')
        self.assertIsNone(health.tooling_crash(interactive))
        self.assertIsNone(health.tooling_crash(project))
        self.assertEqual(health.tooling_crash(temporary), 'in dev builds')
        with patch.object(doctor, 'crash_ack', return_value=0):
            level, summary = doctor.crash_summary(True, rows)
        self.assertEqual(level, 'warn')
        self.assertTrue(summary.startswith('2 recorded crashes'))
        with patch.object(health, 'journal', return_value=(True, [])):
            events = health.timeline(rows)
        self.assertEqual([event['level'] for event in events if 'crashed' in event['text']],
                         ['warn', 'warn'])

    def test_acknowledgement_has_microsecond_boundary(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        stamp = 1_795_000_000_123_456
        with patch.object(doctor, 'CRASH_ACK', Path(temp) / 'ack'), \
                patch.object(doctor.time, 'time_ns', return_value=stamp * 1000):
            doctor.ack_crashes()
            before = {'COREDUMP_COMM': 'app', '__REALTIME_TIMESTAMP': str(stamp)}
            after = {**before, '__REALTIME_TIMESTAMP': str(stamp + 1)}
            self.assertEqual(doctor.crash_summary(True, [before])[0], 'ok')
            self.assertTrue(doctor.crash_summary(True, [before, after])[1].startswith('1 recorded crashes'))

    def test_only_recovered_identify_retries_after_resume_are_ignored(self):
        wake = (100, 6, 'PM: suspend exit')
        identify = (113, 3, 'ata10.00: failed to IDENTIFY (I/O error, err_mask=0x4)')
        recovery = (114, 6, 'ata10.00: configured for UDMA/133')
        disk_error = (110, 3, 'ata10.00: I/O error reading a sector')
        for rows, boots, expected in [
            ([wake, identify, recovery], ['same'] * 3, 'ok'),
            ([wake, identify], ['same'] * 2, 'fail'),
            ([identify, recovery], ['same'] * 2, 'fail'),
            ([wake, disk_error, recovery], ['same'] * 3, 'fail'),
            ([wake, identify, recovery], ['previous', 'current', 'current'], 'fail'),
        ]:
            stdout = '\n'.join(json.dumps({'__REALTIME_TIMESTAMP': at * 1_000_000, 'PRIORITY': level,
                                           'MESSAGE': message, '_BOOT_ID': boot})
                               for (at, level, message), boot in zip(rows, boots))
            with self.subTest(rows=rows), patch.object(doctor, 'command',
                                                      return_value=subprocess.CompletedProcess([], 0, stdout, '')):
                self.assertEqual(doctor.kernel()[0], expected)

class VoiceAndSessionTests(unittest.TestCase):
    def test_calendar_exposes_supported_https_join_links(self):
        start = {'dateTime': '2026-11-27T10:00:00'}
        end = {'dateTime': '2026-11-27T10:30:00'}
        rows = calendar.normalized_microsoft(
            [dict(start=start, end=end, onlineMeeting={'joinUrl': 'https://teams.microsoft.com/l/meetup-join/123'})],
            'test', timezone.utc)
        self.assertTrue(rows[0]['m'])
        self.assertEqual(rows[0]['j'], 'https://teams.microsoft.com/l/meetup-join/123')
        bad = 'https://zoom.us.evil.example/ https://evil.example@zoom.us/ https://[broken'
        event = calendar.with_join({'m': False}, bad, 'See https://example.zoom.us/j/42?x=1&amp;y=2.')
        self.assertEqual(event['j'], 'https://example.zoom.us/j/42?x=1&y=2')
        self.assertNotIn('j', calendar.with_join({'m': False}, bad))

    def test_network_uses_a_physical_default_route_and_keeps_the_layer_fallback(self):
        details = r'''GENERAL.DEVICE:ether
GENERAL.TYPE:ethernet
GENERAL.STATE:100 (connected)
GENERAL.CONNECTION:Ethernet
GENERAL.DEVICE:wireless
GENERAL.TYPE:wifi
GENERAL.STATE:100 (connected)
GENERAL.CONNECTION:Wi\:Fi
IP6.ADDRESS[1]:2001\:db8\:\:2/64
GENERAL.DEVICE:tun
GENERAL.TYPE:tun
GENERAL.STATE:100 (connected)
'''
        ipv6 = json.dumps([{'dev': 'wireless', 'metric': 100, 'gateway': '2001:db8::1'}]).encode()
        with patch.object(network, 'run', side_effect=[details.encode(), b'[{"dev":"tun"}]', ipv6, b'full']):
            net = network.network_state()
        self.assertEqual(net['primary'], 'wireless')
        self.assertEqual(net['links'][0]['name'], 'Wi:Fi')
        self.assertEqual(net['links'][0]['address'], '2001:db8::2/64')
        fallback = {'manager': 'systemd-networkd', 'links': [{'device': 'eth0'}], 'connectivity': 'full'}
        with patch.object(network, 'networkmanager_state', side_effect=FileNotFoundError), \
                patch.object(network, 'system_network_state', return_value=fallback):
            net = network.network_state()
        self.assertEqual(net['manager'], 'systemd-networkd')
        self.assertEqual(net['primary'], 'eth0')
    def test_paste_shortcuts_use_the_window_class(self):
        for name, mods, key in [('Code', 'CTRL', 'code:55'), ('kitty', 'CTRL SHIFT', 'code:55'),
                                ('Emacs', 'SHIFT', 'code:118')]:
            self.assertEqual(dictation.paste_shortcut({'class': name}), (mods, key))

    def test_dictation_restores_plain_text_with_file_uris(self):
        payloads = {'text/plain': b'Report.txt', 'text/uri-list': b'file:///tmp/Report.txt\r\n'}
        saved = []

        def clipboard(command, **kwargs):
            if command == ['wl-paste', '--list-types']:
                return subprocess.CompletedProcess(command, 0, b'text/uri-list\ntext/plain\nx-kde-passwordManagerHint\n')
            if command[0] == 'wl-paste':
                return subprocess.CompletedProcess(command, 0, payloads[command[-1]])
            fd, = kwargs['pass_fds']
            self.assertEqual(command, ['restore', '--sensitive', '--type', 'text/uri-list', '--plain-text-fd', str(fd)])
            saved.append((kwargs['input'], os.read(fd, 1024)))
            return subprocess.CompletedProcess(command, 0)

        target = {'address': '0x123', 'pid': 11, 'class': 'kitty'}
        owner = Mock()
        owner.poll.return_value = None
        with patch.dict(os.environ, ONINIX_CLIPBOARD_RESTORE='restore'), \
                patch.object(dictation, 'executable', side_effect=lambda name: name), \
                patch.object(dictation.subprocess, 'run', side_effect=clipboard), \
                patch.object(dictation.subprocess, 'Popen', return_value=owner), \
                patch.object(dictation, 'focus', return_value=target), \
                patch.object(dictation.speech, 'run'), patch.object(dictation.time, 'sleep'):
            dictation.insert_text('New text', target, Mock(wait=Mock(return_value=False)))
        self.assertEqual(saved, [(payloads['text/uri-list'], payloads['text/plain'])])

    def test_transcript_drops_loops_and_respects_interjections(self):
        def segment(start, end, source, text):
            return dict(start=start, end=end, source=source, text=text)

        rows = [segment(0, 1, 'Mic', 'First'), segment(1, 2, 'Mic', 'second'),
                segment(2, 3, 'Mic', 'Second!'), segment(3, 3.5, 'Output', 'Yes'),
                segment(3.5, 4, 'Mic', 'Next')]
        result = meetings.clean_segments(rows)
        self.assertEqual([row['text'] for row in result], ['First second', 'Yes', 'Next'])
        self.assertEqual(result[0]['end'], 2)

    def test_legacy_hub_pins_follow_their_own_preset_once(self):
        omarchy = {'order': ['care', 'weather'], 'modes': {'care': 'hidden', 'weather': 'compact'}}
        classic = {'order': ['weather'], 'modes': {'weather': 'hidden'}}
        prefs = shell.normalize_preferences({'widgetLayouts': {'omarchy': omarchy, 'classic': classic}})
        self.assertIn('weather', prefs['hubPins'])
        self.assertNotIn('care', prefs['hubPins'])
        self.assertNotIn('updates', prefs['hubPins'])
        self.assertFalse(prefs['hubFollowAi'])
        prefs['hubPins'].remove('weather')
        restored = shell.normalize_preferences(prefs)
        self.assertEqual(restored['hubPins'], prefs['hubPins'])
        self.assertEqual(restored['widgetLayouts']['classic']['modes'], classic['modes'])
        self.assertEqual(restored['widgetLayouts']['omarchy']['modes'], omarchy['modes'])
        self.assertTrue(shell.normalize_preferences({'widgetLayouts': {'classic': classic}})['hubFollowAi'])

    def test_scroll_overshoot_and_unknown_pages(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        with patch.dict(os.environ, XDG_STATE_HOME=temp):
            value = shell.dispatch(['ui', '{"last":"audio","scroll":{"audio":-0.01,"quick":1.1,"future":0.4}}'])
        self.assertEqual(value['prefs']['ui']['scroll'], {'audio': 0, 'quick': 1})

    def test_notification_rules_roundtrip_and_strict_mode(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        with patch.dict(os.environ, XDG_STATE_HOME=temp):
            self.assertEqual(notifications.load_rules(strict=True), [])
            rules = notifications.set_rule('Mail', 'Alerts', 'important')
            self.assertEqual(notifications.tier('Mail', 'Alerts', rules), 'important')
            self.assertEqual(notifications.tier('Mail', 'Other', rules), 'normal')
            notifications.rules_path().write_text('{bad json')
            self.assertIsNone(notifications.load_rules(strict=True))
            self.assertEqual(notifications.load_rules(), [])

class KeywatchTests(unittest.TestCase):
    def test_printable_keys_are_anonymous_and_snapshots_are_private(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        private = Path(temp) / 'keywatch'
        for code in (2, 16, 30, 44, 71):
            self.assertEqual(keywatch.held_name(code), 'char')
        for code in (2, 14, 28, 57, 96):
            self.assertEqual(keywatch.classify(code), ('typing', None))
        with patch.object(keywatch, 'STATE', private):
            snapshot = keywatch.write_snapshot({'reason': 'test'})
        self.assertEqual(private.stat().st_mode & 0o777, 0o700)
        self.assertEqual(snapshot.stat().st_mode & 0o777, 0o600)

    def test_lock_discards_recent_input_and_ignores_queued_unlock_keys(self):
        recorder = keywatch.Recorder()
        dev = keywatch.Device(7, '/dev/input/event7', 7, 'keyboard')
        recorder.devices[dev.fd] = dev

        def press(stamp, code):
            return keywatch.EVENT.pack(stamp, 0, keywatch.EV_KEY, code, 1)

        with patch.object(keywatch, 'run', return_value='{"locked": false}') as status, \
                patch.object(keywatch.time, 'monotonic', return_value=100) as clock, \
                patch.object(keywatch.os, 'read', return_value=press(100, 2)) as events:
            recorder.refresh_lock()
            recorder.read(dev.fd)
            clock.return_value = 100.5
            recorder.refresh_lock()
            status.assert_called_once()
            clock.return_value = 109.5
            recorder.refresh_lock()
            clock.return_value = 110
            recorder.read(dev.fd)
            self.assertEqual(len(recorder.buckets), 2)
            clock.return_value = 111
            status.return_value = '{"locked": true}'
            recorder.refresh_lock()
            recorder.read(dev.fd)
            self.assertFalse(recorder.buckets)
            self.assertFalse(dev.down)
            clock.return_value = 112
            status.return_value = ''
            recorder.refresh_lock()
            self.assertTrue(recorder.locked)
            clock.return_value = 113
            status.return_value = '{"locked": false}'
            recorder.refresh_lock()
            events.return_value = press(112, 28) + press(113, 57) + press(113, 14)
            recorder.read(dev.fd)
        self.assertEqual(list(recorder.buckets), [(110, 'keyboard')])
        self.assertEqual(recorder.buckets[110, 'keyboard']['typing'], 2)
        self.assertNotIn(28, dev.down)

    def test_dumpable_process_refuses_to_open_devices(self):
        with patch.object(keywatch, 'not_dumpable', return_value=False), \
                patch.object(keywatch, 'keyboards') as keyboards, patch('sys.stderr'):
            self.assertEqual(keywatch.daemon(), 1)
        keyboards.assert_not_called()

    def test_snapshot_refuses_to_write_if_locked_before_or_during_collection(self):
        recorder = keywatch.Recorder()
        locked = '{"locked": true}'
        unlocked = '{"locked": false}'
        with patch.object(keywatch, 'run', side_effect=[locked, unlocked, locked]), \
                patch.object(recorder, 'context', return_value={}) as context, \
                patch.object(keywatch, 'write_snapshot') as write:
            self.assertIsNone(recorder.snapshot('requested'))
            context.assert_not_called()
            self.assertIsNone(recorder.snapshot('requested'))
            context.assert_called_once()
        write.assert_not_called()

if __name__ == '__main__':
    unittest.main()
