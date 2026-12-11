import argparse
import ctypes
import errno
import json
import os
from pathlib import Path
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import syslog
import tempfile
import time

OK, BROKEN, NEUTRAL = 'ok', 'broken', 'neutral'
STOPPED = {128 + signal.SIGTERM, 128 + signal.SIGINT, 128 + signal.SIGHUP}
MARKERS = ('started', 'heartbeat', 'presented', 'launched', 'client-status', 'wayland-socket')
RUNTIME_DIRS = ('cache', 'config', 'data', 'state')
HEADER = struct.Struct('=I')
MAX_FRAME = 1024 * 1024
WL_HEADER = struct.Struct('=II')
WL_SYNC_REQ = struct.pack('=III', 1, (12 << 16) | 0, 2)
WL_MAX_EVENT = 65536
WL_MAX_EVENTS = 64
PR_SET_CHILD_SUBREAPER = 36
CLIENT_STATE_ERROR = os.EX_IOERR

class StateError(Exception):
    """The counter or the run directory cannot be trusted."""

def read_number(path, missing):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as counter:
            if not stat.S_ISREG(os.fstat(counter.fileno()).st_mode):
                raise StateError(f'{path} is not a regular file')
            raw = counter.read(64)
    except FileNotFoundError:
        return missing
    except OSError as error:
        raise StateError(f'cannot read {path}: {error}') from error
    try:
        text = raw.strip()
        if len(raw) >= 64 or not text.isdigit():
            raise ValueError
        count = int(text)
    except ValueError:
        raise StateError(f'{path} is damaged') from None
    return count

def read_text(path, limit=512):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise StateError(f'{path} is not a regular file')
            raw = handle.read(limit + 1)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise StateError(f'cannot read {path}: {error}') from error
    if len(raw) > limit:
        raise StateError(f'{path} is damaged')
    try:
        return raw.decode('utf-8').strip()
    except UnicodeDecodeError:
        raise StateError(f'{path} is damaged') from None

def read_count(path):
    return read_number(path, missing=0)

def write_text(path, text):
    path = Path(path)
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, prefix=path.name + '.',
                                         delete_on_close=False) as scratch:
            scratch.write(text)
            scratch.flush()
            os.replace(scratch.name, path)
    except OSError as error:
        raise StateError(f'cannot write {path}: {error}') from error

def write_number(path, value):
    write_text(path, f'{value}\n')

def wayland_socket_path(env=None):
    source = os.environ if env is None else env
    display = source.get('WAYLAND_DISPLAY') or ''
    if not display:
        return None
    if os.path.isabs(display):
        return display
    runtime = source.get('XDG_RUNTIME_DIR') or ''
    return os.path.join(runtime, display) if runtime else None

def current_vt(env=None, stdin_fd=0):
    source = os.environ if env is None else env
    vtnr = (source.get('XDG_VTNR') or '').strip()
    if vtnr.isdigit() and int(vtnr) > 0:
        return f'tty{int(vtnr)}'
    try:
        name = os.ttyname(stdin_fd)
    except OSError:
        return None
    base = os.path.basename(name)
    if base.startswith('tty') and base[3:].isdigit():
        return base
    return None

def vt_is_active(my_vt, active_path=Path('/sys/class/tty/tty0/active')):
    if not my_vt or not active_path:
        return True
    try:
        active = Path(active_path).read_text(encoding='utf-8').strip()
    except OSError:
        return True
    if not active:
        return True
    return active == my_vt

def check_runtime_writable(run):
    try:
        with tempfile.NamedTemporaryFile(dir=run) as probe:
            probe.write(b'1\n')
            probe.flush()
    except OSError as error:
        raise StateError(f'cannot write or remove a marker in {run}: {error}') from error

def prepare_run(run):
    try:
        run.mkdir(parents=True, exist_ok=True, mode=0o700)
        for name in MARKERS:
            (run / name).unlink(missing_ok=True)
        for name in RUNTIME_DIRS:
            (run / name).mkdir(exist_ok=True, mode=0o700)
    except OSError as error:
        raise StateError(f'cannot prepare {run}: {error}') from error
    check_runtime_writable(run)

