import errno
import importlib.util
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

GUARD = Path(__file__).resolve().parents[1] / 'greeter-guard.py'
spec = importlib.util.spec_from_file_location('greeter_guard', GUARD)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

def outcome(**changes):
    facts = dict(launched=False, started=True, elapsed=60, client_status=0, min_seconds=5)
    facts.update(changes)
    return guard.classify(**facts)

class CounterRules(unittest.TestCase):
    def test_launch_is_ok_whatever_else_happened(self):
        self.assertEqual(outcome(launched=True), guard.OK)
        self.assertEqual(outcome(launched=True, started=False, elapsed=1, client_status=139), guard.OK)

    def test_missing_marker_early_exit_and_crash_are_broken(self):
        self.assertEqual(outcome(started=False), guard.BROKEN)
        self.assertEqual(outcome(elapsed=4.9), guard.BROKEN)
        self.assertEqual(outcome(client_status=139), guard.BROKEN)
        self.assertEqual(outcome(client_status=1), guard.BROKEN)
        self.assertEqual(outcome(client_status=None), guard.BROKEN)
        self.assertEqual(outcome(timed_out=True, stopping=True), guard.BROKEN)

    def test_a_late_quiet_exit_or_an_outside_stop_is_neutral(self):
        self.assertEqual(outcome(), guard.NEUTRAL)
        self.assertEqual(outcome(client_status=143), guard.NEUTRAL)
        self.assertEqual(outcome(stopping=True, started=False, elapsed=1, client_status=None), guard.NEUTRAL)

    def test_counter_arithmetic_and_fallback_threshold(self):
        self.assertEqual(guard.next_count(2, guard.BROKEN), 3)
        self.assertEqual(guard.next_count(2, guard.NEUTRAL), 2)
        self.assertEqual(guard.next_count(2, guard.OK), 0)
        self.assertFalse(guard.use_fallback(2, 3))
        self.assertTrue(guard.use_fallback(3, 3))
        self.assertTrue(guard.use_fallback(7, 3))

    def test_counter_file_missing_is_zero_and_anything_else_unreadable_is_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            counter = Path(folder) / 'failures'
            self.assertEqual(guard.read_count(counter), 0)
            for damaged in ('not a number\n', '-4\n', ''):
                counter.write_text(damaged)
                with self.assertRaises(guard.StateError):
                    guard.read_count(counter)
            guard.write_number(counter, 2)
            self.assertEqual(counter.read_text(), '2\n')
            self.assertEqual(guard.read_count(counter), 2)
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ['failures'])
            with self.assertRaises(guard.StateError):
                guard.read_count(folder)
            with self.assertRaises(guard.StateError):
                guard.write_number(Path(folder) / 'absent/failures', 1)
            with self.assertRaises(guard.StateError):
                guard.prepare_run(counter / 'run')

    def test_watch_deadlines(self):
        def reason(**changes):
            facts = dict(now=100, begun=0, started=True, beat_at=95, launched_at=None,
                         startup_timeout=30, heartbeat_timeout=20, exit_timeout=10)
            facts.update(changes)
            return guard.watch(**facts)
        self.assertIsNone(reason())
        self.assertIsNone(reason(now=20, started=False, beat_at=None))
        self.assertEqual(reason(now=31, started=False, beat_at=None), 'no login screen')
        self.assertEqual(reason(beat_at=79), 'login screen stopped responding')
        self.assertIsNone(reason(compositor_at=90))
        self.assertEqual(reason(compositor_at=79), 'compositor stopped responding')
        self.assertIsNone(reason(present_at=90))
        self.assertEqual(reason(present_at=79), 'display stopped presenting')
        self.assertIsNone(reason(beat_at=10, compositor_at=10, present_at=10, launched_at=95))
        self.assertEqual(reason(launched_at=89), 'lingering')
        self.assertIsNone(reason(beat_at=10, compositor_at=10, present_at=10, client_exited_at=95))
        self.assertEqual(reason(client_exited_at=89), 'login client exited without a session')
        self.assertEqual(reason(launched_at=89, client_exited_at=89), 'lingering')

    def test_wayland_probe_handles_socket_creation_error_and_short_done(self):
        probe = guard.WaylandSyncProbe()
        with mock.patch.object(guard.socket, 'socket', side_effect=OSError(errno.ENFILE, 'table full')):
            probe.start('/tmp/ignored', 1.0)
        self.assertIsNone(probe.sock)

        left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            left.setblocking(False)
            probe.sock = left
            probe.connecting = False
            probe.outbox = b''
            right.sendall(struct.pack('=II', 2, (8 << 16) | 0))
            self.assertFalse(probe.poll())
            self.assertIsNone(probe.sock)
        finally:
            right.close()
            left.close()

