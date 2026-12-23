"""One private, short-lived selection in the OniNix Command Palette."""
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile
import time


def _request(title, items, message, *, env=None, timeout=300):
    environment = os.environ if env is None else env
    runtime = Path(environment.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')
    if not runtime.is_absolute() or not runtime.is_dir():
        raise OSError('Command Palette unavailable')
    search = environment.get('PATH', os.defpath)
    systemctl = shutil.which('systemctl', path=search)
    shell = shutil.which('oninix-shell', path=search)
    if not systemctl or not shell:
        raise OSError('Command Palette unavailable')
    data = json.dumps(dict(title=title, items=items, message=message), ensure_ascii=False).encode()
    if len(data) > 1024 * 1024:
        raise OSError('Selection too large')
    # Only the managed panel can receive the question or send an answer.
    # No prompt, user text or confirmation code in argv, files or logs.
    with tempfile.TemporaryDirectory(prefix='command-', dir=runtime) as directory, \
            socket.socket(socket.AF_UNIX) as server:
        server.bind(directory + '/pick')
        server.listen(1)
        server.settimeout(4)

        def run(*cmd):
            result = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=4)
            if result.returncode:
                raise OSError('Command Palette unavailable')
            return result.stdout.strip()

        pid = run(systemctl, '--user', 'show', '-p', 'MainPID', '--value', 'oninix-panel.service')
        if not pid.isdigit() or int(pid) < 1:
            raise OSError('Command Palette unavailable')
        # A previous choice can arrive one event loop before its Loader closes.
        for delay in (0, .06, .12, .24):
            if delay:
                time.sleep(delay)
            if run(shell, 'ipc', 'call', 'commands', 'pick', Path(directory).name) == b'true':
                break
        else:
            raise OSError('Command Palette busy or blocked')
        peer, _ = server.accept()
        with peer:
            creds = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i'))
            sender, uid, _ = struct.unpack('3i', creds)
            if uid != os.getuid() or sender != int(pid):
                raise OSError('Unexpected palette process')
            peer.settimeout(timeout)
            peer.sendall(data + b'\n')
            with peer.makefile('rb') as stream:
                line = stream.readline(65537)
            if not line.endswith(b'\n') or len(line) > 65536:
                return None
            try:
                reply = json.loads(line)
            except ValueError:
                return None
            if items is None:
                return reply if isinstance(reply, str) else None
            return reply if type(reply) is int and 0 <= reply < len(items) else None


def choose(title, items, message=''):
    return _request(title, list(items), message) if items else None


def prompt(title, message='', *, env=None, timeout=300):
    return _request(title, None, message, env=env, timeout=timeout)
