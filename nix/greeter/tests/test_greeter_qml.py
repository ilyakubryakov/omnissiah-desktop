import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

GREETER = Path(__file__).resolve().parents[1]
UI = GREETER / 'quickshell'
THEME = GREETER / 'greeter-theme.json'
EMBLEM = GREETER.parent / 'boot/plymouth-emblem.png'
MOTION = """import QtQuick
import Quickshell

ShellRoot {
    FloatingWindow {
        implicitWidth: 1280
        implicitHeight: 720
        GreeterView { id: main; anchors.fill: parent }
        GreeterView { id: side; anchors.fill: parent; primary: false }
    }
    function strips(view) {
        return view.children.find(child => child.tick !== undefined).children.length - 1
    }
    Timer {
        running: main.windowLive
        interval: 250
        onTriggered: {
            const counts = [strips(main), strips(side)]
            main.primary = false
            main.primary = true
            Qt.callLater(() => {
                console.log("FACTS " + JSON.stringify(counts.concat(strips(main))))
                Qt.quit()
            })
        }
    }
}
"""

PROBLEM = re.compile(r'\b(WARN|ERROR|CRITICAL|FATAL)\b|qml:.*(Error|undefined)|is not a type|Unable to assign')

PROBE = """import QtQuick
import Quickshell

ShellRoot {
    FloatingWindow {
        implicitWidth: 1920
        implicitHeight: 1080
        GreeterView { id: main; anchors.fill: parent; primary: true; layouts: ["us", "ru"] }
        GreeterView { id: side; width: 2560; height: 720; primary: false; visible: false }
        GreeterView { id: tall; width: 5120; height: 2160; primary: true; visible: false }
    }
    function texts(item) {
        let found = item.text !== undefined && item.visible && item.opacity > 0 ? [item.text] : []
        for (const child of item.children) found = found.concat(texts(child))
        return found
    }
    function emblem(view) {
        const image = view.children.find(child => child.source !== undefined)
        return [image.x, image.y, image.width, image.height]
    }
    Timer {
        running: true
        interval: 300
        onTriggered: {
            Auth.submit("must not be sent anywhere")
            console.log("FACTS " + JSON.stringify({
                loaded: Theme.loaded, accent: String(Theme.accent), background: String(Theme.background),
                error: String(Theme.error), font: Theme.fontFamily, captionY: Theme.captionY,
                available: Auth.available, phase: Auth.phase, showing: main.showing, side: side.showing,
                texts: texts(main), sideTexts: texts(side), emblem: emblem(main), tallEmblem: emblem(tall),
                units: [Theme.unit(1080), Theme.unit(1440), Theme.unit(2160)],
            }))
            Qt.quit()
        }
    }
}
"""

DRIVER = """import QtQuick
import QtTest
import Quickshell

ShellRoot {
    id: root
    property var secrets: JSON.parse(Quickshell.env("PROBE_SECRETS"))
    property bool driving: false
    property bool cancelWithEscape: Quickshell.env("PROBE_ESCAPE") === "1"
    TestCase { id: keyboard; when: false }
    function next() {
        if (secrets.length === 0) { finish.start(); return }
        const secret = secrets[0]
        secrets = secrets.slice(1)
        Auth.submit(secret)
        console.log("EVENT " + JSON.stringify({submitted: true, phase: Auth.phase}))
    }
    LazyLoader { active: true; source: "WindowHost.qml" }
    Connections {
        target: Auth
        function onReadyChanged() { if (Auth.ready) start.start() }
        function onDenied() {
            console.log("EVENT " + JSON.stringify({denied: Auth.message, phase: Auth.phase, rejected: Auth.rejected}))
            const oldRequest = Auth.awaiting
            Auth.submit("must not be sent")
            console.log("EVENT " + JSON.stringify({blocked: Auth.awaiting === oldRequest && Auth.phase === "input"}))
        }
        function onCancellingChanged() {
            if (!Auth.cancelling) {
                console.log("EVENT " + JSON.stringify({cancelled: Auth.message}))
                start.start()
            }
        }
    }
    Timer {
        id: start
        interval: 50
        onTriggered: {
            root.next()
            if (root.cancelWithEscape && !root.driving) {
                root.driving = true
                escapeTimer.start()
            }
        }
    }
    Timer { id: escapeTimer; interval: 120; onTriggered: keyboard.keyClick(Qt.Key_Escape) }
    Timer { id: finish; interval: 300; onTriggered: Qt.quit() }
    Timer { running: true; interval: 14000; onTriggered: { console.log("EVENT " + JSON.stringify({stuck: Auth.phase})); Qt.quit() } }
}
"""

