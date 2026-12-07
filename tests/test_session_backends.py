import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

DESKTOP = Path(__file__).resolve().parents[1] / 'desktop'

def load(name):
    loader = importlib.machinery.SourceFileLoader(name, str(DESKTOP / 'bin' / ('oninix-' + name)))
    spec = importlib.util.spec_from_loader(name, loader)
    result = importlib.util.module_from_spec(spec)
    loader.exec_module(result)
    return result

weather = load('weather')
lock_viz = load('lock-viz')
watcher = load('crash-watch')

from oninix_desktop import agents, cli, common, modes, notifications
import oninix_agent_config as agent_config
from oninix_unread import Unread
import oninix_shell as shell

class IsolatedState(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=str(self.base), XDG_RUNTIME_DIR=str(self.base),
                                     XDG_CACHE_HOME=str(self.base), XDG_CONFIG_HOME=str(self.base)))

class Agents(IsolatedState):
    def test_strict_account_parsing_and_no_key_in_reply(self):
        with patch.object(agents.shutil, 'which', return_value='/bin/cli'), \
                patch.object(agents, '_status', return_value=(0, '{"loggedIn":true,"email":"user@example.test"}')):
            self.assertTrue(agents.claude_account()['signedIn'])
        self.assertEqual(agents.codex_state(1, 'WARNING: not logged in yesterday'), (None, ''))
        self.assertEqual(agents.codex_state(0, 'Logged in using an API key - masked text'), (True, 'API key'))
        self.assertEqual(agents.codex_state(1, 'Not logged in'), (False, ''))

    def test_defaults_are_shared_with_machine_spirit(self):
        with patch.object(agent_config.shutil, 'which', return_value='/bin/cli'):
            self.assertEqual(agent_config.default_agent(), 'claude')
            cli.action('agent-default', ['codex'])
            self.assertEqual(agent_config.default_agent(), 'codex')
        self.assertEqual(json.loads(agent_config.config_path().read_text()), {'agent': 'codex'})

    def test_budget_reads_cache_and_refresh_is_separate(self):
        self.enterContext(patch.object(agents, 'CACHE', self.base))
        self.enterContext(patch.object(agents.shutil, 'which', return_value='/bin/cli'))
        self.enterContext(patch.object(agents, 'models', return_value=[{'name': 'demo:latest'}]))
        quota = {'windows': [{'usedPercent': 42, 'windowMinutes': 300, 'resetsAt': int(time.time()) + 600}],
                 'stale': False}
        (self.base / 'codex.json').write_text(json.dumps(quota))
        with patch.object(agents, 'cached', return_value=quota) as refresh:
            value = agents.spending()
            self.assertEqual(value['budget'], [{'agent': 'Codex', 'used': 42, 'week': None, 'stale': False}])
            self.assertEqual(value['local'][0]['listed'], ['demo:latest'])
            refresh.assert_not_called()
            self.assertEqual(len(agents.spending(refresh=True)['budget']), 2)
            self.assertEqual(refresh.call_count, 2)

class WeatherAndLock(IsolatedState):
    def test_weather_only_uses_cache_for_the_same_coordinates(self):
        cache = self.base / 'forecast.json'
        with patch.object(weather, 'fetch', return_value={'updatedAt': int(time.time() * 1000)}) as fetch:
            for location in ('8.0000,9.0000', '8.0000,9.0000', '8.0000,11.0000'):
                self.assertEqual(weather.snapshot(location, cache)['location'], location)
            self.assertEqual(fetch.call_count, 2)
        with self.assertRaises(ValueError):
            weather.coordinates('91,0')
        self.assertEqual(weather.coordinates(' 8, +9 '), '8.0000,9.0000')

    def test_weather_preserves_four_days_and_hourly_types(self):
        fields = {}
        for section in ('current', 'daily', 'hourly'):
            keys = getattr(weather, section.upper()).split(',')
            if section == 'current':
                fields[section] = dict(time='2026-01-01T00:00', **dict.fromkeys(keys, 1))
            else:
                fields[section] = dict(time=['2026-01-0' + str(i + 1) for i in range(4)],
                                       **dict.fromkeys(keys, [1, None, 2, 3]))
        value = weather.normalize({**fields, 'utc_offset_seconds': 3600})
        self.assertEqual(len(value['daily']), 4)
        self.assertEqual(value['utcOffset'], 3600)
        self.assertIsNone(value['hourly'][1]['temp'])

    def test_lock_levels_fall_back_to_empty_under_threshold(self):
        self.assertEqual(lock_viz.line(['1', '2', '']), '')
        self.assertEqual(lock_viz.line(['0', '100', 'bad', '50']), '\u00a0█▄')

