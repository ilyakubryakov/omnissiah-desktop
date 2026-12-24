import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
DESKTOP = ROOT / 'desktop'
sys.path.insert(0, str(DESKTOP / 'lib'))

import oninix_notifications as notes
import oninix_notify as notify
import oninix_shell as shell
import oninix_store as store_mod
import oninix_wallpaper as wallpaper
from oninix_livewall import frames as livewall_frames
from oninix_desktop import appearance, cli

def load_bin(name):
    loader = importlib.machinery.SourceFileLoader(name.replace('-', '_'), str(DESKTOP / 'bin' / name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module

store_cli = load_bin('oninix-store')

class AppearanceUndoTests(unittest.TestCase):
    def test_new_layout_preferences_survive_switching_and_undo(self):
        state = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=str(state)))
        self.enterContext(patch('os.umask'))
        self.enterContext(patch.object(appearance.common, 'run', return_value=b'ok'))
        self.enterContext(patch.object(shell.subprocess, 'run'))
        target = state / 'theme/shell.json'

        def change(*args):
            with patch.object(sys, 'argv', ['oninix-desktop', 'appearance', *args]), patch('sys.stdout', io.StringIO()):
                cli.main()

        change('layout', 'beos')
        change('beos-replicants', 'care,shelf')
        change('beos-tab-middle-click', 'close')
        change('layout', 'plasma')
        change('plasma-tray-inline', 'network,volume')
        before = target.read_bytes()
        change('plasma-height', '52')
        self.assertEqual(json.loads(target.read_text())['plasmaHeight'], 52)
        shell.dispatch(['undo', 'null'])
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(json.loads(target.read_text()), {
            'layout': 'plasma', 'beosReplicants': ['care', 'shelf'], 'beosTabMiddleClick': 'close',
            'plasmaTrayInline': ['network', 'volume'],
        })
        with self.assertRaises(SystemExit):
            change('plasma-tray-inline', 'network,network')
        self.assertEqual(target.read_bytes(), before)

    def test_effects_and_retrosmart_use_existing_appearance_entry_points(self):
        state = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with (patch.dict(os.environ, XDG_STATE_HOME=str(state)),
              patch.object(appearance.common, 'run', return_value=b'ok') as run,
              patch.object(appearance, 'default_agent', return_value='demo')):
            for effect in ('haiku', 'breeze'):
                appearance.appearance_action(['desktop', 'effects', effect])
                self.assertEqual(appearance.desktop_preferences()['effects'], effect)
                self.assertEqual(run.call_args.args[0][-1], 'reload')
            appearance.appearance_action(['icons', 'retrosmart'])
            self.assertEqual(run.call_args.args[0], ['oninix-theme', 'icons', 'retrosmart'])

class StoreAndNotifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / 'state'
        self.runtime = Path(self.tmp.name) / 'runtime'
        self.state.mkdir()
        self.runtime.mkdir()
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=str(self.state), XDG_RUNTIME_DIR=str(self.runtime)))

    def test_store_lifecycle_history_unread_and_cursors(self):
        db_path = store_mod.default_path()
        store = store_mod.Store(db_path, check=True)
        self.addCleanup(store.close)
        epoch = store.begin_epoch('boot1:100:42', [])
        first = store.arrive(epoch, 1, {'app_name': 'Mail', 'summary': 'Hello', 'body': 'Body 1', 'urgency': 'normal', 'actions': {'default': 'Open'}}, 'normal')
        second = store.arrive(epoch, 2, {'app_name': 'Chat', 'summary': 'Ping', 'body': 'Body 2', 'urgency': 'normal', 'actions': {}}, 'quiet')
        self.assertEqual(first['wire'], 1)
        self.assertEqual(second['tier'], 'quiet')
        self.assertEqual(len(store.open_rows(epoch)), 2)

        store.close_notification(epoch, 1, 'dismissed')
        hist = store.history()
        self.assertEqual([r['wire'] for r in hist], [1])
        restored = store.last_closed([])
        self.assertEqual(restored['wire'], 1)

        store.mark_seen()
        self.assertTrue(store.get(first['row'])['seen'])

        events = store.events('demo-consumer', limit=20)
        self.assertGreaterEqual(len(events), 2)
        last_id = events[-1]['event']
        store.commit('demo-consumer', last_id)
        self.assertEqual(store.events('demo-consumer', limit=20), [])

        first_reply = store.apply_once(epoch, 'op-1', 'hide', lambda: {'done': True})
        second_reply = store.apply_once(epoch, 'op-1', 'hide', lambda: {'done': False})
        self.assertEqual(first_reply, {'done': True})
        self.assertEqual(second_reply, {'done': True})

    def test_store_check_reports_missing_ok_and_damaged(self):
        out = io.StringIO()
        with patch('sys.stdout', out):
            self.assertEqual(store_cli.check(), 1)
        self.assertEqual(out.getvalue().strip(), 'missing')

        db_path = store_mod.default_path()
        store = store_mod.Store(db_path, check=True)
        store.close()
        out = io.StringIO()
        with patch('sys.stdout', out):
            self.assertEqual(store_cli.check(), 0)
        self.assertEqual(out.getvalue().strip(), 'ok')

        db_path.write_bytes(b'not a sqlite database at all')
        out = io.StringIO()
        with patch('sys.stdout', out):
            self.assertEqual(store_cli.check(), 1)
        self.assertEqual(out.getvalue().strip(), 'damaged')

    def test_notify_modes_and_event_matching(self):
        store = store_mod.Store(store_mod.default_path(), check=True)
        store.close()
        with patch.object(notify, 'tell', return_value=True):
            self.assertEqual(notify.modes(), ['default'])
            notify.set_mode('do-not-disturb', True)
            self.assertIn('do-not-disturb', notify.modes())
            notify.set_mode('gaming', True)
            self.assertEqual(sorted(notify.modes()), ['default', 'do-not-disturb', 'gaming'])
            notify.set_mode('do-not-disturb', None)
            self.assertEqual(sorted(notify.modes()), ['default', 'gaming'])

        self.assertTrue(notify.valid_reference('42'))
        self.assertTrue(notify.valid_reference(':1.42/7'))
        self.assertTrue(notify.valid_reference('r99'))
        self.assertFalse(notify.valid_reference('../bad'))

        invoked = {'type': 'signal', 'sender': ':1.9', 'interface': notify.NOTIFY_BUS, 'path': notify.NOTIFY_PATH,
                   'member': 'ActionInvoked', 'payload': {'data': [7, 'default']}}
        self.assertEqual(notify._event(invoked, ':1.9', 7, {'default': 'Open'}), (True, 'default'))
        closed = {'type': 'signal', 'sender': ':1.9', 'interface': notify.NOTIFY_BUS, 'path': notify.NOTIFY_PATH,
                  'member': 'NotificationClosed', 'payload': {'data': [7, 2]}}
        self.assertEqual(notify._event(closed, ':1.9', 7, {'default': 'Open'}), (True, None))
        owner_gone = {'type': 'signal', 'sender': notify.BUS_DAEMON, 'interface': notify.BUS_DAEMON,
                      'member': 'NameOwnerChanged', 'payload': {'data': [notify.NOTIFY_BUS, ':1.9', ':1.10']}}
        self.assertEqual(notify._event(owner_gone, ':1.9', 7, {'default': 'Open'}), (True, None))

    def test_notify_cli_history_and_default_ipc(self):
        self.assertEqual(notify.ipc_command(), ['oninix-shell', 'ipc', 'call', 'notify'])
        store = store_mod.Store(store_mod.default_path(), check=True)
        epoch = store.begin_epoch('boot2:200:11', [])
        store.arrive(epoch, 5, {'app_name': 'App', 'summary': 'Title', 'body': 'Hello', 'urgency': 'normal'}, 'normal')
        store.close_notification(epoch, 5, 'expired')
        store.close()
        out = io.StringIO()
        notify.run(['history', '-j'], out=out)
        rows = json.loads(out.getvalue())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['id'], 5)
        self.assertEqual(notes.load_rules(), [])

    def test_monitor_skips_transient_notifications(self):
        written, fed = [], []
        mon = notes.Monitor(written.append, fed.append)
        mon.feed({
            'type': 'method_call', 'member': 'Notify', 'sender': ':1.5', 'cookie': 9,
            'payload': {'data': ['Auth', 0, '', 'Code', 'Secret 123456', [], {'transient': {'data': True}}]},
        })
        mon.feed({
            'type': 'method_return', 'destination': ':1.5', 'reply_cookie': 9, 'sender': ':1.1',
            'payload': {'data': [77]},
        })
        self.assertEqual(written, [])
        self.assertEqual(fed, [])

class WallpaperAndLivewallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = Path(self.tmp.name) / 'runtime'
        self.home = Path(self.tmp.name) / 'home'
        self.runtime.mkdir()
        self.home.mkdir()
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.runtime), HOME=str(self.home)))

    def test_wallpaper_default_output_override_and_clear(self):
        img_a = self.home / 'a.png'
        img_b = self.home / 'b.png'
        img_a.write_bytes(b'a')
        img_b.write_bytes(b'b')
        wallpaper.set(img_a)
        self.assertEqual(wallpaper.shown(), str(img_a))
        self.assertEqual(wallpaper.shown('DP-1'), str(img_a))
        self.assertTrue(livewall_frames.show_image('DP-1', str(img_b)))
        self.assertEqual(livewall_frames.image_shown('DP-1'), str(img_b))
        self.assertEqual(wallpaper.shown('DP-2'), str(img_a))

        livewall_frames.forget_image('DP-1', str(img_a))
        self.assertEqual(wallpaper.shown('DP-1'), str(img_b))
        livewall_frames.forget_image('DP-1', str(img_b))
        self.assertEqual(wallpaper.shown('DP-1'), str(img_a))

        with self.assertRaises(ValueError):
            wallpaper.set('relative/path.png')
        with self.assertRaises(ValueError):
            wallpaper.set('/bad\0path.png')

    def test_wallpaper_apply_updates_lock_symlink_and_surface_stamp(self):
        img = self.home / 'wall.png'
        img.write_bytes(b'png')
        wallpaper.apply(str(img))
        self.assertEqual(wallpaper.shown(), str(img))
        self.assertEqual((self.home / '.cache/hyprlock-wall').resolve(), img.resolve())

        marker = wallpaper.surface_marker('DP-1')
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
        os.utime(marker, (1000.0, 1000.0))
        self.assertEqual(wallpaper.surface_stamp('DP-1'), 1000.0)
        self.assertTrue(livewall_frames.surface_recreated('DP-1', 900.0))
        self.assertFalse(livewall_frames.surface_recreated('DP-1', 1100.0))

class PanelRestartAndAiChipTests(unittest.TestCase):
    def test_panel_restart_help_and_fallback(self):
        script = str(DESKTOP / 'bin/oninix-panel-restart')
        res = subprocess.run(['bash', script, '--help'], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0)
        self.assertIn('oninix-panel.service', res.stdout)

        bad = subprocess.run(['bash', script, 'extra'], capture_output=True, text=True, check=False)
        self.assertEqual(bad.returncode, 2)

        with tempfile.TemporaryDirectory() as tmp:
            stub_dir = Path(tmp) / 'bin'
            stub_dir.mkdir()
            log = Path(tmp) / 'calls'
            systemctl = stub_dir / 'systemctl'
            systemctl.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{log}"\n')
            systemctl.chmod(0o755)
            env = {'PATH': f'{stub_dir}:{os.environ.get("PATH", "")}', 'HOME': tmp, 'XDG_RUNTIME_DIR': tmp}
            done = subprocess.run(['bash', script], env=env, capture_output=True, text=True, check=False)
            self.assertEqual(done.returncode, 0)
            self.assertEqual(log.read_text().strip(), '--user restart oninix-panel.service')

    def test_ai_chip_preferences_pinning_and_migration(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, XDG_STATE_HOME=tmp):
            prefs = shell.preferences()
            self.assertEqual(prefs['aiChip'], {'pinned': [], 'window': 'max'})
            res = shell.dispatch(['ai-chip-pin', json.dumps({'id': 'google', 'enabled': True})])
            self.assertEqual(res['prefs']['aiChip']['pinned'], ['google'])
            res = shell.dispatch(['ai-chip-pin', json.dumps({'id': 'codex', 'enabled': True})])
            self.assertEqual(res['prefs']['aiChip']['pinned'], ['codex', 'google'])
            res = shell.dispatch(['ai-chip', json.dumps({'window': 'short'})])
            self.assertEqual(res['prefs']['aiChip']['window'], 'short')
            with self.assertRaises(ValueError):
                shell.dispatch(['ai-chip', json.dumps({'window': 'invalid'})])

            config_file = Path(tmp) / 'theme/control-center.json'
            data = json.loads(config_file.read_text())
            data['aiChip'] = {'pinned': 'claude', 'window': 'long'}
            config_file.write_text(json.dumps(data))
            self.assertEqual(shell.preferences()['aiChip'], {'pinned': ['claude'], 'window': 'long'})