def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True

class GuardRuns(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        self.state, self.run_dir = root / 'state', root / 'run'
        self.state.mkdir()
        self.counter = self.state / 'failures'
        self.fallback = root / 'fallback'
        self.fallback.write_text(f'#!/bin/sh\necho fallback > "{root}/fallback-ran"\n')
        self.fallback.chmod(0o700)
        self.fallback_ran = root / 'fallback-ran'
        self.ran = root / 'graphical-ran'

    def command(self, script, *options):
        script = f'touch "{self.ran}"; ' + script
        client = [sys.executable, str(GUARD), 'client', '--run', str(self.run_dir), '--', '/bin/sh', '-c', script]
        return [sys.executable, str(GUARD), 'run', '--state', str(self.state), '--run', str(self.run_dir),
                '--fallback', str(self.fallback), '--min-seconds', '0.3', '--startup-timeout', '5',
                '--kill-grace', '1', *options, '--', *client]

    def guard(self, script, *options, **env):
        return subprocess.run(self.command(script, *options), capture_output=True, text=True, timeout=30,
                              env=dict(os.environ, RUN=str(self.run_dir), **env))

    def test_third_broken_start_goes_straight_to_the_fallback_and_stays_there(self):
        for expected in (1, 2):
            result = self.guard('exit 3')
            self.assertEqual(result.returncode, 3, result.stderr)
            self.assertEqual(self.counter.read_text(), f'{expected}\n')
            self.assertFalse(self.fallback_ran.exists())
        result = self.guard('exit 3')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.fallback_ran.exists())
        self.assertEqual(self.counter.read_text(), '3\n')
        self.fallback_ran.unlink()
        self.ran.unlink()
        result = self.guard('exit 0')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.fallback_ran.exists())
        self.assertFalse(self.ran.exists())
        self.assertIn('rm ' + str(self.counter), result.stderr)
        self.assertEqual(self.counter.read_text(), '3\n')

    def test_a_launched_session_resets_the_counter(self):
        guard.write_number(self.counter, 2)
        result = self.guard('touch "$RUN/started" "$RUN/launched"')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.counter.read_text(), '0\n')

    def test_stale_markers_of_the_previous_start_do_not_count_as_a_launch(self):
        self.run_dir.mkdir()
        for name in ('started', 'launched', 'heartbeat'):
            (self.run_dir / name).write_text('1\n')
        self.assertNotEqual(self.guard('exit 0').returncode, 0)
        self.assertEqual(self.counter.read_text(), '1\n')

    def test_an_early_exit_and_a_crash_after_start_both_count(self):
        self.assertEqual(self.guard('touch "$RUN/started"', '--min-seconds', '5').returncode, 1)
        self.assertEqual(self.counter.read_text(), '1\n')
        crash = (
            'touch "$RUN/started"; sleep 0.6; '
            f'exec "{sys.executable}" -c '
            '\'import ctypes, os, signal; rc = ctypes.CDLL(None).prctl(4, 0, 0, 0, 0); '
            'raise SystemExit(1) if rc != 0 else os.kill(os.getpid(), signal.SIGSEGV)\''
        )
        self.assertEqual(self.guard(crash).returncode, 139)
        self.assertEqual(self.counter.read_text(), '2\n')

    def test_a_quiet_exit_after_running_changes_nothing(self):
        guard.write_number(self.counter, 1)
        self.assertEqual(self.guard('touch "$RUN/started"; sleep 0.6').returncode, 0)
        self.assertEqual(self.counter.read_text(), '1\n')

    def assert_only_fallback(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.fallback_ran.exists(), result.stderr)
        self.assertFalse(self.ran.exists())
        self.assertIn('lockout state unusable', result.stderr)

    def test_a_damaged_counter_runs_the_fallback(self):
        self.counter.write_bytes(b'\xffgarbage\n')
        self.assert_only_fallback(self.guard('exit 0'))

    def test_a_fifo_counter_runs_the_fallback_without_blocking(self):
        os.mkfifo(self.counter)
        self.assert_only_fallback(self.guard('exit 0'))

    @unittest.skipIf(os.geteuid() == 0, 'root ignores directory permissions')
    def test_an_unwritable_state_directory_runs_the_fallback(self):
        self.state.chmod(0o500)
        self.addCleanup(self.state.chmod, 0o700)
        self.assert_only_fallback(self.guard('exit 0'))

    def test_a_missing_state_directory_runs_the_fallback(self):
        self.state.rmdir()
        self.assert_only_fallback(self.guard('exit 0'))

    def test_a_run_directory_that_cannot_be_prepared_runs_the_fallback(self):
        self.run_dir.write_text('in the way\n')
        self.assert_only_fallback(self.guard('exit 0'))

    def test_a_stale_marker_that_cannot_be_unlinked_runs_the_fallback(self):
        (self.run_dir / 'heartbeat').mkdir(parents=True)
        self.assert_only_fallback(self.guard('exit 0'))

    @unittest.skipIf(os.geteuid() == 0, 'root ignores directory permissions')
    def test_an_existing_read_only_runtime_directory_runs_the_fallback(self):
        guard.prepare_run(self.run_dir)
        self.run_dir.chmod(0o500)
        self.addCleanup(self.run_dir.chmod, 0o700)
        self.assert_only_fallback(self.guard('exit 0'))

    def test_a_marker_state_error_after_start_goes_straight_to_fallback(self):
        result = self.guard(f'touch "$RUN/started"; exit {os.EX_IOERR}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.fallback_ran.exists())
        self.assertIn('lockout state unusable', result.stderr)

    @unittest.skipIf(os.geteuid() == 0, 'root ignores directory permissions')
    def test_a_runtime_directory_that_stops_accepting_status_goes_to_fallback(self):
        self.addCleanup(self.run_dir.chmod, 0o700)
        result = self.guard('touch "$RUN/started"; chmod 500 "$RUN"; exit 3')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.fallback_ran.exists())
        self.assertIn('lockout state unusable', result.stderr)

    @unittest.skipIf(os.geteuid() == 0, 'root ignores directory permissions')
    def test_a_counter_that_stops_being_writable_ends_in_the_fallback(self):
        result = self.guard(f'chmod 500 "{self.state}"; exit 3')
        self.addCleanup(self.state.chmod, 0o700)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.fallback_ran.exists())
        self.assertIn('lockout state unusable', result.stderr)

    def test_a_fallback_that_cannot_run_is_reported(self):
        guard.write_number(self.counter, 3)
        self.fallback.unlink()
        result = self.guard('exit 0')
        self.assertEqual(result.returncode, 1)
        self.assertIn('cannot run the text fallback', result.stderr)
        self.assertFalse(self.ran.exists())

    def test_a_login_screen_that_never_appears_is_stopped_with_its_whole_tree(self):
        deaf = 'sh -c \'trap "" TERM; echo $$ > "$RUN/deaf.pid"; exec sleep 60\' & sleep 60'
        began = time.monotonic()
        result = self.guard(deaf, '--startup-timeout', '0.7')
        self.assertLess(time.monotonic() - began, 15)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('no login screen', result.stderr)
        self.assertNotIn('could not be stopped', result.stderr)
        self.assertEqual(self.counter.read_text(), '1\n')
        self.assertFalse(alive(int((self.run_dir / 'deaf.pid').read_text())))

    def test_fallback_sees_no_compositor_descendant(self):
        guard.write_number(self.counter, 2)
        self.fallback.write_text(
            '#!/bin/sh\n'
            f'if kill -0 "$(cat "{self.run_dir}/deaf.pid")" 2>/dev/null; then exit 7; fi\n'
            f'touch "{self.fallback_ran}"\n'
        )
        deaf = 'sh -c \'trap "" TERM; echo $$ > "$RUN/deaf.pid"; exec sleep 60\' & sleep 60'
        result = self.guard(deaf, '--startup-timeout', '0.7')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.fallback_ran.exists())
        self.assertEqual(self.counter.read_text(), '3\n')

    def test_a_screen_whose_heartbeat_stops_is_stopped_and_counted(self):
        script = 'touch "$RUN/started"; for i in 1 2 3; do echo $i > "$RUN/heartbeat"; sleep 0.2; done; sleep 60'
        result = self.guard(script, '--heartbeat-timeout', '0.8')
        self.assertIn('login screen stopped responding', result.stderr)
        self.assertEqual(self.counter.read_text(), '1\n')

    def test_a_beating_screen_is_left_alone(self):
        guard.write_number(self.counter, 1)
        script = 'touch "$RUN/started"; for i in 1 2 3 4 5 6 7 8 9 10; do echo $i > "$RUN/heartbeat"; sleep 0.2; done'
        result = self.guard(script, '--heartbeat-timeout', '1.2')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(self.counter.read_text(), '1\n')

    def test_a_greeter_that_lingers_after_the_launch_is_stopped_and_still_a_success(self):
        guard.write_number(self.counter, 2)
        began = time.monotonic()
        result = self.guard('touch "$RUN/started" "$RUN/launched"; sleep 60', '--exit-timeout', '0.5')
        self.assertLess(time.monotonic() - began, 15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('lingering', result.stderr)
        self.assertEqual(self.counter.read_text(), '0\n')

    def test_without_a_reachable_greetd_nothing_graphical_starts_and_it_counts(self):
        env = {key: value for key, value in os.environ.items() if key != 'GREETD_SOCK'}
        result = subprocess.run(self.command('exit 0', '--check-greetd'), capture_output=True, text=True,
                                timeout=30, env=env)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertFalse(self.ran.exists())
        self.assertEqual(self.counter.read_text(), '1\n')
        result = self.guard('exit 0', '--check-greetd', GREETD_SOCK=str(self.state / 'absent.sock'))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertFalse(self.ran.exists())
        self.assertEqual(self.counter.read_text(), '2\n')

    def test_a_listening_greetd_socket_allows_the_graphical_start(self):
        with socket.socket(socket.AF_UNIX) as server:
            try:
                server.bind(str(self.state / 'g.sock'))
            except PermissionError:
                self.skipTest('sandbox prohibits binding UNIX sockets')
            server.listen(1)
            result = self.guard('touch "$RUN/started" "$RUN/launched"', '--check-greetd',
                                GREETD_SOCK=str(self.state / 'g.sock'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.ran.exists())
        self.assertEqual(self.counter.read_text(), '0\n')

    def test_being_stopped_from_outside_takes_the_tree_down_and_is_not_a_broken_start(self):
        guard.write_number(self.counter, 1)
        script = 'touch "$RUN/started"; sleep 60 & echo $! > "$RUN/inner.pid"; wait'
        process = subprocess.Popen(self.command(script), stderr=subprocess.PIPE,
                                   env=dict(os.environ, RUN=str(self.run_dir)))
        deadline = time.monotonic() + 10
        while not (self.run_dir / 'inner.pid').exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(0.1)
        process.terminate()
        process.communicate(timeout=10)
        self.assertEqual(self.counter.read_text(), '1\n')
        self.assertFalse(alive(int((self.run_dir / 'inner.pid').read_text())))

    def test_a_command_that_cannot_start_counts(self):
        result = subprocess.run([sys.executable, str(GUARD), 'run', '--state', str(self.state), '--run',
                                 str(self.run_dir), '--fallback', str(self.fallback), '--',
                                 str(self.run_dir / 'absent')], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.counter.read_text(), '1\n')

    def start_fake_wayland(self, *, freeze=False):
        sock_path = self.state / 'wayland-0'
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            server.bind(str(sock_path))
        except PermissionError:
            server.close()
            self.skipTest('sandbox prohibits binding UNIX sockets')
        server.listen(8)
        server.settimeout(0.1)
        stop = threading.Event()
        held = []

        def serve():
            while not stop.is_set():
                try:
                    conn, _ = server.accept()
                except TimeoutError:
                    continue
                except OSError:
                    break
                if freeze:
                    held.append(conn)
                    continue
                try:
                    conn.settimeout(1.0)
                    req = conn.recv(12)
                    if req == guard.WL_SYNC_REQ:
                        delete_id = struct.pack('=III', 1, (12 << 16) | 1, 2)
                        done = struct.pack('=III', 2, (12 << 16) | 0, 42)
                        conn.sendall(delete_id + done)
                except OSError:
                    pass
                finally:
                    conn.close()
            for conn in held:
                try:
                    conn.close()
                except OSError:
                    pass
            server.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        self.addCleanup(lambda: (stop.set(), thread.join(timeout=2)))
        return sock_path

    def test_a_responsive_wayland_compositor_passes_sync_probe(self):
        guard.write_number(self.counter, 1)
        sock_path = self.start_fake_wayland(freeze=False)
        script = 'touch "$RUN/started"; for i in 1 2 3 4 5 6 7 8 9 10; do echo $i > "$RUN/heartbeat"; sleep 0.2; done'
        result = self.guard(script, '--heartbeat-timeout', '1.2', '--check-wayland',
                            XDG_RUNTIME_DIR=str(self.state), WAYLAND_DISPLAY=sock_path.name)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(self.counter.read_text(), '1\n')

    def test_a_frozen_wayland_compositor_is_stopped_even_while_heartbeat_ticks(self):
        sock_path = self.start_fake_wayland(freeze=True)
        script = 'touch "$RUN/started"; i=0; while :; do i=$((i+1)); echo $i > "$RUN/heartbeat"; sleep 0.15; done'
        result = self.guard(script, '--heartbeat-timeout', '0.8', '--check-wayland',
                            XDG_RUNTIME_DIR=str(self.state), WAYLAND_DISPLAY=sock_path.name)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn('compositor stopped responding', result.stderr)
        self.assertEqual(self.counter.read_text(), '1\n')

    def test_missing_wayland_socket_fails_when_check_wayland_is_enabled(self):
        script = 'touch "$RUN/started"; i=0; while :; do i=$((i+1)); echo $i > "$RUN/heartbeat"; sleep 0.15; done'
        env = {k: v for k, v in os.environ.items() if k not in ('WAYLAND_DISPLAY', 'XDG_RUNTIME_DIR')}
        env['RUN'] = str(self.run_dir)
        result = subprocess.run(self.command(script, '--heartbeat-timeout', '0.8', '--check-wayland'),
                                capture_output=True, text=True, timeout=30, env=env)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn('compositor stopped responding', result.stderr)
        self.assertEqual(self.counter.read_text(), '1\n')

    def test_stale_present_marker_stops_greeter_even_while_heartbeat_and_sync_pass(self):
        sock_path = self.start_fake_wayland(freeze=False)
        script = (
            'echo 1 > "$RUN/presented"; touch "$RUN/started"; '
            'i=0; while :; do i=$((i+1)); echo $i > "$RUN/heartbeat"; sleep 0.15; done'
        )
        result = self.guard(script, '--heartbeat-timeout', '1.2', '--check-wayland', '--check-present',
                            XDG_RUNTIME_DIR=str(self.state), WAYLAND_DISPLAY=sock_path.name)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn('display stopped presenting', result.stderr)
        self.assertEqual(self.counter.read_text(), '1\n')

    def test_updating_present_marker_keeps_greeter_alive(self):
        guard.write_number(self.counter, 1)
        sock_path = self.start_fake_wayland(freeze=False)
        script = (
            'touch "$RUN/started"; '
            'for i in 1 2 3 4 5 6 7 8 9 10; do echo $i > "$RUN/heartbeat"; echo $i > "$RUN/presented"; sleep 0.2; done'
        )
        result = self.guard(script, '--heartbeat-timeout', '1.2', '--check-wayland', '--check-present',
                            XDG_RUNTIME_DIR=str(self.state), WAYLAND_DISPLAY=sock_path.name)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(self.counter.read_text(), '1\n')

    def test_inactive_vt_pauses_liveness_deadlines(self):
        vt_file = self.state / 'vt-active'
        vt_file.write_text('tty2\n')
        guard.write_number(self.counter, 1)
        script = 'touch "$RUN/started"; sleep 1.2'
        result = self.guard(script, '--heartbeat-timeout', '0.6', '--check-present',
                            '--vt-active-file', str(vt_file), XDG_VTNR='1')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(self.counter.read_text(), '1\n')

        vt_file.write_text('tty1\n')
        result = self.guard('touch "$RUN/started"; sleep 3', '--heartbeat-timeout', '0.6',
                            '--vt-active-file', str(vt_file), XDG_VTNR='1')
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn('login screen stopped responding', result.stderr)
        self.assertEqual(self.counter.read_text(), '2\n')

    def test_lingering_deaf_compositor_after_launch_is_killed_under_greetd_deadline(self):
        guard.write_number(self.counter, 2)
        deaf = 'sh -c \'trap "" TERM; echo $$ > "$RUN/deaf.pid"; exec sleep 60\' & touch "$RUN/started" "$RUN/launched"; sleep 60'
        client = [sys.executable, str(GUARD), 'client', '--run', str(self.run_dir), '--', '/bin/sh', '-c', deaf]
        cmd = [sys.executable, str(GUARD), 'run', '--state', str(self.state), '--run', str(self.run_dir),
               '--fallback', str(self.fallback), '--min-seconds', '0.3', '--kill-grace', '5', '--', *client]
        began = time.monotonic()
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15,
                                env=dict(os.environ, RUN=str(self.run_dir)))
        elapsed = time.monotonic() - began
        self.assertLess(elapsed, 4.5, f'took {elapsed:.2f}s: {result.stderr}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('lingering', result.stderr)
        self.assertEqual(self.counter.read_text(), '0\n')
        self.assertFalse(alive(int((self.run_dir / 'deaf.pid').read_text())))

    def test_ipc_writes_launched_on_start_session_success_without_qml(self):
        sock_path = self.state / 'greetd.sock'
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            server.bind(str(sock_path))
        except PermissionError:
            server.close()
            self.skipTest('sandbox prohibits binding UNIX sockets')
        server.listen(1)
        self.run_dir.mkdir(parents=True, exist_ok=True)

        def serve():
            try:
                conn, _ = server.accept()
                with conn:
                    for _ in range(2):
                        hdr = conn.recv(4)
                        if len(hdr) < 4:
                            return
                        size, = struct.unpack('=I', hdr)
                        conn.recv(size)
                        body = b'{"type":"success"}'
                        conn.sendall(struct.pack('=I', len(body)) + body)
                    conn.recv(1)
            finally:
                server.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        events = []
        launched_path = self.run_dir / 'launched'

        def spy_print(*a, **kw):
            text = ' '.join(str(x) for x in a)
            if '"type": "success"' in text or '"type":"success"' in text:
                events.append(('print_reply', launched_path.exists()))

        stdin_r, stdin_w = os.pipe()
        os.write(stdin_w, b'{"type":"start_session","cmd":["/bin/false"],"env":[]}\n')
        os.close(stdin_w)
        with os.fdopen(stdin_r, 'rb') as fake_stdin_buf:
            fake_stdin = mock.Mock(buffer=fake_stdin_buf)
            with mock.patch.dict(os.environ, {'GREETD_SOCK': str(sock_path), 'ONINIX_GREETER_RUN': str(self.run_dir)}), \
                 mock.patch.object(guard.sys, 'stdin', fake_stdin), \
                 mock.patch('builtins.print', side_effect=spy_print):
                rc = guard.run_ipc()
        self.assertEqual(rc, 0)
        self.assertTrue(launched_path.exists())
        self.assertEqual(events, [('print_reply', True)])

    def test_vt_return_tick_does_not_trip_remaining_startup_timeout(self):
        vt_file = self.state / 'vt-active'
        vt_file.write_text('tty1\n')
        times = iter([0.0, 0.95, 1.15, 2.50, 2.52, 2.53, 2.54, 2.55, 2.56])
        now_box = [0.0]

        def fake_clock():
            try:
                now_box[0] = next(times)
            except StopIteration:
                now_box[0] += 0.01
            return now_box[0]

        tick = [0]

        class FakeChild:
            pid = 999999

            def poll(self_inner):
                return 0 if tick[0] >= 4 else None

        def fake_sleep(_):
            tick[0] += 1
            if tick[0] == 1:
                vt_file.write_text('tty2\n')
            elif tick[0] == 2:
                vt_file.write_text('tty1\n')
            elif tick[0] == 3:
                (self.run_dir / 'started').write_text('1\n')
                (self.run_dir / 'launched').write_text('1\n')

        args = mock.Mock(
            state=str(self.state), run=str(self.run_dir), fallback=str(self.fallback),
            limit=3, min_seconds=0.3, startup_timeout=1.0, heartbeat_timeout=20.0,
            exit_timeout=1.5, kill_grace=1.0, check_greetd=False, check_wayland=False,
            check_present=False, vt_active_file=str(vt_file), command=['/bin/true'],
        )
        with mock.patch.dict(os.environ, {'XDG_VTNR': '1'}), \
             mock.patch.object(guard.subprocess, 'Popen', return_value=FakeChild()), \
             mock.patch.object(guard, 'stop_tree', return_value=True), \
             mock.patch.object(guard.signal, 'signal'):
            rc = guard.run_guard(args, clock=fake_clock, sleep=fake_sleep)
        self.assertEqual(rc, 0)
        self.assertEqual(self.counter.read_text(), '0\n')

    def test_lingering_compositor_after_client_exit_without_session_is_stopped(self):
        compositor = (
            'echo $$ > "$3/comp.pid"; '
            '"$1" "$2" client --run "$3" -- /bin/sh -c \'touch "$RUN/started"; exit 3\' || true; '
            'exec sleep 60'
        )
        cmd = [sys.executable, str(GUARD), 'run', '--state', str(self.state), '--run', str(self.run_dir),
               '--fallback', str(self.fallback), '--min-seconds', '0.3', '--startup-timeout', '5',
               '--exit-timeout', '0.4', '--kill-grace', '1', '--',
               '/bin/sh', '-c', compositor, 'sh', sys.executable, str(GUARD), str(self.run_dir)]
        began = time.monotonic()
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15,
                                env=dict(os.environ, RUN=str(self.run_dir)))
        self.assertLess(time.monotonic() - began, 10)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertIn('login client exited without a session', result.stderr)
        self.assertEqual(self.counter.read_text(), '1\n')
        self.assertFalse(alive(int((self.run_dir / 'comp.pid').read_text())))

    def test_client_exit_grace_does_not_mask_early_exit(self):
        times = iter([0.0, 4.0, 5.6, 5.7])
        now_box = [0.0]

        def fake_clock():
            try:
                now_box[0] = next(times)
            except StopIteration:
                now_box[0] += 0.1
            return now_box[0]

        stopped = [False]

        class FakeChild:
            pid = 999999

            def poll(self_inner):
                return -15 if stopped[0] else None

        def fake_stop(_child, _grace=5):
            stopped[0] = True
            return True

        def fake_sleep(_):
            pass

        args = mock.Mock(
            state=str(self.state), run=str(self.run_dir), fallback=str(self.fallback),
            limit=3, min_seconds=5.0, startup_timeout=30.0, heartbeat_timeout=20.0,
            exit_timeout=1.5, kill_grace=1.0, check_greetd=False, check_wayland=False,
            check_present=False, vt_active_file='', command=['/bin/true'],
        )
        orig_prepare = guard.prepare_run

        def prepare_and_exit(run_dir):
            orig_prepare(run_dir)
            (run_dir / 'started').write_text('1\n')
            (run_dir / 'client-status').write_text('0\n')

        with mock.patch.object(guard, 'prepare_run', side_effect=prepare_and_exit), \
             mock.patch.object(guard.subprocess, 'Popen', return_value=FakeChild()), \
             mock.patch.object(guard, 'stop_tree', side_effect=fake_stop), \
             mock.patch.object(guard, 'log') as mocked_log, \
             mock.patch.object(guard.signal, 'signal'):
            rc = guard.run_guard(args, clock=fake_clock, sleep=fake_sleep)
        self.assertEqual(rc, 143)
        self.assertEqual(self.counter.read_text(), '1\n')
        mocked_log.assert_any_call('login client exited without a session: stopping the greeter')

    def test_compositor_exited_before_timeout_log_is_silent(self):
        guard.write_number(self.counter, 1)
        times = iter([0.0, 1.0, 3.0, 3.1])
        now_box = [0.0]

        def fake_clock():
            try:
                now_box[0] = next(times)
            except StopIteration:
                now_box[0] += 0.1
            return now_box[0]

        polls = iter([None, None, None, 0, 0, 0])

        class FakeChild:
            pid = 999999

            def poll(self_inner):
                return next(polls, 0)

        args = mock.Mock(
            state=str(self.state), run=str(self.run_dir), fallback=str(self.fallback),
            limit=3, min_seconds=0.3, startup_timeout=30.0, heartbeat_timeout=20.0,
            exit_timeout=1.5, kill_grace=1.0, check_greetd=False, check_wayland=False,
            check_present=False, vt_active_file='', command=['/bin/true'],
        )
        orig_prepare = guard.prepare_run

        def prepare_and_exit(run_dir):
            orig_prepare(run_dir)
            (run_dir / 'started').write_text('1\n')
            (run_dir / 'client-status').write_text('0\n')

        with mock.patch.object(guard, 'prepare_run', side_effect=prepare_and_exit), \
             mock.patch.object(guard.subprocess, 'Popen', return_value=FakeChild()), \
             mock.patch.object(guard, 'stop_tree', return_value=True), \
             mock.patch.object(guard, 'log') as mocked_log, \
             mock.patch.object(guard.signal, 'signal'):
            rc = guard.run_guard(args, clock=fake_clock, sleep=lambda _: None)
        self.assertEqual(rc, 0)
        self.assertEqual(self.counter.read_text(), '1\n')
        mocked_log.assert_not_called()

    def test_compositor_exiting_shortly_after_client_keeps_clean_exit(self):
        guard.write_number(self.counter, 1)
        compositor = (
            '"$1" "$2" client --run "$3" -- /bin/sh -c \'touch "$RUN/started"; sleep 0.5\'; '
            'rc=$?; sleep 0.15; exit "$rc"'
        )
        cmd = [sys.executable, str(GUARD), 'run', '--state', str(self.state), '--run', str(self.run_dir),
               '--fallback', str(self.fallback), '--min-seconds', '0.3', '--startup-timeout', '5',
               '--exit-timeout', '1.5', '--kill-grace', '1', '--',
               '/bin/sh', '-c', compositor, 'sh', sys.executable, str(GUARD), str(self.run_dir)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15,
                                env=dict(os.environ, RUN=str(self.run_dir)))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(self.counter.read_text(), '1\n')

if __name__ == '__main__':
    unittest.main()