FAKE = """
import importlib.util
import json
import os
from pathlib import Path
import select
import struct
import sys
import threading
import time

spec = importlib.util.spec_from_file_location('guard', sys.argv[1])
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
script = json.loads(Path(sys.argv[2]).read_text())
requests = Path(sys.argv[3])
header = struct.Struct('=I')
read_request, write_request = os.pipe()
read_reply, write_reply = os.pipe()

def server():
    with os.fdopen(read_request, 'rb') as wire, os.fdopen(write_reply, 'wb') as replies:
        with requests.open('w') as log:
            for expected, response, delay in script:
                size = wire.read(4)
                if not size:
                    return
                request = json.loads(wire.read(header.unpack(size)[0]))
                print(json.dumps(request), file=log, flush=True)
                if request['type'] != expected:
                    return
                time.sleep(delay)
                if response is None:
                    wire.read(1)
                    return
                body = json.dumps(response).encode()
                replies.write(header.pack(len(body))[:2])
                replies.flush()
                replies.write(header.pack(len(body))[2:] + body)
                replies.flush()
            wire.read(1)

class PipeSocket:
    timeout = None
    def __init__(self, *_): pass
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def settimeout(self, value): self.timeout = value
    def connect(self, _): pass
    def fileno(self): return read_reply
    def recv(self, size):
        if self.timeout is not None and not select.select([read_reply], [], [], self.timeout)[0]:
            raise TimeoutError
        return os.read(read_reply, size)
    def sendall(self, data):
        with os.fdopen(write_request, 'wb', closefd=False) as wire:
            wire.write(data)

threading.Thread(target=server, daemon=True).start()
guard.socket.socket = PipeSocket
raise SystemExit(guard.run_ipc())
"""

SUCCESS = {'type': 'success'}
ASK = {'type': 'auth_message', 'auth_message_type': 'secret', 'auth_message': 'Password: '}
REFUSE = {'type': 'error', 'error_type': 'auth_error', 'description': 'pam_authenticate: AUTH_ERR'}
CANCEL_ERROR = {'type': 'error', 'error_type': 'error', 'description': 'Connection refused (os error 111)'}
LOGIN = [('create_session', ASK, 0), ('post_auth_message_response', SUCCESS, 0), ('start_session', SUCCESS, 0)]