def use_fallback(count, limit):
    return count >= limit

def classify(*, launched, started, elapsed, client_status, min_seconds, timed_out=False, stopping=False):
    if launched:
        return OK
    if timed_out:
        return BROKEN
    if stopping:
        return NEUTRAL
    if not started or elapsed < min_seconds:
        return BROKEN
    if client_status is None or (client_status != 0 and client_status not in STOPPED):
        return BROKEN
    return NEUTRAL

def next_count(count, outcome):
    if outcome == OK:
        return 0
    return count + 1 if outcome == BROKEN else count

def watch(*, now, begun, started, beat_at, launched_at, startup_timeout, heartbeat_timeout, exit_timeout,
          compositor_at=None, present_at=None, client_exited_at=None):
    if launched_at is not None:
        return 'lingering' if now - launched_at > exit_timeout else None
    if client_exited_at is not None:
        return 'login client exited without a session' if now - client_exited_at > exit_timeout else None
    if not started:
        return 'no login screen' if now - begun > startup_timeout else None
    if beat_at is not None and now - beat_at > heartbeat_timeout:
        return 'login screen stopped responding'
    if compositor_at is not None and now - compositor_at > heartbeat_timeout:
        return 'compositor stopped responding'
    if present_at is not None and now - present_at > heartbeat_timeout:
        return 'display stopped presenting'
    return None

def marker_stat(path):
    try:
        status = path.stat(follow_symlinks=False)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise StateError(f'cannot stat {path}: {error}') from error
    if not stat.S_ISREG(status.st_mode):
        raise StateError(f'{path} is not a regular file')
    return status

def beat(path):
    status = marker_stat(path)
    if status is None:
        return None
    return status.st_mtime_ns, status.st_size, status.st_ino

def shell_status(returncode):
    return 128 - returncode if returncode < 0 else returncode

def greetd_reachable(path, timeout=2):
    if not path:
        return False
    try:
        with socket.socket(socket.AF_UNIX) as probe:
            probe.settimeout(timeout)
            probe.connect(path)
        return True
    except OSError:
        return False

def log(message):
    try:
        syslog.openlog('greeter-guard')
        syslog.syslog(syslog.LOG_WARNING, message)
    except OSError:
        pass
    print(f'greeter-guard: {message}', file=sys.stderr)

def recv_exact(connection, size, deadline=None):
    data = bytearray()
    while len(data) < size:
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError
            connection.settimeout(remaining)
        part = connection.recv(size - len(data))
        if not part:
            raise EOFError
        data.extend(part)
    return data

def exchange(connection, request, deadline=None):
    connection.sendall(HEADER.pack(len(request)) + request)
    size, = HEADER.unpack(recv_exact(connection, HEADER.size, deadline))
    if size > MAX_FRAME:
        raise ValueError
    reply = json.loads(recv_exact(connection, size, deadline))
    if not isinstance(reply, dict):
        raise ValueError
    return reply

def run_ipc():
    try:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(2)
            connection.connect(os.environ.get('GREETD_SOCK') or '')
            probe = exchange(connection, b'{"type":"cancel_session"}', time.monotonic() + 2)
            if probe.get('type') not in ('success', 'error'):
                raise ValueError
            connection.settimeout(None)
            print('{"connected":true}', flush=True)
            while True:
                readable, _, _ = select.select([sys.stdin.buffer, connection], [], [])
                if connection in readable:
                    raise EOFError
                line = sys.stdin.buffer.readline(MAX_FRAME + 1)
                if not line:
                    return 0
                request = line.rstrip(b'\n')
                if len(request) > MAX_FRAME:
                    raise ValueError
                parsed = json.loads(request)
                if not isinstance(parsed, dict):
                    raise ValueError
                req_type = parsed.get('type')
                reply = exchange(connection, request)
                if req_type == 'start_session' and reply.get('type') == 'success':
                    run_dir = os.environ.get('ONINIX_GREETER_RUN') or ''
                    if run_dir:
                        write_number(Path(run_dir) / 'launched', 1)
                print(json.dumps({key: reply.get(key) for key in
                                  ('type', 'auth_message_type', 'error_type')}), flush=True)
    except StateError as error:
        log(str(error))
        return CLIENT_STATE_ERROR
    except (EOFError, OSError, ValueError):
        log('greetd IPC unavailable or invalid')
        return 1