class LayerLoginTests(unittest.TestCase):
    def test_compositor_preference_and_config_argument(self):
        source = (ROOT / 'nix/layer/oninix-layer-compositor').read_text()
        launch = source[source.index('stopping=0'):]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / 'test share/hypr/hyprland.lua'
            config.parent.mkdir(parents=True)
            config.touch()
            env = dict(os.environ, ONINIX_SHARE=str(config.parents[1]))
            for name in ('hyprland', 'Hyprland', 'start-hyprland'):
                program = root / name
                program.write_text('#!/bin/sh\nprintf "%s\\n" "$0" "$@"\n')
                program.chmod(0o755)
                command = launch.replace('/usr/bin/', './')
                result = subprocess.run(['sh', '-ec', command], cwd=root, env=env,
                                        capture_output=True, text=True, check=True)
                separator = ['--'] if name == 'start-hyprland' else []
                self.assertEqual(result.stdout.splitlines(), ['./' + name, *separator, '--config', str(config)])

    def test_interrupted_session_publication_recovers_without_claiming_replacements(self):
        install = (ROOT / 'oninix-install').read_text()
        body = install.split("<<'ROOT'\n", 1)[1].split('\nROOT\n', 1)[0]
        body = body.replace('/var/lib/', './var/lib/').replace('/usr/', './usr/').replace('/etc/', './etc/')
        # Keep every session path in the fixture, including the default target.
        body = 'systemctl() { echo graphical.target; }\n' + body
        for path in ('usr/local/libexec/oninix-layer-session', 'usr/share/wayland-sessions/oninix.desktop',
                     'etc/sddm.conf.d/60-oninix-build-users.conf'):
            with self.subTest(path=path), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / 'etc').mkdir()
                (root / 'etc/group').write_text('nixbld:x:30000:nixbld1\n')
                (root / 'etc/passwd').write_text('nixbld1:x:30001:30000::/var/empty:/sbin/nologin\n')
                link = 'ln -T -- "$pending" "$target"'
                stop = body.replace(link, link + '\n    if [[ $target == ./' + path + ' ]]; then exit 77; fi')
                def run(action, script=body, status=0):
                    result = subprocess.run(['bash', '-c', script, 'test', action, '1000', '1'], cwd=root,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, status, result.stderr)
                target = root / path
                for retry in (False, True):
                    run('install', stop, 77)
                    self.assertTrue(target.is_file())
                    if retry:
                        run('install')
                    run('uninstall')
                    self.assertFalse(target.exists())
                    self.assertFalse(list(root.rglob('.oninix.??????')))
                run('install', stop, 77)
                replacement = root / 'admin'
                replacement.write_bytes(target.read_bytes())
                replacement.chmod(target.stat().st_mode)
                replacement.replace(target)
                run('uninstall')
                self.assertTrue(target.is_file())

    def test_uninstall_preserves_replaced_default_target(self):
        install = (ROOT / 'oninix-install').read_text()
        body = install.split("<<'ROOT'\n", 1)[1].split('\nROOT\n', 1)[0]
        body = body.replace('/var/lib/', './var/lib/').replace('/usr/', './usr/').replace('/etc/', './etc/')
        body = """systemctl() {
            case "$1" in
                show) echo sddm.service ;;
                get-default) basename "$(readlink "$default_target")" ;;
                set-default) ln -sfnT "./units/$2" "$default_target" ;;
            esac
        }
        """ + body
        for override in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / 'etc/systemd/system/default.target'
                target.parent.mkdir(parents=True)
                target.symlink_to('./units/multi-user.target')
                (root / 'etc/group').touch()
                (root / 'etc/passwd').touch()
                def run(action):
                    subprocess.run(['bash', '-ec', body, 'test', action, '1000', '1'], cwd=root, check=True)
                run('install')
                self.assertEqual(os.readlink(target), './units/graphical.target')
                if override:
                    target.unlink()
                    target.symlink_to('./custom/graphical.target')
                run('uninstall')
                expected = './custom/graphical.target' if override else './units/multi-user.target'
                self.assertEqual(os.readlink(target), expected)

    def test_idle_override_refuses_existing_directory(self):
        source = (ROOT / 'nix/layer/oninix-layer-compositor').read_text()
        start = source.index('mkdir -p -- "$(dirname')
        snippet = source[start:source.index('systemctl --user daemon-reload', start)]
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / 'oninix-layer.conf'
            directory.mkdir()
            result = subprocess.run(['sh', '-ec', snippet], cwd=tmp, capture_output=True,
                                    env=dict(os.environ, idle_dropin=str(directory), idle_override='test.conf'))
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(list(directory.iterdir()))

    def test_early_sddm_rollback_and_retry(self):
        install = (ROOT / 'oninix-install').read_text()
        body = install.split("<<'ROOT'\n", 1)[1].split('\nROOT\n', 1)[0]
        body = body.replace('/var/lib/', './var/lib/').replace('/usr/', './usr/').replace('/etc/', './etc/')
        body = """systemctl() {
            echo "$*" >> calls
            case "$1" in
                show) echo sddm.service ;;
                get-default) echo multi-user.target ;;
            esac
        }
        """ + body
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry = root / 'var/lib/oninix-layer'
            registry.mkdir(parents=True)
            marker = registry / 'sddm-pending'
            marker.write_text('1000\n')
            def run(action, uid='1000'):
                subprocess.run(['bash', '-ec', body, 'test', action, uid, '0'], cwd=root, check=True)
            run('uninstall', '1001')
            self.assertTrue(marker.exists())
            run('uninstall')
            self.assertIn('disable sddm.service', (root / 'calls').read_text())
            self.assertFalse(marker.exists())
            marker.write_text('1000\n')
            (root / 'etc').mkdir()
            (root / 'etc/group').touch()
            (root / 'etc/passwd').touch()
            directory = root / 'usr/local/libexec'
            directory.mkdir(mode=0o711, parents=True)
            directory.chmod(0o711)
            run('install')
            self.assertEqual(directory.stat().st_mode & 0o777, 0o711)
            self.assertIn('set-default graphical.target', (root / 'calls').read_text())
            self.assertFalse(marker.exists())
            launcher = directory / 'oninix-layer-session'
            launcher.write_text('admin override')
            result = subprocess.run(['bash', '-ec', body, 'test', 'install', '1001', '0'],
                                    cwd=root, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((registry / '1001').exists())
            run('uninstall')
            self.assertEqual(launcher.read_text(), 'admin override')
            self.assertFalse((registry / 'require-receipts').exists())

    def test_ubuntu_partial_install_only_records_enabled_sddm(self):
        install = (ROOT / 'oninix-install').read_text()
        fragment = install.split("DEBIAN_FRONTEND=noninteractive bash -ec '", 1)[1].split("' bash ", 1)[0]
        fragment = fragment.replace('/var/lib/', './var/lib/')
        for enabled in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                script = """
                apt-get() { return 73; }
                systemctl() {
                    case "$1" in
                        cat) return 1 ;;
                        show) echo sddm.service ;;
                        is-enabled) test "$ENABLED" = yes ;;
                    esac
                }
                """ + fragment
                result = subprocess.run(['bash', '-ec', script, 'test', '1', '1000'], cwd=tmp,
                                        env=dict(os.environ, ENABLED='yes' if enabled else 'no'))
                self.assertEqual(result.returncode, 73)
                pending = Path(tmp) / 'var/lib/oninix-layer/sddm-pending'
                self.assertEqual(pending.exists(), enabled)

    def test_sddm_build_accounts_and_admin_overrides(self):
        install = (ROOT / 'oninix-install').read_text()
        setup = install[install.index('hidden=/etc/sddm'):install.index('if [[ $action == uninstall && ! -d $registry')]
        cleanup = install[install.index('        if matches "$hidden"'):install.index('        mv -T -- "$registry/$uid"')]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            etc = root / 'etc'
            etc.mkdir()
            (etc / 'group').write_text('nixbld:x:30000:nixbld1,nixbld2\n')
            (etc / 'passwd').write_text('nixbld1:x:30001:30000::/var/empty:/sbin/nologin\n'
                                        'nixbld2:x:30002:30000::/var/empty:/usr/sbin/nologin\n'
                                        'nixbld3:x:30003:30000::/var/empty:/bin/bash\n'
                                        'nixbld4:x:30004:50000::/var/empty:/sbin/nologin\n'
                                        'human:x:1000:30000::/home/human:/bin/bash\n')
            script = setup.replace('/etc/', './etc/').replace('/usr/lib/', './usr/lib/')
            def run(action):
                subprocess.run(['bash', '-euc', script + action], cwd=root, check=True,
                               env=dict(os.environ, registry=tmp, temp=tmp, uid="1000"))
            target = etc / 'sddm.conf.d/60-oninix-build-users.conf'
            run('hide_build_users')
            self.assertEqual(target.read_text(), '[Users]\nHideUsers=nixbld1,nixbld2\n')
            run(cleanup)
            self.assertFalse(target.exists())
            (etc / 'sddm.conf').write_text('[Users]\nHideUsers=local\n')
            run('hide_build_users')
            self.assertFalse(target.exists())
            (etc / 'sddm.conf').unlink()
            run('hide_build_users')
            target.write_text('# local edit\n')
            run(cleanup)
            run('hide_build_users')
            self.assertEqual(target.read_text(), '# local edit\n')

class LayerDbusLinkTest(unittest.TestCase):
    SERVICES = {
        'org.freedesktop.FileManager1.service': 'org.freedesktop.FileManager1',
        'org.freedesktop.impl.portal.desktop.folio.service': 'org.freedesktop.impl.portal.desktop.folio',
    }

    def setup_home(self, home: Path) -> Path:
        session = home / 'state/oninix/layer/profile/share/oninix-layer/dbus-1/services'
        session.mkdir(parents=True)
        for file, name in self.SERVICES.items():
            (session / file).write_text(f'[D-BUS Service]\nName={name}\nExec=/x/folio\n')
        stubs = home / 'bin'
        stubs.mkdir()
        busctl = stubs / 'busctl'
        busctl.write_text(f'#!/bin/sh\necho "$*" >> "{home / "busctl.log"}"\n')
        busctl.chmod(0o755)
        return session

    def layer_dbus(self, home: Path, action: str):
        env = dict(os.environ, HOME=str(home), XDG_STATE_HOME=str(home / 'state'),
                   XDG_DATA_HOME=str(home / 'data'), PATH=f"{home / 'bin'}:{os.environ['PATH']}")
        env.pop('ONINIX_LAYER_PROFILE', None)
        return subprocess.run(['sh', str(ROOT / 'nix/layer/oninix-layer-dbus'), action], env=env,
                              check=True, capture_output=True, text=True)

    def reloads(self, home: Path) -> int:
        log = home / 'busctl.log'
        return len(log.read_text().splitlines()) if log.exists() else 0

    def test_session_registers_on_start_and_removes_only_own_links_on_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            session = self.setup_home(home)
            dbus = home / 'data/dbus-1/services'
            self.layer_dbus(home, 'register')
            for name in self.SERVICES:
                self.assertEqual(os.readlink(dbus / name), str(session / name))
            self.assertEqual(self.reloads(home), 1)
            self.assertIn('org.freedesktop.DBus ReloadConfig', (home / 'busctl.log').read_text())
            self.layer_dbus(home, 'register')
            self.assertEqual(self.reloads(home), 1)
            unrelated = dbus / 'org.example.Other.service'
            unrelated.write_text('[D-BUS Service]\nName=org.example.Other\n')
            foreign = dbus / 'foreign.service'
            foreign.symlink_to(home / 'elsewhere.service')
            self.layer_dbus(home, 'unregister')
            self.assertEqual(sorted(p.name for p in dbus.iterdir()), ['foreign.service', 'org.example.Other.service'])
            self.assertEqual(self.reloads(home), 2)
            self.layer_dbus(home, 'unregister')
            self.assertEqual(self.reloads(home), 2)

    def test_existing_user_services_are_never_clobbered(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.setup_home(home)
            dbus = home / 'data/dbus-1/services'
            dbus.mkdir(parents=True)
            own_same_file = dbus / 'org.freedesktop.impl.portal.desktop.folio.service'
            own_same_file.write_text('user')
            own_same_name = dbus / 'org.kde.dolphin.FileManager1.service'
            own_same_name.write_text('[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec=/usr/bin/dolphin\n')
            out = self.layer_dbus(home, 'register')
            self.assertIn('keeping existing', out.stderr)
            self.assertEqual(own_same_file.read_text(), 'user')
            self.assertFalse((dbus / 'org.freedesktop.FileManager1.service').exists())
            self.assertEqual(self.reloads(home), 0)
            self.layer_dbus(home, 'unregister')
            self.assertEqual(own_same_file.read_text(), 'user')
            self.assertTrue(own_same_name.exists())

    def test_stale_store_links_are_replaced_and_cleaned(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            session = self.setup_home(home)
            dbus = home / 'data/dbus-1/services'
            dbus.mkdir(parents=True)
            stale = dbus / 'org.freedesktop.FileManager1.service'
            stale.symlink_to('/nix/store/aaaa-oninix-layer-integration/share/oninix-layer/dbus-1/services/org.freedesktop.FileManager1.service')
            self.layer_dbus(home, 'register')
            self.assertEqual(os.readlink(stale), str(session / stale.name))

            script = (ROOT / 'oninix-install').read_text()
            functions = ''.join(re.search(rf'^{name}\(\) {{.*?^}}$', script, re.M | re.S)[0] + '\n'
                                for name in ('log', 'unlink_dbus_services'))
            stale.unlink()
            stale.symlink_to('/nix/store/bbbb-oninix-layer-integration/share/oninix-layer/dbus-1/services/org.freedesktop.FileManager1.service')
            prelude = f'dbus_dir={str(dbus)!r}\nsession_dbus={str(session)!r}\n'
            subprocess.run(['bash', '-c', prelude + functions + 'unlink_dbus_services'], check=True)
            self.assertEqual(list(dbus.iterdir()), [])

    def test_layer_unit_links_roundtrip_including_dangling_caldash(self):
        install = (ROOT / 'oninix-install').read_text()
        link = install[install.index('for file in "$session_units"/*; do'):install.index('if ! layer_session_active; then')]
        unlink = install[install.index('    for unit in "$unit_dir"/*; do'):install.index('    unlink_dbus_services\n')]
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            session = home / 'layer/user'
            units = home / 'config/systemd/user'
            session.mkdir(parents=True)
            units.mkdir(parents=True)
            settings = home / 'config/settings'
            settings.write_text('custom')
            (units / 'unrelated.service').symlink_to(settings)
            (units / 'oninix-other.service').write_text('custom')
            env = dict(os.environ, HOME=tmp, unit_dir=str(units), session_units=str(session))
            names = ('oninix-panel.service', 'caldash.service', 'caldash.timer')
            for _ in range(2):
                for name in names:
                    (session / name).touch()
                subprocess.run(['bash', '-euc', link], env=env, check=True)
                self.assertTrue(all((units / name).is_symlink() for name in names))
                (session / 'caldash.service').unlink()
                subprocess.run(['bash', '-euc', unlink], env=env, check=True)
                self.assertFalse(any((units / name).is_symlink() for name in names))
                self.assertEqual((units / 'unrelated.service').read_text(), 'custom')
                self.assertEqual((units / 'oninix-other.service').read_text(), 'custom')
                self.assertEqual(settings.read_text(), 'custom')

    def test_install_and_compositor_wire_session_scoped_registration(self):
        install = (ROOT / 'oninix-install').read_text()
        self.assertNotIn('link_dbus_services\n', install.replace('unlink_dbus_services\n', ''))
        self.assertNotIn('ln -s -- "$file" "$link"', install)
        self.assertRegex(install, r'if ! layer_session_active; then\n    unlink_dbus_services')
        compositor = (ROOT / 'nix/layer/oninix-layer-compositor').read_text()
        cleanup = re.search(r'^cleanup\(\) \{.*?^\}$', compositor, re.M | re.S)[0]
        self.assertIn('"$layer_dbus" unregister', cleanup)
        self.assertLess(compositor.index("HUP INT TERM"), compositor.index('"$layer_dbus" register'))
        self.assertLess(compositor.index('"$layer_dbus" register'), compositor.index('--config "$config"'))
        self.assertIn('oninix-layer-dbus', (ROOT / 'nix/layer/package.nix').read_text())

    def test_layer_ships_session_scoped_folio_defaults(self):
        package = (ROOT / 'nix/layer/package.nix').read_text()
        self.assertIn(' hyprsunset ', package)
        self.assertIn('org.freedesktop.impl.portal.FileChooser=folio;gtk', package)
        self.assertIn('inode/directory=folio.desktop', package)
        self.assertIn('share/xdg-desktop-portal/hyprland-portals.conf', package)
        self.assertIn('share/applications/hyprland-mimeapps.list', package)
        self.assertIn('XDG_DATA_DIRS', (ROOT / 'nix/layer/oninix-layer-ready').read_text())
        install = (ROOT / 'oninix-install').read_text()
        self.assertNotIn('mimeapps.list', install)
        self.assertNotIn('portals.conf', install)

if __name__ == '__main__':
    unittest.main()