class GreeterQmlTest(unittest.TestCase):
    def setUp(self):
        self.shell = shutil.which('quickshell')
        if not self.shell:
            self.skipTest('Quickshell required')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.ui = self.home / 'ui'
        shutil.copytree(UI, self.ui)
        self.run_dir = self.home / 'runtime/oninix-greeter'
        self.run_dir.mkdir(parents=True, mode=0o700)

    def env(self, **changes):
        runtime = self.home / 'runtime'
        env = dict(os.environ, HOME=str(self.home), XDG_RUNTIME_DIR=str(runtime),
                   XDG_CACHE_HOME=str(self.home / 'cache'), XDG_CONFIG_HOME=str(self.home / 'config'),
                   XDG_STATE_HOME=str(self.home / 'state'), XDG_DATA_HOME=str(self.home / 'data'),
                   QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', TZ='Europe/Berlin',
                   ONINIX_GREETER_THEME=str(THEME), ONINIX_GREETER_EMBLEM=str(EMBLEM),
                   ONINIX_GREETER_RUN=str(self.run_dir), ONINIX_GREETER_USER='nobody',
                   ONINIX_GREETER_SESSION='["/bin/false"]', ONINIX_GREETER_SYSTEMCTL='/bin/false',
                   ONINIX_GREETER_IPC=json.dumps([sys.executable, str(GREETER / 'greeter-guard.py'), 'ipc']),
                   ONINIX_GREETER_HOST='cage',
                   DBUS_SESSION_BUS_ADDRESS='unix:path=' + str(runtime / 'no-bus'))
        for key in ('WAYLAND_DISPLAY', 'DISPLAY', 'HYPRLAND_INSTANCE_SIGNATURE', 'GREETD_SOCK'):
            env.pop(key, None)
        for key, value in changes.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return env

    def probe(self, source=PROBE, ipc=None, **changes):
        config = self.ui / 'probe.qml'
        config.write_text(source)
        result = subprocess.run([self.shell, '--no-color', '-p', str(config)],
                                env=self.env(ONINIX_GREETER_IPC=ipc, **changes),
                                text=True, capture_output=True, timeout=20)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        facts = [line.split('FACTS ', 1)[1] for line in output.splitlines() if 'FACTS ' in line]
        self.assertEqual(len(facts), 1, output)
        return json.loads(facts[0]), output

    def problems(self, output):
        expected = ('This plugin does not support setting window masks', 'Failed to start IPC server on path')
        return [line for line in output.splitlines()
                if PROBLEM.search(line) and not any(text in line for text in expected)]

    def run_shell(self, seconds, after_ready=0.5, **changes):
        process = subprocess.Popen([self.shell, '--no-color', '-p', str(self.ui / 'shell.qml')],
                                   env=self.env(**changes), text=True, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + seconds
            while not (self.run_dir / 'started').exists() and time.monotonic() < deadline and process.poll() is None:
                time.sleep(0.1)
            time.sleep(after_ready)
            self.assertIsNone(process.poll(), 'the login screen exited on its own')
        finally:
            process.send_signal(signal.SIGTERM)
            try:
                output = process.communicate(timeout=10)[0]
            except subprocess.TimeoutExpired:
                process.kill()
                output = process.communicate()[0]
        return output

    def fake(self, script, *, greeting=SUCCESS):
        fake = self.home / 'fake.py'
        fake.write_text(FAKE)
        script_file = self.home / 'script.json'
        script_file.write_text(json.dumps([('cancel_session', greeting, 0), *script]))
        requests = self.home / 'requests.jsonl'
        command = json.dumps([sys.executable, str(fake), str(GREETER / 'greeter-guard.py'),
                              str(script_file), str(requests)])
        return requests, {'ONINIX_GREETER_IPC': command}

    def test_layer_host_parses_and_only_lacks_a_layer_shell_here(self):
        _, fake = self.fake([])
        output = self.run_shell(1.5, ONINIX_GREETER_HOST='hyprland', ONINIX_GREETER_LAYOUTS='us,ru',
                                ONINIX_GREETER_HYPRCTL='/bin/false', **fake)
        self.assertIn('No PanelWindow backend loaded', output)
        self.assertEqual([line for line in self.problems(output) if 'No PanelWindow backend loaded' not in line],
                         [], output)
        self.assertFalse((self.run_dir / 'started').exists())

    def test_shell_marks_a_presented_focused_frame_and_pulses_heartbeat(self):
        _, fake = self.fake([])
        output = self.run_shell(5, after_ready=2.3, **fake)
        ready = self.run_dir / 'started'
        heartbeat = self.run_dir / 'heartbeat'
        self.assertTrue(ready.exists(), output)
        self.assertGreater(heartbeat.stat().st_mtime_ns, ready.stat().st_mtime_ns, output)
        self.assertGreaterEqual(int(heartbeat.read_text().strip()), 2, output)
        self.assertFalse((self.run_dir / 'launched').exists())
        self.assertEqual(self.problems(output), [], output)

    def test_heartbeat_stops_when_login_window_becomes_unusable(self):
        harmless = """import QtQuick
import Quickshell

ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 1280
        implicitHeight: 720
        GreeterView { id: view; anchors.fill: parent; primary: true }
    }
    Connections {
        target: Auth
        function onReadyChanged() {
            if (Auth.ready) {
                console.log("BEAT_AT_START " + Auth.beatSequence)
                win.visible = false
                done.start()
            }
        }
    }
    Timer {
        id: done
        interval: 2600
        onTriggered: {
            console.log("BEAT_AT_END " + Auth.beatSequence + " USABLE " + view.uiUsable)
            Qt.quit()
        }
    }
    Timer { running: true; interval: 8000; onTriggered: Qt.quit() }
}
"""
        (self.ui / 'unusable.qml').write_text(harmless)
        _, fake = self.fake([])
        result = subprocess.run([self.shell, '--no-color', '-p', str(self.ui / 'unusable.qml')],
                                env=self.env(**fake), text=True, capture_output=True, timeout=20)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn('BEAT_AT_START 1', output)
        self.assertIn('BEAT_AT_END 1 USABLE false', output)
        self.assertEqual((self.run_dir / 'heartbeat').read_text().strip(), '1')
        self.assertEqual(self.problems(output), [], output)

    def test_palette_file_is_read_and_greetd_absence_is_a_clear_state(self):
        facts, output = self.probe()
        theme = json.loads(THEME.read_text())
        self.assertEqual(self.problems(output), [], output)
        self.assertTrue(facts['loaded'])
        for role in ('accent', 'background', 'error'):
            self.assertEqual(facts[role], theme['colors'][role])
        self.assertEqual(facts['font'], theme['metrics']['font_family'])
        self.assertEqual(facts['captionY'], theme['boot']['caption_y'])
        self.assertFalse(facts['available'])
        self.assertEqual((facts['phase'], facts['showing'], facts['side']), ('input', 'unavailable', 'emblem'))
        self.assertTrue(any('greetd unavailable' in text for text in facts['texts']), facts['texts'])
        self.assertIn('LOGIN SERVICE UNAVAILABLE', facts['texts'])
        self.assertEqual(facts['sideTexts'], [])

    def test_shell_exits_nonzero_for_absent_or_unusable_socket(self):
        for sock in (None, str(self.home / 'absent.sock')):
            with self.subTest(sock=sock):
                result = subprocess.run([self.shell, '--no-color', '-p', str(self.ui / 'shell.qml')],
                                        env=self.env(GREETD_SOCK=sock), capture_output=True, timeout=10)
                self.assertNotEqual(result.returncode, 0, result.stderr)
                self.assertFalse((self.run_dir / 'started').exists())

    def test_shell_never_marks_ready_when_a_listener_ignores_the_protocol_probe(self):
        requests, fake = self.fake([], greeting=None)
        result = subprocess.run([self.shell, '--no-color', '-p', str(self.ui / 'shell.qml')],
                                env=self.env(**fake), capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual([json.loads(line) for line in requests.read_text().splitlines()],
                         [{'type': 'cancel_session'}])
        self.assertFalse((self.run_dir / 'started').exists())

    def test_shell_reports_a_marker_write_failure_as_a_state_error(self):
        _, fake = self.fake([])
        (self.run_dir / 'heartbeat').mkdir()
        result = subprocess.run([self.shell, '--no-color', '-p', str(self.ui / 'shell.qml')],
                                env=self.env(**fake), capture_output=True, timeout=10)
        self.assertEqual(result.returncode, os.EX_IOERR, result.stderr)

    def drive(self, secrets, script, *, exit_code=0, **changes):
        (self.ui / 'driver.qml').write_text(DRIVER)
        requests, fake = self.fake(script)
        result = subprocess.run([self.shell, '--no-color', '-p', str(self.ui / 'driver.qml')],
                                env=self.env(PROBE_SECRETS=json.dumps(secrets), **fake, **changes),
                                text=True, capture_output=True, timeout=30)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, exit_code, output)
        events = [json.loads(line.split('EVENT ', 1)[1]) for line in output.splitlines() if 'EVENT ' in line]
        recorded = [json.loads(line) for line in requests.read_text().splitlines()]
        self.assertEqual(recorded[0], {'type': 'cancel_session'}, output)
        return events, recorded[1:], output

    def test_wrong_password_is_refused_and_the_right_one_launches_the_session(self):
        events, requests, output = self.drive(['wrong', 'right'], [
            ('create_session', ASK, 0), ('post_auth_message_response', REFUSE, 0),
            ('cancel_session', CANCEL_ERROR, 0.2), *LOGIN,
        ])
        self.assertEqual(events, [
            {'submitted': True, 'phase': 'busy'},
            {'denied': 'Access denied', 'phase': 'input', 'rejected': True},
            {'blocked': True},
            {'cancelled': 'Access denied'},
            {'submitted': True, 'phase': 'busy'},
        ], output)
        self.assertEqual(self.problems(output), [], output)
        self.assertEqual([r['type'] for r in requests],
                         ['create_session', 'post_auth_message_response',
                          'cancel_session',
                          'create_session', 'post_auth_message_response', 'start_session'])
        self.assertEqual({r['username'] for r in requests if r['type'] == 'create_session'}, {'nobody'})
        self.assertEqual(requests[-1], {'type': 'start_session', 'cmd': ['/bin/false'],
                                        'env': ['XDG_SESSION_TYPE=wayland']})
        self.assertTrue((self.run_dir / 'launched').exists())

    def test_a_second_or_visible_prompt_is_cancelled_with_a_message(self):
        events, requests, output = self.drive(['right'], [
            ('create_session', ASK, 0), ('post_auth_message_response', ASK, 0), ('cancel_session', SUCCESS, 0),
        ])
        self.assertEqual(events[1], {'denied': 'Unsupported sign-in prompt', 'phase': 'input', 'rejected': True})
        self.assertEqual(requests[-1]['type'], 'cancel_session')
        self.assertFalse((self.run_dir / 'launched').exists())

        events, requests, output = self.drive(['right'], [
            ('create_session', dict(ASK, auth_message_type='visible'), 0), ('cancel_session', SUCCESS, 0),
        ])
        self.assertEqual(events[1], {'denied': 'Unsupported sign-in prompt', 'phase': 'input', 'rejected': True})
        self.assertEqual([r['type'] for r in requests], ['create_session', 'cancel_session'])

    def test_a_greetd_error_returns_to_the_field(self):
        events, requests, output = self.drive(['right', 'right'], [
            ('create_session', CANCEL_ERROR, 0), ('cancel_session', SUCCESS, 0),
        ] * 2)
        refusals = [event for event in events if 'denied' in event]
        self.assertEqual(refusals, [{'denied': 'Sign-in failed, try again', 'phase': 'input', 'rejected': True}] * 2,
                         output)
        self.assertFalse((self.run_dir / 'launched').exists())

    def test_launch_without_a_reply_restores_input_with_error_then_exits(self):
        events, requests, output = self.drive(['right'], [
            *LOGIN[:2], ('start_session', None, 0),
        ], exit_code=1)
        self.assertEqual(events[1:], [
            {'denied': 'Session start timed out', 'phase': 'input', 'rejected': True},
            {'blocked': True},
        ], output)
        self.assertEqual(requests[-1]['type'], 'start_session')
        self.assertFalse((self.run_dir / 'launched').exists())

    def test_a_late_start_error_is_drained_then_cancelled_before_next_attempt(self):
        events, requests, output = self.drive(['right', 'right'], [
            *LOGIN[:2], ('start_session', CANCEL_ERROR, 4.4), ('cancel_session', CANCEL_ERROR, 0), *LOGIN,
        ])
        self.assertIn({'cancelled': 'Session start timed out'}, events, output)
        self.assertEqual([r['type'] for r in requests if r['type'] != 'post_auth_message_response'],
                         ['create_session', 'start_session', 'cancel_session', 'create_session', 'start_session'])
        self.assertTrue((self.run_dir / 'launched').exists())

    def test_a_late_accepted_launch_is_not_confused_with_a_new_attempt(self):
        events, requests, output = self.drive(['right', 'another'], [
            *LOGIN[:2], ('start_session', SUCCESS, 4.4),
        ])
        self.assertIn({'denied': 'Session start timed out', 'phase': 'input', 'rejected': True},
                      events, output)
        self.assertEqual([r['type'] for r in requests],
                         ['create_session', 'post_auth_message_response', 'start_session'])
        self.assertTrue((self.run_dir / 'launched').exists())

    def test_cancel_while_busy_drains_the_old_reply_before_retry(self):
        events, requests, output = self.drive(['old', 'right'], [
            ('create_session', ASK, 0.5), ('cancel_session', SUCCESS, 0), *LOGIN,
        ], PROBE_ESCAPE='1')
        self.assertIn({'cancelled': ''}, events, output)
        self.assertEqual([r['type'] for r in requests],
                         ['create_session', 'cancel_session', 'create_session',
                          'post_auth_message_response', 'start_session'])
        self.assertEqual(requests[-2]['response'], 'right')
        self.assertTrue((self.run_dir / 'launched').exists())

    def test_pending_probe_does_not_report_a_failed_connection(self):
        ipc = json.dumps([sys.executable, "-c", "import sys; sys.stdin.read()"])
        facts, output = self.probe(ipc=ipc)
        self.assertFalse(facts["available"])
        self.assertFalse(self.problems(output), output)
        self.assertNotIn("LOGIN SERVICE UNAVAILABLE", facts["texts"])
        self.assertFalse(any("greetd unavailable" in text for text in facts["texts"]))

    def test_columns_only_fall_once_on_the_active_screen(self):
        counts, output = self.probe(MOTION)
        self.assertFalse(self.problems(output), output)
        self.assertEqual(counts, [36, 0, 0])

    def test_emblem_sits_where_plymouth_draws_it(self):
        facts, _ = self.probe()
        boot = json.loads(THEME.read_text())['boot']
        for (x, y, width, height), (screen_w, screen_h) in ((facts['emblem'], (1920, 1080)),
                                                            (facts['tallEmblem'], (5120, 2160))):
            size = min(screen_w, screen_h) * boot['emblem_size']
            self.assertAlmostEqual(width, size, delta=1)
            self.assertAlmostEqual(x, (screen_w - size) / 2, delta=1)
            self.assertAlmostEqual(y, screen_h / 2 - screen_h * boot['emblem_rise'] - size / 2, delta=1)
        self.assertEqual(facts['units'], [1, 1.5, 2])

    def test_missing_theme_file_still_gives_a_screen(self):
        facts, output = self.probe(ONINIX_GREETER_THEME=None)
        self.assertFalse(facts['loaded'])
        self.assertIn('ONINIX_GREETER_THEME is not set', output)
        facts, output = self.probe(ONINIX_GREETER_THEME=str(self.home / 'absent.json'))
        self.assertFalse(facts['loaded'])
        self.assertIn('unreadable theme file', output)

    def test_sources_hold_no_colours_and_theme_matches_palette(self):
        import tomllib
        for path in sorted(UI.iterdir()):
            text = path.read_text()
            with self.subTest(path=path.name):
                self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,8}\b', text))
                self.assertIsNone(re.search(r'rgba?\(', text))
        theme = json.loads(THEME.read_text())
        palette = tomllib.loads((GREETER.parent / 'boot/brand-colors.toml').read_text())
        geometry = tomllib.loads((GREETER.parent / 'boot/geometry.toml').read_text())
        self.assertEqual(theme['colors']['background'], palette['dark_background'])
        self.assertEqual(theme['colors']['field'], palette['background'])
        self.assertEqual(theme['colors']['text'], palette['bright_foreground'])
        self.assertEqual(theme['colors']['soft'], palette['foreground'])
        self.assertEqual(theme['colors']['muted'], palette['muted'])
        self.assertEqual(theme['colors']['accent'], palette['accent'])
        self.assertEqual(theme['colors']['error'], palette['red'])
        self.assertEqual(theme['boot'], geometry['boot'])
        self.assertEqual(theme['metrics']['field_width'], geometry['login']['field_width'])
        self.assertEqual(theme['metrics']['field_height'], geometry['login']['field_height'])

    def test_hyprland_config_parses(self):
        lua = shutil.which('lua')
        if not lua:
            self.skipTest('lua required')
        subprocess.run([lua, '-e', f"assert(loadfile('{UI / 'hyprland.lua'}'))"], check=True, timeout=10)

if __name__ == '__main__':
    unittest.main()