class Notifications(IsolatedState):
    def setUp(self):
        super().setUp()
        self.owner = 's ":1.42"'
        self.rows = []
        self.calls = []
        self.enterContext(patch.object(common, 'run', side_effect=self.run_bus))
        self.enterContext(patch.object(modes, 'modes', return_value=[]))

    def run_bus(self, cmd, **kwargs):
        self.calls.append(cmd)
        if cmd[0] == 'busctl':
            return self.owner.encode()
        if 'list' in cmd:
            return json.dumps({'data': [self.rows]}).encode()
        if 'history' in cmd:
            return b'{"data":[]}'
        return b''

    def test_critical_rows_stay_separate_and_old_bus_owner_cannot_act(self):
        self.rows = [dict(id=i, app_name='Editor', summary='News', urgency='critical' if i < 3 else 'normal')
                     for i in range(1, 5)]
        value = notifications.notifications(popup_only=True)['current']
        self.assertEqual([row['count'] for row in value], [1, 1, 2])
        self.assertTrue(all(row['owner'] == ':1.42' for row in value))
        self.owner = 's ":1.43"'
        notifications.popup_dismiss(':1.42', [3, 4])
        self.assertFalse(any('dismiss' in cmd for cmd in self.calls))

    def test_accepts_real_arrivals_and_preserves_history_on_popup_dismiss(self):
        self.rows = [{'id': 42, 'app_name': 'Editor'}]
        notifications.notes.append({'e': 'notify', 'o': ':1.42', 'id': 42}, now=int(time.time()) - 17)
        data = notifications.notifications()
        self.assertLess(data['current'][0]['time'], int(time.time()) - 10)
        notifications.popup_dismiss(':1.42', [42])
        self.assertTrue(any('dismiss' in cmd and '--no-history' not in cmd for cmd in self.calls))

    def test_launcher_counts_survive_partial_update_only_for_current_publisher(self):
        path = self.base / 'unread.json'
        reader = Unread(path)
        message = {'type': 'signal', 'interface': 'com.canonical.Unity.LauncherEntry',
                   'member': 'Update', 'sender': ':1.9'}
        def update(**fields):
            reader.feed({**message, 'payload': {'data': ['application://org.example.App.desktop',
                                                        {k: {'data': v} for k, v in fields.items()}]}})
        update(count=3)
        update(**{'count-visible': True})
        self.assertEqual(json.loads(path.read_text()), {'launcher': {'org.example.app': 3}})
        message['sender'] = ':1.10'
        update(**{'count-visible': True})
        self.assertEqual(json.loads(path.read_text()), {'launcher': {}})
        update(count=12)
        reader.feed({'type': 'signal', 'interface': 'org.freedesktop.DBus', 'member': 'NameOwnerChanged',
                     'sender': 'org.freedesktop.DBus', 'payload': {'data': [':1.10', ':1.10', '']}})
        self.assertEqual(json.loads(path.read_text()), {'launcher': {}})

    def test_launchpad_and_popup_preferences_persist_independently(self):
        shell.dispatch(['launchpad-size', '{"width":650,"height":700}'])
        shell.dispatch(['notification-popups', '{"placement":"bottom-left","order":"top"}'])
        data = shell.preferences()
        self.assertEqual(data['launchpad'], {'width': 650, 'height': 700})
        self.assertEqual(data['notificationPopups'], {'placement': 'bottom-left', 'order': 'top', 'screen': 'main'})
        with self.assertRaises(ValueError):
            shell.dispatch(['launchpad-size', '{"width":100,"height":700}'])

