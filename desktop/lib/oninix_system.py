import fcntl
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oninix_files import read_json, write_json

LOCK = Path(os.environ.get('ONINIX_SYSTEM_LOCK', '/run/oninix-system-update.lock'))
STATE_DIR = Path(os.environ.get('ONINIX_SYSTEM_STATE', '/var/lib/oninix'))
JOURNAL = STATE_DIR / 'switch-journal.json'
PROFILE = Path(os.environ.get('ONINIX_SYSTEM_PROFILE', '/nix/var/nix/profiles/system'))
CURRENT = Path(os.environ.get('ONINIX_CURRENT_SYSTEM', '/run/current-system'))

class Busy(RuntimeError):
    pass

def stamp(value):
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(value))

class Lock:
    def __init__(self, who, path=None):
        self.who = who
        self.path = Path(path) if path else LOCK
        self.fd = None
        self.writable = False

    def holder(self):
        try:
            data = json.loads(os.pread(self.fd, 4096, 0).decode())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def __enter__(self):
        try:
            self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o666)
            self.writable = True
        except PermissionError:
            self.fd = os.open(self.path, os.O_RDONLY | os.O_CLOEXEC)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            holder = self.holder()
            os.close(self.fd)
            self.fd = None
            name = holder.get('who')
            if name:
                since = f", since {stamp(holder['since'])}" if isinstance(holder.get('since'), (int, float)) else ''
                pid = f", process {holder['pid']}" if isinstance(holder.get('pid'), int) else ''
                raise Busy(f'Another system change is running: {name}{pid}{since}. Wait for it to finish, then try again.') from None
            raise Busy('Another system change is running. Wait for it to finish, then try again.') from None
        if self.writable:
            try:
                os.ftruncate(self.fd, 0)
                os.pwrite(self.fd, json.dumps({'who': self.who, 'pid': os.getpid(), 'since': time.time()}).encode(), 0)
            except OSError:
                pass
        return self

    def __exit__(self, *_):
        if self.fd is not None:
            if self.writable:
                try:
                    os.ftruncate(self.fd, 0)
                except OSError:
                    pass
            os.close(self.fd)
            self.fd = None

def lock_held(path=None):
    fd = os.open(path or LOCK, os.O_RDONLY | os.O_CLOEXEC)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(fd)
    return False

def generation(profile=None):
    profile = Path(profile or PROFILE)
    try:
        name = os.readlink(profile)
    except OSError:
        return None
    parts = name.split('-')
    return int(parts[1]) if len(parts) == 3 and parts[1].isdigit() and parts[2] == 'link' else None

def read_journal():
    entry = read_json(JOURNAL, None, value_type=dict)
    return entry if entry and entry.get('target') else None

def interrupted_text(entry=None):
    entry = entry or read_journal()
    if not entry:
        return None
    try:
        if Path(entry['target']).resolve() == PROFILE.resolve() == CURRENT.resolve():
            return None
    except (OSError, RuntimeError):
        pass
    who = entry.get('who') or 'an update'
    when = f" at {stamp(entry['at'])}" if isinstance(entry.get('at'), (int, float)) else ''
    previous = entry.get('previous')
    number = entry.get('previousGeneration')
    text = f'The last update was interrupted. {who} was switching to {entry["target"]}{when}.'
    if entry.get('error'):
        text += f' It failed with: {entry["error"]}.'
    if previous:
        label = f'generation {number}' if number else 'the previous generation'
        text += (f' To go back to {label}, choose it in the boot menu or run: '
                 f'sudo {previous}/bin/switch-to-configuration switch')
    return text

def begin_switch(target, who):
    previous = PROFILE.resolve(strict=True)
    write_json(JOURNAL, {'target': str(target), 'who': who, 'at': time.time(), 'previous': str(previous),
                         'previousGeneration': generation()},
               mode=0o644, parent_mode=0o755, fsync=True, fsync_parent=True)

def fail_switch(error):
    entry = read_journal()
    if entry:
        write_json(JOURNAL, {**entry, 'error': str(error)[:300]}, mode=0o644, fsync=True)

def finish_switch():
    JOURNAL.unlink(missing_ok=True)

def rebuild_switch(target):
    subprocess.run(['nixos-rebuild', 'switch', '--store-path', str(target)], check=True)

def switch_system(target, who, activate=rebuild_switch):
    if os.geteuid() != 0:
        raise RuntimeError('Switching the system needs root.')
    note = interrupted_text()
    if note:
        print(note, file=sys.stderr, flush=True)
    begin_switch(target, who)
    try:
        activate(target)
    except Exception as error:
        fail_switch(error)
        raise
    finish_switch()

def main(args):
    if len(args) == 4 and args[0] == 'switch' and args[1] == '--who':
        if not lock_held():
            raise SystemExit('Take the system lock before switching.')
        try:
            switch_system(Path(args[3]).resolve(strict=True), args[2])
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            raise SystemExit(f'Switch failed: {error}') from error
        return 0
    raise SystemExit('Usage: oninix_system.py switch --who NAME STORE_PATH')

if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