class WaylandSyncProbe:

    def __init__(self):
        self.sock = None
        self.connecting = False
        self.outbox = b''
        self.inbox = bytearray()
        self.events_seen = 0
        self.last_started = None

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        self.connecting = False
        self.outbox = b''
        self.inbox.clear()
        self.events_seen = 0

    def start(self, path, now):
        self.close()
        self.last_started = now
        sock = None
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.setblocking(False)
            try:
                sock.connect(path)
                self.connecting = False
            except BlockingIOError:
                self.connecting = True
            except OSError as error:
                if error.errno != errno.EINPROGRESS:
                    raise
                self.connecting = True
        except OSError:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            return
        self.sock = sock
        self.outbox = WL_SYNC_REQ

    def poll(self):
        if self.sock is None:
            return False
        if self.connecting:
            try:
                _, writable, _ = select.select([], [self.sock], [], 0)
            except (OSError, ValueError):
                self.close()
                return False
            if not writable:
                return False
            try:
                if self.sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR) != 0:
                    self.close()
                    return False
            except OSError:
                self.close()
                return False
            self.connecting = False
        while self.outbox:
            try:
                sent = self.sock.send(self.outbox)
            except BlockingIOError:
                return False
            except OSError:
                self.close()
                return False
            if sent == 0:
                self.close()
                return False
            self.outbox = self.outbox[sent:]
        eof = False
        while True:
            try:
                readable, _, _ = select.select([self.sock], [], [], 0)
            except (OSError, ValueError):
                self.close()
                return False
            if not readable:
                break
            try:
                chunk = self.sock.recv(4096)
            except BlockingIOError:
                break
            except OSError:
                self.close()
                return False
            if not chunk:
                eof = True
                break
            self.inbox.extend(chunk)
            if len(self.inbox) > WL_MAX_EVENT * 2:
                self.close()
                return False
        while len(self.inbox) >= WL_HEADER.size:
            obj, size_op = WL_HEADER.unpack_from(self.inbox, 0)
            size = size_op >> 16
            opcode = size_op & 0xFFFF
            if size < WL_HEADER.size or size > WL_MAX_EVENT or (size % 4) != 0:
                self.close()
                return False
            if len(self.inbox) < size:
                break
            del self.inbox[:size]
            self.events_seen += 1
            if obj == 1 and opcode == 0:
                self.close()
                return False
            if obj == 2 and opcode == 0:
                self.close()
                return size == 12
            if self.events_seen >= WL_MAX_EVENTS:
                self.close()
                return False
        if eof:
            self.close()
        return False

    def step(self, path, now, interval):
        if self.sock is None:
            if not path:
                return False
            if self.last_started is not None and now - self.last_started < interval:
                return False
            self.start(path, now)
            if self.sock is None:
                return False
        return self.poll()

def run_client(args):
    status_file = Path(args.run) / 'client-status'
    wl_sock = wayland_socket_path()
    if wl_sock:
        try:
            write_text(Path(args.run) / 'wayland-socket', wl_sock + '\n')
        except StateError as error:
            log(str(error))
            return CLIENT_STATE_ERROR
    try:
        child = subprocess.Popen(args.command)
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(signum, lambda received, _frame: child.send_signal(received))
        status = shell_status(child.wait())
    except OSError as error:
        log(f'cannot start the login screen: {error}')
        status = 127
    try:
        write_number(status_file, status)
    except StateError as error:
        log(str(error))
        return CLIENT_STATE_ERROR
    return status

def group_alive(pgid):
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True

def reap_group(child):
    if child.poll() is not None:
        try:
            while os.waitpid(-child.pid, os.WNOHANG)[0]:
                pass
        except ChildProcessError:
            pass