class CrashAndOom(IsolatedState):
    def test_session_compositor_is_separate_from_config_validation(self):
        fields = {'COREDUMP_EXE': '/bin/.Hyprland-wrapped'}
        self.assertFalse(watcher.session_compositor(fields))
        self.assertEqual(watcher.tooling_crash(fields), 'outside the desktop session')
        unit = 'wayland-wm@desktop.service'
        self.assertTrue(watcher.session_compositor({**fields, 'COREDUMP_USER_UNIT': unit}))
        self.assertTrue(watcher.session_compositor({**fields, 'COREDUMP_CGROUP': '/session/' + unit}))

    def test_layer_session_compositor_is_reported_without_uwsm(self):
        config = '/nix/store/' + 'a' * 32 + '-oninix-share-0.1/share/oninix/hypr/hyprland.lua'
        dump = {'COREDUMP_EXE': '/usr/bin/Hyprland', 'COREDUMP_CGROUP': '/user.slice/user-1000.slice/session-4.scope',
                'COREDUMP_CMDLINE': f'/usr/bin/Hyprland --config {config}', 'COREDUMP_UID': str(os.getuid()),
                '__REALTIME_TIMESTAMP': '999000000'}
        self.assertTrue(watcher.session_compositor(dump))
        self.assertIsNone(watcher.tooling_crash(dump))
        self.assertEqual(watcher.tooling_crash({**dump, 'COREDUMP_CMDLINE': dump['COREDUMP_CMDLINE']
                                               + ' --verify-config'}), 'outside the desktop session')
        self.assertEqual(watcher.tooling_crash({**dump, 'COREDUMP_CMDLINE': 'Hyprland --config /tmp/test.lua'}),
                         'outside the desktop session')
        with patch.object(watcher, 'CACHE', self.base), patch.object(watcher.time, 'time', return_value=1000), \
                patch.object(watcher, 'journal', return_value=(True, [])), \
                patch.object(watcher, 'coredumps', return_value=(True, [dump])), \
                patch.object(watcher, 'notify', return_value=True) as notice:
            watcher.check(self.base / 'cursor')
            notice.assert_called_once_with('Hyprland crashed', 'See OniNix Doctor for the session crash.')

    def test_layer_session_requires_a_session_cgroup_and_accepts_config_aliases(self):
        config = '/nix/store/' + 'a' * 32 + '-oninix-share-0.1/share/oninix/hypr/hyprland.lua'
        login = '/user.slice/user-1000.slice/session-4.scope'
        manager = '/user.slice/user-1000.slice/user@1000.service'
        for flag in ('--config ', '--config=', '-c '):
            dump = {'COREDUMP_EXE': '/usr/bin/Hyprland', 'COREDUMP_CMDLINE': f'Hyprland {flag}{config}'}
            for cgroup in (login, manager):
                with self.subTest(flag=flag, cgroup=cgroup):
                    self.assertTrue(watcher.session_compositor({**dump, 'COREDUMP_CGROUP': cgroup}))
            for cgroup in (None, '/system.slice/test.service', login + '/nested.scope',
                           manager + '/app.slice/app-hyprland.scope'):
                with self.subTest(flag=flag, cgroup=cgroup):
                    self.assertEqual(watcher.tooling_crash({**dump, 'COREDUMP_CGROUP': cgroup}),
                                     'outside the desktop session')

    def test_oom_dedupes_a_matching_dump_but_leaves_other_processes(self):
        uid = os.getuid()
        scope = f'/user.slice/user-{uid}.slice/user@{uid}.service/app-viewer-123.scope'
        row = {'_TRANSPORT': 'kernel', '__REALTIME_TIMESTAMP': '998000000',
               'MESSAGE': f'oom-kill:task_memcg={scope},task=viewer,pid=123,uid={uid}'}
        dump = {'COREDUMP_PID': '123', 'COREDUMP_UID': str(uid), 'COREDUMP_CGROUP': scope,
                'COREDUMP_EXE': '/bin/viewer', '__REALTIME_TIMESTAMP': '999000000'}
        other = {**dump, 'COREDUMP_PID': '124', 'COREDUMP_CGROUP': '/other', 'COREDUMP_EXE': '/bin/editor'}
        with patch.object(watcher, 'CACHE', self.base), patch.object(watcher.time, 'time', return_value=1000), \
                patch.object(watcher, 'journal', return_value=(True, [row])), \
                patch.object(watcher, 'coredumps', return_value=(True, [dump, other])), \
                patch.object(watcher, 'notify', return_value=True) as notice:
            watcher.check(self.base / 'cursor')
            self.assertEqual([call.args[0] for call in notice.call_args_list], ['Out of memory', 'Application crash'])
            self.assertEqual(notice.call_args.args[1], 'editor x1')
        self.assertEqual(json.loads((self.base / 'oom.json').read_text())[0]['pids'], ['123'])