def stop_tree(child, grace=5, clock=time.monotonic, sleep=time.sleep):
    pgid = child.pid
    for signum in (signal.SIGTERM, signal.SIGKILL):
        reap_group(child)
        if not group_alive(pgid):
            return True
        try:
            os.killpg(pgid, signum)
        except (ProcessLookupError, PermissionError):
            pass
        deadline = clock() + grace
        while clock() < deadline:
            reap_group(child)
            if not group_alive(pgid):
                return True
            sleep(0.05)
    reap_group(child)
    return not group_alive(pgid)

def fallback(args, reason):
    log(f'{reason}: running the text fallback. '
        f'Reset: rm {Path(args.state) / "failures"} && systemctl restart greetd')
    sys.stderr.flush()
    try:
        os.execv(args.fallback, [args.fallback])
    except OSError as error:
        log(f'cannot run the text fallback {args.fallback}: {error}')
        return 1

def record(counter, count, outcome, minimum=0):
    updated = max(minimum, next_count(count, outcome))
    if updated != count or outcome == OK:
        write_number(counter, updated)
    return updated

def run_guard(args, clock=time.monotonic, sleep=time.sleep):
    counter = Path(args.state) / 'failures'
    run = Path(args.run)
    try:
        count = read_count(counter)
        if use_fallback(count, args.limit):
            return fallback(args, f'{count} broken starts in a row')
        write_number(counter, count)
        prepare_run(run)
    except StateError as error:
        return fallback(args, f'lockout state unusable ({error})')

    def broken_before_start(reason):
        log(reason)
        try:
            updated = record(counter, count, BROKEN)
        except StateError as error:
            return fallback(args, f'lockout state unusable ({error})')
        log(f'broken start {updated} of {args.limit}')
        if use_fallback(updated, args.limit):
            return fallback(args, f'{updated} broken starts in a row')
        return 1

    if args.check_greetd and not greetd_reachable(os.environ.get('GREETD_SOCK')):
        return broken_before_start('greetd socket missing or not answering: no login is possible from this screen')

    state = {'stopping': None}
    begun = clock()
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
            raise OSError(os.strerror(ctypes.get_errno()))
        child = subprocess.Popen(args.command, start_new_session=True)
    except OSError as error:
        return broken_before_start(f'cannot start the greeter: {error}')

    def stop(signum, _frame):
        if state['stopping'] is None:
            state['stopping'] = clock()
        try:
            os.killpg(child.pid, signum)
        except (ProcessLookupError, PermissionError):
            pass
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, stop)

    reason = state_error = None
    last_beat = beat_at = launched_at = client_exited_at = compositor_at = None
    last_present = present_at = None
    my_vt = current_vt()
    vt_active_path = Path(args.vt_active_file) if args.vt_active_file else None
    startup_begun = prev_now = begun
    was_active_vt = True
    probe = WaylandSyncProbe()
    probe_interval = min(2.0, max(0.1, args.heartbeat_timeout / 4))
    try:
        while child.poll() is None:
            now = clock()
            dt = max(0.0, now - prev_now)
            prev_now = now
            if state['stopping'] is not None:
                break
            try:
                started = marker_stat(run / 'started') is not None
                if launched_at is None and marker_stat(run / 'launched') is not None:
                    launched_at = now
                    probe.close()
                if launched_at is None and client_exited_at is None and marker_stat(run / 'client-status') is not None:
                    client_exited_at = now
                    probe.close()
                exiting = launched_at is not None or client_exited_at is not None
                active_vt = True if exiting else vt_is_active(my_vt, vt_active_path)
                if not active_vt:
                    startup_begun += dt
                    if beat_at is not None:
                        beat_at += dt
                    if compositor_at is not None:
                        compositor_at += dt
                    if present_at is not None:
                        present_at += dt
                    probe.close()
                elif not was_active_vt:
                    startup_begun += dt
                    if beat_at is not None:
                        beat_at = now
                    if compositor_at is not None:
                        compositor_at = now
                    if present_at is not None:
                        present_at = now
                elif started and not exiting:
                    current = beat(run / 'heartbeat')
                    if beat_at is None or (current is not None and current != last_beat):
                        last_beat, beat_at = current, now
                    if args.check_wayland:
                        if compositor_at is None:
                            compositor_at = now
                        wl_path = read_text(run / 'wayland-socket') if probe.sock is None else None
                        if probe.step(wl_path, now, probe_interval):
                            compositor_at = now
                    if args.check_present:
                        current_present = beat(run / 'presented')
                        if present_at is None or (current_present is not None and current_present != last_present):
                            last_present, present_at = current_present, now
                was_active_vt = active_vt
                reason = watch(now=now, begun=startup_begun, started=started, beat_at=beat_at, launched_at=launched_at,
                               startup_timeout=args.startup_timeout, heartbeat_timeout=args.heartbeat_timeout,
                               exit_timeout=args.exit_timeout, compositor_at=compositor_at,
                               present_at=present_at, client_exited_at=client_exited_at)
            except StateError as error:
                state_error = error
                break
            if reason:
                if reason in ('lingering', 'login client exited without a session') and child.poll() is not None:
                    reason = None
                    break
                log(f'{reason}: stopping the greeter')
                break
            if child.poll() is not None:
                break
            sleep(0.05 if exiting else 0.2)
    finally:
        probe.close()
    elapsed = (client_exited_at if client_exited_at is not None else clock()) - begun
    tight_stop = state['stopping'] is not None or reason == 'lingering'
    gone = stop_tree(child, min(args.kill_grace, 1.5) if tight_stop else args.kill_grace)
    if not gone:
        log('the old compositor could not be stopped; the display may still be held')
    code = child.poll()
    status = 1 if code is None else shell_status(code)
    stranded = not gone and state['stopping'] is None
    try:
        if state_error is not None:
            raise state_error
        client_status = read_number(run / 'client-status', missing=None)
        if client_status is None and state['stopping'] is None:
            check_runtime_writable(run)
        if client_status == CLIENT_STATE_ERROR:
            raise StateError('login client could not write a marker')
        outcome = classify(launched=marker_stat(run / 'launched') is not None,
                           started=marker_stat(run / 'started') is not None,
                           elapsed=elapsed, client_status=client_status,
                           min_seconds=args.min_seconds,
                           timed_out=reason not in (None, 'lingering', 'login client exited without a session'),
                           stopping=state['stopping'] is not None)
        updated = record(counter, count, outcome, args.limit if stranded else 0)
    except StateError as error:
        return fallback(args, f'lockout state unusable ({error})')
    if stranded:
        return fallback(args, 'compositor group still present after TERM and KILL')
    if outcome == BROKEN:
        log(f'broken start {updated} of {args.limit} (exit {status})')
        if use_fallback(updated, args.limit):
            return fallback(args, f'{updated} broken starts in a row')
        return status or 1
    return 0 if outcome == OK else status

def main(argv=None):
    parser = argparse.ArgumentParser(description='Lockout guard for the Quickshell login screen')
    modes = parser.add_subparsers(dest='mode', required=True)
    guard = modes.add_parser('run')
    guard.add_argument('--state', required=True)
    guard.add_argument('--run', required=True)
    guard.add_argument('--fallback', required=True)
    guard.add_argument('--limit', type=int, default=3)
    guard.add_argument('--min-seconds', type=float, default=5)
    guard.add_argument('--startup-timeout', type=float, default=30)
    guard.add_argument('--heartbeat-timeout', type=float, default=20)
    guard.add_argument('--exit-timeout', type=float, default=1.5)
    guard.add_argument('--kill-grace', type=float, default=2.0)
    guard.add_argument('--check-greetd', action='store_true')
    guard.add_argument('--check-wayland', action='store_true')
    guard.add_argument('--check-present', action='store_true')
    guard.add_argument('--vt-active-file', default='/sys/class/tty/tty0/active')
    guard.add_argument('command', nargs='+')
    client = modes.add_parser('client')
    client.add_argument('--run', required=True)
    client.add_argument('command', nargs='+')
    modes.add_parser('ipc')
    args = parser.parse_args(argv)
    if args.mode == 'ipc':
        return run_ipc()
    if args.command[0] == '--':
        del args.command[0]
    return run_client(args) if args.mode == 'client' else run_guard(args)

if __name__ == '__main__':
    raise SystemExit(main())
